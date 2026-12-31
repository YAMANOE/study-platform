# Student summary contract: «لوحتي» and «موادي»

Status: built, 2027-01-01. Automated tests on PostgreSQL with made-up books cover every call. Each was also read once over HTTP from a local server with the five real books and invented activity. No web screen uses them yet.

Source: the approved designs of the student home (J99) and of «موادي» (J91). Decisions: D54 (a place per book), D93 to D100 (help proves no weakness), D131 (no help and no lesson names during an exam), D140 (counts are no mastery), D144 (a tick is the student's word), D196 (own work stays readable after a plan), D241 (the first answer is kept, help apart), D246 (consent).

All paths start with `/api/v1`. Every call is a `GET` for a signed-in student, about that student alone. S11 answers and stores nothing for it: each number is asked of the module that owns it.

| Call | For | Open to |
|---|---|---|
| `/progress/home` | the whole home | everyone with consent, also without a plan |
| `/progress/practice` | the sheet «إجاباتك» | `progress.record` (Basic) |
| `/progress/tasks` | the sheet «مهام الأسبوع» | `plan.manual_week` (Basic) |
| `/progress/books` | «موادي» | everyone with consent, also without a plan |
| `/progress/books/{book_id}` | a book, lesson by lesson | `progress.record` (Basic) |
| `/progress/exams` | the sheet «امتحاناتك» | `exam.results` (Basic) |
| `/library/covers`, `/library/books/{book_id}/cover` | covers | everyone signed in (`docs/api-library.md`) |

A detail stays open when a plan ends. Refusals are 403 `consent_required` or `subscription_required`, with the Arabic `message` of `docs/api-entitlements.md`.

**Days** are Jordan's (`Asia/Amman`), from midnight to midnight. «7 days» are the seven that end today, and «8 weeks» are eight stretches of seven days that end today, so the last week is always the seven days.

**Nothing is a null or an empty list.** A zero is a measurement: that day the student answered nothing, though they had begun.

## How answers are counted

- A question of the platform's bank counts once each time it is given, **by its first answer, on the day of that answer**. Right at a second try is still `wrong`, and is told by `solved_later`. A question given again another day counts again.
- `right` = `alone` + `with_help`. Help is a hint that was open at the first answer, or the solution, seen when the question was given before.
- `solution_opened`: wrong ones whose solution the student then had shown.
- Questions of exams handed in are in the same counts, on the day of the hand-in, always `alone`. A blank one is no answer. `right_in_exams` and `wrong_in_exams` say how many they are, so practice by itself is the difference.
- **What is written on a book's question is never in these counts**: nothing corrects it.

## 1. `GET /progress/home`

```json
{
  "today": "2027-01-01",
  "stopped": {
    "book_id": "MT12_SE1", "subject": "الرياضيات", "kind": "student_book", "grade": 12, "semester": 1, "page_count": 198,
    "place": {"page": 107, "printed_page_number": "107", "share": 0.54, "saved_at": "…"},
    "lesson": {"book_id": "MT12_SE1", "first_page": 103, "lesson_number": "3", "lesson_name": "قاعدة السلسلة", "unit_number": "3", "unit_name": "…"},
    "activity": {"activity_id": "MT12_SE1/p107/ex1", "kind": "example", "label": "مثال 1", "number": null},
    "view": "explanation"
  },
  "today_tasks": [],
  "tasks": {"first": "2026-12-26", "last": "2027-01-01", "planned": 17, "done": 13, "planned_minutes": 765, "done_minutes": 585,
            "days": [{"day": "2026-12-26", "planned": 2, "done": 2, "planned_minutes": 90, "done_minutes": 90}]},
  "practice": {
    "days": {"first": "2026-12-26", "last": "2027-01-01", "right": 12, "alone": 9, "with_help": 3, "wrong": 4,
             "solution_opened": 1, "solved_later": 2, "right_in_exams": 0, "wrong_in_exams": 0,
             "points": [{"first": "2026-12-26", "last": "2026-12-26", "right": 2, "…": 0}],
             "previous": {"right": 14, "…": 0}, "change": -2},
    "weeks": {"…": "the same, with eight points of seven days"}
  },
  "books": [{"book_id": "MT12_SE1", "subject": "الرياضيات", "kind": "student_book", "grade": 12, "semester": 1, "page_count": 198, "place": {"…": "…"}}],
  "exams": [{"attempt_id": "…", "title": "…", "subject": "الرياضيات", "kind": "unit", "submitted_at": "…", "score": 2, "total_marks": 3}],
  "more_exams": false
}
```

- `stopped`: the book read last. `activity` is null when only a page was open, `lesson` on a page in no lesson.
- `share` is `page` of `page_count`: where the student stopped, and not how much they read. `page` is the sheet of the file; say `printed_page_number`.
- `today_tasks`: the tasks of `docs/api-planner.md`, as they are there. `done_minutes` adds up the planned lengths of the tasks that are done: **nobody measures how long the student sat**.
- `practice.….previous` is the same number of days just before. It and `change` (in right answers) are null when the student had not begun by then.
- `books`: those the student opened, the last read first, also of another grade; then the others of their grade with `place` null.
- `exams`: the last five.
- A new student: `stopped`, `tasks` and `practice` are null, `today_tasks` and `exams` empty, and every `place` null.

## 2. `GET /progress/practice`

`first` and `last` (both or neither, at most 62 days, else 422 `summary_days`; left out: the seven days), `subject`, `page`, `items_per_page` (20, at most 100). For eight weeks ask for 56 days.

- `began_on`: the day of the first answer ever, or null; then `days` is empty.
- `count`, and `days`: one count a day.
- `subjects`: a count for each, whatever `subject` asks for.
- `most_wrong`: the five lessons with the most wrong answers, each with `can_practise`: whether the bank has a question to give now («تدرّب»).
- `rows`, with `total` and `has_more`: a count for each lesson on each day, the last day first. This is what is paged.

```json
{"day": "2026-12-29", "subject": "الرياضيات", "book_id": "MT12_SE1", "first_page": 103, "lesson": {"lesson_name": "قاعدة السلسلة", "…": "…"}, "right": 5, "alone": 4, "with_help": 1, "wrong": 2, "…": 0}
```

`book_id`, `first_page` and `lesson` are null for questions of a unit exam that names no lesson for them.

## 3. `GET /progress/tasks`

`first` and `last` as above. The counts of the days, and `days` with the `tasks` of each. For the week of «خطتي» ask from its Sunday to its Saturday. `days` is empty when the student never had a task. Not paged: a plan holds at most 400 open tasks.

## 4. `GET /progress/books`

Every loaded book of the student's grade, in the library's order:

```json
{"books": [{"book_id": "MT12_SE1", "subject": "الرياضيات", "kind": "student_book", "grade": 12, "semester": 1, "page_count": 198,
  "place": null, "cover_url": "/api/v1/library/books/MT12_SE1/cover", "questions": 679, "written": 61}]}
```

- `questions`: those in its lessons that the book leaves unsolved, as `GET /practice/lesson-work` lists them. Its solved examples, and the tests at the end of its units, are not counted.
- `written`: of those, the ones with work on the sheet, or on one put away.
- `kind`: `student_book` or `workbook`. `cover_url` is null for a book without a cover.
- The books that are not ready are not here; `GET /library/covers` has their covers.

The first call after a start, or after a load, reads the whole records of each book. Then the counts are kept in the process until a record changes.

## 5. `GET /progress/books/{book_id}`

The same fields, and `lessons`:

```json
{"book_id": "MT12_SE1", "first_page": 103, "last_page": 120, "printed_page_number": "103", "lesson_number": "3", "lesson_name": "قاعدة السلسلة", "unit_number": "3", "unit_name": "…",
 "state": "in_progress", "questions": 77, "written": 9, "hints": 2, "solutions": 1}
```

- `done`: every example and question of it was written on, or its explanation seen to the end (`lessons_worked_through` of S08). A ticked task or an exam does not end it here, though the planner leaves such a lesson out.
- `in_progress`: something was written, or an explanation, a hint or a solution opened, or a question of the bank answered. Stopping on one of its pages is not enough: `place` says that.
- `hints` and `solutions`: questions of the book on which one was opened.
- 404 `book_not_found`.

## 6. `GET /progress/exams`

`page` and `items_per_page` (10). The last one handed in first, each as in `/progress/record`, with its `subject` and its questions by lesson:

```json
{"attempt_id": "…", "title": "…", "subject": "الرياضيات", "score": 2, "total_marks": 4, "correct": 2, "wrong": 1, "blank": 1,
 "lessons": [{"lesson": {"first_page": 13, "…": "…"}, "correct": 1, "wrong": 1, "blank": 0,
              "questions": [{"number": 1, "outcome": "correct"}, {"number": 3, "outcome": "wrong"}]}]}
```

`lesson` is null for questions whose lesson the exam does not name. Their words, answers and solutions are in the exam's own result (`docs/api-exams.md`).

## What no stored data answers

- How long the student studied.
- Right and wrong on a book's own questions: handwriting is not corrected.
- How much of a book was read: only the last place is kept, so there is no history of places either.
- The day of a bank answer from before migration `0019` whose event is gone. The column `bank_attempt.first_answered_at` keeps it from now on, and the migration fills it for older answers from the events.
