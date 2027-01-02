# Question bank contract

Status: built, 2026-12-31. The questions are written by a generator and checked by an independent checker, both outside this repository. This page says how their files come in, which questions a student may get, and the API to practise on them.

Source decisions: D66 (an earlier question must not reveal a later one), D72 and D75 (no question twice as new), D93 to D100 (hints, solution, «جرّب سؤال مشابه»), D114 (a faulty question), D131 (exams have a stock of their own), D172 (the fate of every version), D241 (the first answer is kept), D256 («حلّ المنصة»), D258 (no teacher for now: the independent checker is the gate).

**No teacher and no specialist has reviewed any of these questions. No screen may say that one did.**

## 1. Who owns what

| Module | Holds | Why there |
|---|---|---|
| S06 | What a question says, every version, where it stands, a pointer to the reference bank | D200: S06 generates questions and hands candidates to S07 |
| S07 | The checker's evidence, the decision, the permissions, who reveals whom, the loader, the operator's view | D200: S07 owns evidence, approval and withdrawal |
| S08 | A student's attempts, answers, opened hints and solutions | D200: S08 owns practice |

S08 asks S07 and S07 asks S06. `s07_quality.question_gate` is the one place that hands out what a question says. Hints and solutions a student opens go in the table book questions use, `s08_practice.help_opening`, so S11 receives them already. S08 had no answering of its own before this: it kept sheets, hints and opened solutions.

## 2. The gate

| State | Meaning |
|---|---|
| `generated` | No independent checker has judged this version |
| `confirmed` | The checker confirmed it, and nothing else stands against it |
| `held` | Something does. `reasons` says what |
| `rejected` | The checker rejected it, or the generator failed it |
| `withdrawn` | A person took it back |

Only `confirmed` may be used, and each use is allowed on its own:

| Use | Needs, besides `confirmed` |
|---|---|
| `practice`, `similar` | the practice stock |
| `mastery`, `unlock` | the set passed the options-only gate, and has full use (section 3) |
| `exam` | the same, and the exam stock |

- **Options-only gate** (`options_only`): `passed`, `failed` or `not_measured`. A program tries to find the answers from the options alone. The first maths sets failed: 169 of 330. A set nobody measured is treated as one that failed. Only `summary.json` can pass a set, with `"options_only_gate": {"result": "passed", "guessed": n, "tried": n}`; a pass whose numbers are clearly above chance (one in four) stops the load, and so does one whose `tried` is not the number of questions in `generated.json`: a checker of a part runs the gate on the whole set. A pass on fewer than 30 counts as `not_measured`.
- The table `s07_quality.question_release` repeats these rules as constraints, so a row that breaks one cannot be stored.
- `reasons`: `not_checked`, `checker_held`, `checker_rejected`, `answers_differ`, `generator_held`, `generator_failed`, `verse_or_hadith`, `wording_removed`, `wording_suspected` (it was in use, and waits for a checker to look at its words), `specialist`, `later_lesson` (it rests on a page of a later lesson, D86), `revealed_earlier` (D66). `detail` is the checker's or the generator's own sentence, left out when it quotes a verse or a hadith.
- A question the generator held stays held when the checker confirms it: both have to let it pass.
- **Verses and hadiths.** A question that depends on one is held with `protected_place` (page, element, boxes) and its own words. One that repeats the wording is stored without any of its text, and its earlier versions lose theirs. Nothing clears either today, because no specialist review exists.
- For «التربية الإسلامية» the checker has to write `student_without_specialist: "الآن"`, or the question is held.

## 3. Loading a set

```
cd backend
uv run python -m src.modules.s07_quality.load_questions --generated DIR --checked DIR --ledger FILE --scripture-digests DIR --report FILE
```

- `--generated`: the folder with `generated.json` and `figures/`. `--checked`: the folder with `compare.json` and `summary.json`; left out, every new question waits as `generated`. `--ledger`: needed with `--checked` (below). `--name`: left out, the folder's name.
- `--scripture-digests`: one-way digests of the verses and hadiths the books quote (`docs/scripture-digests.md`). Every sentence of a question is compared with them, three words in a row, and with the whole Quran, four in a row, whatever the diacritics. One or two words from a verse or hadith of its lesson hold a question until the checker clears it; more than that, in a row or in pieces, no file clears. Arabic and Islamic education are refused without the digests. Without the digests no hadith is recognised, and the report says 0 digests. `--page-records` also compares with records that still hold marked wording.
- `--stock exam` puts the set in the stock for exams.
- The book must be in the library first, and every page a question cites.

A record is refused alone, and not stored, for: `shape` (four different options, one of them right, a reason on each wrong one, a solution, two different hints, closed formulas, no invisible or look-alike letters, a drawing that only draws, a pointer to the bank and not its text), `book_not_in_library`, `page_not_in_library`, `lesson_not_in_library`, `order` (a place taken twice, or depending on a question that is not before it).

- **The ledger.** One line of JSON for each folder a checker hands back, written by whoever gave out the work, and by neither agent: `generator_agent`, `checker_agent`, `generated_sha256`, `compare_sha256`, `summary_sha256`, `figures_sha256` (when the questions have drawings), `recorded_by`, `use`. The same command with `--hashes` prints the hashes and loads nothing. The last line that names this `compare.json` counts. Nothing is loaded when there is none, when a file or a drawing has changed since, or when the three names are not three, whatever their case and spaces. `use` is `practice_only` or `full` (`exam` is for the file of an exam, `docs/api-exams.md`, section 9); a line without it means `practice_only`. Under `practice_only` confirmed questions are for practice and the similar question: neither mastery nor unlocking opens, whatever the options-only gate says, and the set is refused as exam stock. `full` counts only on a line `recorded_by` the `orchestrator`, and only when whoever loads says `--full` as well. The report keeps the names, the hash of the line and the hash of the ledger.
- **What the ledger does not do.** It shows that the verdicts belong to these questions. It does not stop somebody who can write to the ledger, so **only the orchestrator loads into a shared database**, with its own copy of the ledger, until the agents that write questions run as a user who cannot write there.
- The same files again change nothing, as long as they were not loaded with another decision in between: then this one is made again, so full use can always be taken back. The operation id is a digest of what the run decided; after a new book or new digests, the same files are a new operation.
- A question that says something new gets the next version, and the versions before stay. One that says what an earlier version said is that version, so an old file loaded late takes nothing back.
- A new version nobody checked does not take the place of a confirmed one (`waiting_versions`). A `compare.json` that was read for one version says nothing about another.
- A question held by a later checker stops at once.

### The ideas of a lesson

`uv run python -m src.modules.s06_content_prep.load_ideas STEP …`, run by hand. An idea is smaller than a lesson and has its own mastery (D140); `skill` stays what it was, the type of one question. Tables `s06_content_prep.idea` and `question_idea`. No route and no other module reads them yet.

| Step | What it does |
|---|---|
| `questions BOOK FIRST_PAGE OUT` | writes what the first agent groups: the lesson's questions, newest versions, with their words |
| `blind IDEAS OUT` | writes what the second agent is given: the ideas and the questions, without the grouping, `skill`, sheets, hints, answer or solution, in another order |
| `compare IDEAS PLACED` | says how far the two agree, and changes nothing |
| `load IDEAS PLACED` | keeps the ideas, and the idea of each question both agree on. Refused whole under 90% |
| `confirm BOOK FIRST_PAGE` | the lesson's list was read and is accepted |

- A question the two place differently stays without an idea. One that both leave without an idea is not agreement.
- Every idea names sheets of its own lesson. All the lesson's questions are in both files, or nothing is loaded.
- An idea's id never changes and no idea goes. Two that are one are joined with `merged_into`. A changed idea waits to be confirmed again.
- An idea of another lesson or book cannot be named yet, so a workbook's lesson waits.

## 4. Practice: `/api/v1/practice/bank`

A signed-in student. Writes need `X-CSRF-Token`, `Idempotency-Key` and the active study device. Consent and a plan are needed except in the trial lesson (403, as in `docs/api-entitlements.md`). While an exam runs everything here answers 409 `exam_in_progress`.

| | Body | Answer |
|---|---|---|
| `GET /lesson?book=ID&first_page=N` | | `{"book_id", "first_page", "questions", "tried", "solved"}` |
| `POST /next` | `{"book_id", "first_page", "skip": false}` | `{"question": Question or null}` |
| `POST /similar` | `{"attempt_id"}` | Question |
| `POST /answer` | `{"attempt_id", "option": "a"}` | Question |
| `POST /hint` | `{"attempt_id", "level": 1}` | Question |
| `POST /solution` | `{"attempt_id"}` | Question |
| `GET /attempts/{attempt_id}` | | Question |

```json
{
  "attempt_id": "…", "activity_id": "TEST_SE1/p010/bank.gm.001", "book_id": "TEST_SE1", "first_page": 10,
  "stem": "كم يساوي $1+1$؟", "passage": null, "figure": null,
  "options": [{"id": "a", "text": "$1$"}],
  "seen_before": false,
  "hints_prepared": 2, "hints": [{"level": 1, "text": "…", "opened_at": "…"}],
  "tries": 1, "last_option": "a", "correct": false, "finished": false,
  "solution": null
}
```

- `solution`, once opened: `{"label": "حلّ المنصة", "answer": "c", "steps": ["…"], "why_wrong": [{"option": "a", "text": "…"}], "pages": [10, 11]}`. Show the reason of `last_option` first and the others when asked (D99).
- Until then nothing says which option is right. A wrong answer can be tried again. A right one, or opening the solution, finishes the attempt.
- `next` gives back the question left open in the lesson. `"skip": true` goes past it; it comes back later. Then come new questions in the teacher's order, the deeper additions, the mixed papers, and last those met and not solved. One solved in the last 30 days does not come. `question: null` means that is all for now; `tried` can then stay under `questions`, because a question another gave away is never given.
- `seen_before`: the student had it before. Show it as a review, never as new (D75).
- A question whose answer one the student met gives away is not given to them, and neither is one that gives away a question still ahead.
- `similar` gives a question on the same place of the reference bank, else on the same skill, from this lesson or an earlier one. The first question stays open. Most questions have none like them yet, so expect `no_similar_question` and offer `next`.
- `figure`: `{"svg", "description"}` as in an exam. `description` is null: the generator writes none.
- A repeated request with the same `Idempotency-Key` takes effect once, and answers with the question as it stands now.

| Code | Status | When |
|---|---|---|
| `no_bank_questions` | 404 | The lesson has none that may be given |
| `lesson_not_found`, `book_not_found` | 404 | No lesson starts there |
| `no_similar_question` | 404 | None like it is left for this student |
| `no_bank_attempt`, `no_such_option` | 404 | Also for another student's attempt |
| `hint_out_of_order` | 409 | The second hint before the first |
| `attempt_finished` | 409 | An answer after the right one or the solution |
| `question_withdrawn` | 409 | It was held or withdrawn meanwhile. Nothing is counted. Show `message` and ask for the next |

## 5. For other modules

- `s08_practice.bank.pick(db, student_id, use, lesson=(book, first_page), limit=n)`, or `like=(question_id, version)`: what this student may be given, without recording anything. With `Use.EXAM` nothing the student met is in it.
- `s07_quality.question_gate`: `usable_in_lesson`, `usable_like`, `read_usable`, `reveals_among`.
- `s08_practice.evidence.read_practice(db, attempt_id)`, for the receiver of `PracticeScored`. `counts_toward_mastery` is false for a question that can be guessed. **S11 does not listen yet.**

| Event | From | Names |
|---|---|---|
| `CandidateReady` | S06 | a question and its new version |
| `ReleaseApproved`, `ReleaseWithdrawn` | S07 | a question and its version |
| `PracticeScored` | S08 | the attempt |
| `HelpOpened` | S08 | the opening, as for a book's question |

## 6. The operator: `/api/v1/question-bank`

Permission `question_bank.read`; for withdrawing, `question_bank.withdraw`.

| | |
|---|---|
| `GET /counts` | by book, subject and lesson: `total`, `states`, `uses` |
| `GET /questions?book=ID&first_page=N&state=held` | a lesson's questions in order, with `reasons`, without their text |
| `GET /questions/{id}` | every version with its text, run, decision and pages |
| `POST /questions/{id}/withdraw` | `{"reason": "…"}`. At once, also for those who have it open. 409 `question_not_in_use`. The same version never comes back; a new checked one can |
| `GET /loads` | the loader's reports, the last first |

## 7. Not built

- The check of how a question is displayed, which D71 and D115 ask for beside the scientific one. Some Arabic options differ by a diacritic alone (`needs_diacritics` on the stored version): try the font before showing them.
- A specialist's or a teacher's review, and correcting a key (`KeyCorrected`, D41, D43).
- Showing a verse from the page's picture inside a question.
- MathLab sheets on a question of the bank, and a similar question for a question of the book.
- S11 reading `PracticeScored`, and S09 building an exam from the exam stock. `s09_exams.load` still asks for a teacher's approval of every exam question (D115).
