# Progress contract (S11)

Status: built, 2026-12-29. Exercised by automated tests on PostgreSQL, by `web/tests/progress.spec.ts` against the stub, and by one run in a browser against a real API with a made-up exam and book.

Source decisions: D140 (each idea on its own, the cause of a mistake), D141 («دفتر أخطائي»), D142 («جاهزيتي للامتحان»), D251 (what is for everybody and what begins with Plus), D43 and D114 (corrections), D100 (opening help proves no weakness), D196 and D246 (after a plan, and without consent), and the D200 table: S11 owns "أدلة الإتقان والتأسيس ودفتر الأخطاء والجدول".

All paths start with `/api/v1`. A signed-in student session is required, and every answer is about that student alone. Writes need `X-CSRF-Token` and `Idempotency-Key`, as in `docs/api-auth.md`.

## 1. Where it comes from

| Event | The public question S11 asks its owner | Kept |
|---|---|---|
| `ExamScored` (S09) | `s09_exams/evidence.py`, `read_evidence(db, attempt_id)` | the exam, its score, and for each question: right, wrong or blank, its idea, the time on it |
| `HelpOpened` (S08) | `s08_practice/evidence.py`, `read_evidence(db, opening_id)` | which hint or solution was opened, on what, and when |

- Those two files only read, answer for one id at a time, and give plain data. No answer, option or solution is copied into S11.
- The event says that something is there, and the owner is asked for its present state. So a repeated, late or misordered event changes nothing. A higher version of an attempt replaces all its answers, which is how a corrected key will arrive (D43); a lower one is ignored.
- Events travel once a minute. Reading the record, the notebook or the board first takes in any submitted exam that is not there yet, through `list_exams` of S09, so a student who has just submitted is never told that there is nothing. Opened help has no such catch-up.
- `EvidenceRecorded` (the attempt and its version), `MistakeNoteSaved` and `MistakeRestored` (the card, with a version that grows) are S11's own events. Nobody receives them yet.

## 2. The record: `GET /progress/record`

```json
{"subjects": [{
  "subject": "الرياضيات", "grade": 12, "correct": 1, "wrong": 3, "blank": 1, "without_idea": 1,
  "exams": [{"attempt_id": "…", "exam_id": "…", "title": "…", "kind": "lesson", "scope": "…", "submitted_at": "…", "score": 1, "total_marks": 5, "correct": 1, "wrong": 3, "blank": 1}],
  "ideas": [{"idea": "جمع عددين", "correct": 1, "wrong": 1, "blank": 0, "tries": [{"attempt_id": "…", "exam_title": "…", "question_number": 2, "submitted_at": "…", "outcome": "correct"}]}],
  "lessons": [{"lesson": {"book_id": "…", "first_page": 10, "lesson_number": "2", "lesson_name": "…", "unit_number": "1", "unit_name": "…"}, "correct": 1, "wrong": 3, "blank": 1, "hints": 0, "solutions": 0, "ideas": ["جمع عددين"]}]
}]}
```

- Counts of what happened. It says nothing about mastery and carries no percentage (D142).
- An idea is the name the exam's question carries, within a subject and a grade. A question that names none is counted in `without_idea` and under no idea.
- `tries` has each answered question on the idea, in the order they were handed in. A question left blank is counted and is no try. An exam has no help, so a right one was solved alone; the web counts an idea in «حلّيتها وحدك» from its first right try, and calls nothing mastered.
- `ideas` of a lesson names the ideas its own exams asked about. It is not every idea of the lesson: nothing gives those yet (D86).
- `lessons` has the answers of the lesson's own exams, and how many activities the student opened a hint or a solution on. A question of a unit exam names no lesson, so it is under none.
- No subject at all when nothing was done.

## 3. The notebook: `GET /progress/mistakes`

Filters: `subject`, `unit` (its number), `book` with `first_page` (a lesson), `state` (`active`, `reviewed`). The answer has `active` and `reviewed` (of the whole notebook), `subjects` and `lessons` to filter by, and `mistakes`, the last one first:

```json
{"id": "…", "subject": "…", "grade": 12, "idea": "…", "cause": null, "state": "active", "reviewed_at": null, "note": null,
 "lesson": null, "scope": "الوحدة 1",
 "occurrences": [{"attempt_id": "…", "exam_title": "…", "question_id": "q2", "question_number": 2, "submitted_at": "…"}]}
```

- A wrong answer of a submitted exam makes a card. A blank one does not, and neither does an exam that still runs.
- `cause` is null. An option alone proves none (D140), and nothing else reports one yet. Without a proven cause every wrong answer is a card of its own. With one, the same cause in a subject is one card with all its `occurrences` (D141); that rule is built and tested, and waits for a source.
- `state` is `reviewed` («راجعتها») once a question that is not one of the card's own is answered right on the same idea, without help, in an exam submitted after the mistake. The same question again does not count, and neither does reading the solution. The same proven mistake later brings the card back. A card whose question names no idea stays `active`.
- The state is worked out from the evidence at each reading and not stored.

`GET /progress/mistakes/{id}` adds `question`, exactly as `GET /exams/attempts/{id}/result` gives it (text, figure, options, the student's choice, the answer, the solution, why the choice is wrong), and `review_status` of its exam. The way back to the book is `lesson`; the page opens the first page of the lesson, because an exam question names no page. 404 `mistake_not_found`, also for another student's card.

`PUT /progress/mistakes/{id}/note` with `{"note": "…"}`, at most 1000 characters. Blank takes it away. `POST /progress/mistakes/{id}/restore` (no body) takes a card back from `reviewed`; it then waits for a success after that moment. Both answer 200 with the card, and need the active study device (`docs/api-auth.md`).

## 4. The board: `GET /progress/readiness?subject=…`

With `book` and `first_page`, the exams of one lesson. For each idea the student met: the counts, `last_tried_at`, `open_mistakes` and `category`.

- `category` is `independent`, `assisted`, `needs_review` or `untried`. **It is null, and so is `method`, until three things hold (D286):** the idea is in the confirmed list of its lesson (`docs/api-question-bank.md`), the bank has at least 8 different questions on it that may prove mastery, and «خطتي» plans reviews. The last is `REVIEWS_ARE_PLANNED` in the code, and it is off. The one exception is an idea whose every question was left blank: that is `untried` in any case.
- The method is in `s11_progress/mastery.py`. Mastered: the last three different questions right, alone, on two days of Jordan at least. Lost only by two wrong in a row. Help and the same question again never count. To be asked again after 3, 7, 21 and 60 days, and 2 days after a mistake. The numbers can differ for a subject (`METHOD_OF_SUBJECT`).
- One right answer with no mistake is `needs_review`, because D142 has no group for it. The screen then says something kinder: `correct` is above 0 and `wrong` is 0. «حلّيتها صح لحالك، وبترجع لك قريبًا بسؤال جديد.» (the coordinator's yes; the owner sees it on the board).
- Ideas the student never met are not listed: nothing gives the ideas of a lesson, a unit or a subject yet (D86). The web does not show the board.

## 5. What a plan opens

| Endpoint | Feature key | From | When a plan ends |
|---|---|---|---|
| `GET /progress/record` | `progress.record` | Basic | open |
| `GET /progress/readiness`, `…/mistakes`, `…/mistakes/{id}` | `progress.mastery` | Plus | open |
| `PUT …/note`, `POST …/restore` | `progress.mastery` | Plus | locked |

"Open" needs a plan that once had the feature, and consent. While an exam runs the whole notebook is 409 `exam_in_progress` (D141).

## 6. The web

| Address | For |
|---|---|
| `/progress` | «تقدّمي»: the subjects, the ideas solved alone week by week, the last marks, and the way to the notebook |
| `/progress/{grade}/{subject}` | one subject, lesson by lesson: its ideas, each with its tries |
| `/progress/mistakes` | «دفتر أخطائي». The filter is in the address, and without a `state` it is `active` |
| `/progress/mistakes/{id}` | the question, its solution, the student's note, the lesson in the book, the exam's result |

## 7. Not built

«تدرّب عليها» and «راجع معي» (need new questions on an idea), the filter by kind of mistake and the explanation of a cause (need reviewed steps), «جاهزيتي للامتحان» on screen and «من وين أبدأ؟» (need a method, the ideas of a scope and the plan), foundations (D10 to D13), the school's place and the learning outside it (D87: nothing records either, and the screens leave them out), and periodic review (file 16). The plan itself is in `docs/api-planner.md`.
