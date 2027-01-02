# Exam contract (S09)

Status: built, 2026-12-29. Exercised by automated tests on PostgreSQL, by the browser tests of `web/tests/exams.spec.ts` against the stub and against the real backend, and by hand with a 20-question paper on a local database. No teacher has reviewed those questions.

Source decisions: D130 (time, a lost connection, submission), D131 (what is fixed on the paper), D132 and D133 (the number panel, the mark, the last saved choice is the answer), D134 (the result), D160 (devices), D122 and D123 (the paper is hidden offline; the watermark), D115 and D244 (a teacher approves every exam question), D207 (nothing takes effect twice), and the D200 table: S09 owns "نسخة أسئلة الجلسة ووسائطها ومؤقتها وإجاباتها ونتائجها", S07 the approval.

All paths start with `/api/v1`. A signed-in student session is required. Writes need `X-CSRF-Token` and `Idempotency-Key`, as in `docs/api-auth.md`. Errors have the same shape too; the fields an error adds are named below. What a plan opens is in section 8.

## 1. Before starting: `GET /exams` and `GET /exams/{exam_id}`

```json
{
  "id": "TEST-1", "title": "…", "subject": "الرياضيات", "grade": 11, "kind": "unit", "scope": "الوحدة 1",
  "lesson": null, "lessons": [{"book_id": "MT11_SE1", "first_page": 6}], "curriculum_version": null,
  "duration_minutes": 60, "question_count": 20, "total_marks": 20,
  "counted_by_school": false, "outage_allowance_seconds": 300, "review_status": "unreviewed",
  "attempt": {"id": "…", "state": "submitted", "started_at": "…", "submitted_at": "…", "score": 15, "percentage": 75, "running": null}
}
```

- `GET /exams` answers `{"exams": [...]}`: those of the student's grade and any other they have an attempt at. `?book=ID&first_page=6` gives the exams of the lesson that starts on that sheet.
- `kind` is `lesson` (then `lesson` names it) or `unit`. A custom exam and the ministerial simulation (D131) are not built.
- `lessons` are the ones it covers, in the order of the book, each by the sheet it starts on (`docs/api-library.md` has its name and its printed page). A lesson exam has its own one. Empty when the release did not say: the web then shows `scope`.
- `attempt.running` is there while the attempt is in progress: `{"remaining_ms", "ends_at", "stopped_by_fault", "answered", "other_device"}`. `other_device` is true when this device may not go on with it before section 6. The time is what would be left if this device went on now: for the holder a lost connection is made good, and for another device it is not (D160). Reading it changes nothing.
- `attempt` is null before the start. `score` and `percentage` are null until the submission.
- Reading either starts nothing. 404 `exam_not_found`.

## 2. Starting: `POST /exams/{exam_id}/attempts` (no body)

201 with the attempt of section 3. **The clock starts with it**, because it makes the paper available.

- One attempt for each student and exam, for good: 409 `attempt_exists` with `attempt_id`. The same operation id again answers with the same attempt.
- Only on the student's active study device (D160, `docs/api-auth.md`): 409 `study_on_another_device` when study is elsewhere. When no device studies, this one takes the place, and is registered if there is room. 409 `device_not_registered` when there is none. A refused start takes nothing.
- From here until the submission, hints, explanations and solutions are closed: section 13.

## 3. The attempt: `GET /exams/attempts/{attempt_id}`

```json
{
  "id": "…", "exam_id": "TEST-1", "state": "in_progress",
  "clock": {"remaining_ms": 2460000, "ends_at": "…", "allowance_left_ms": 0, "stopped_by_fault": false, "contact_every_ms": 5000},
  "receipt": null,
  "title": "…", "subject": "…", "kind": "unit", "counted_by_school": false,
  "questions": [{"id": "q1", "text": "كم يساوي $1+1$؟", "figure": {"svg": "<svg …>", "description": null}, "options": [{"id": "a", "text": "$2$"}], "marks": 1}],
  "answers": [{"question_id": "q1", "option_id": "a", "sequence": 3, "saved_at": "…", "marked": false}]
}
```

- The questions, figures and order of options are those of the version the attempt started with, however often it is read and whatever was published since.
- **No answer, solution, explanation or name of the idea is ever sent before the submission.** The key is in a table of its own, which only scoring and section 7 read.
- After the submission `state` is `submitted`, `clock` is null, `questions` and `answers` are empty and `receipt` is the receipt.
- Another student's attempt is 404 `attempt_not_found`. From another device: section 6.

## 4. The clock (D130)

The server keeps it. The page shows what the server last said and counts down between two answers; it never sends a time.

`POST /exams/attempts/{attempt_id}/presence` with `{"away": false, "viewing": "q3"}` answers `id`, `exam_id`, `state`, `clock` and `receipt`. An open paper sends it every `contact_every_ms`, and at once when the question changes. Every other request about the attempt counts as contact too.

- **A lost connection** is a silence of more than 10 seconds between two contacts from the same device. It counts from the last contact, the last moment the connection is known to have worked, so it can be up to 5 seconds longer than the real one.
- The clock stops for it while there is allowance: five minutes for the whole attempt. Past that it runs, connected or not. **A counted school exam has none.**
- `away: true` says that the student left the page while connected. The silence after it is not a lost connection, and the clock runs. The page sends it when it is hidden or closed.
- `ends_at` is when the time ends if nothing stops the clock from now on. It is the server's moment, so the page never works it out from its own clock.
- `viewing` is the question on the screen. The time on each question (section 7) is measured from it.
- **When the time ends** the last confirmed answers are submitted, once. Whoever looks first does it: the student, or a job that runs every minute (`exams:submit_due`; it needs the worker and the scheduler of `backend/README.md`). The receipt has the moment the time ended and not the moment it was noticed. A student who is offline then has the rest of the allowance first.
- **A proven fault of the platform** stops the clock for its whole length and takes nothing from the allowance, also in a counted exam. It is recorded with `backend/scripts/exam_fault.py`: `open` before the API starts again, `close` after, or `record` for one that is over. While one is open no attempt runs out of time and `stopped_by_fault` is true: the page then says that the clock stands still and why, from its next contact, at most 5 seconds later, until the first contact after `close`. An attempt handed in before the fault was recorded is not opened again; the script says how many there are.

D130's example, as the tests measure it: 10 minutes in, 2 minutes offline, 8 minutes on, 4 minutes offline. After the first `remaining_ms` is still 50:00 and the allowance 3:00. After the second it is 41:00 and 0:00: of 42:00, one minute was spent.

## 5. Answers and marks

`PUT /exams/attempts/{attempt_id}/answers` with `{"question_id": "q1", "option_id": "a", "sequence": 3}` answers 200 with the stored answer.

- The 200 is the only confirmation there is. The web says «حُفظ اختيارك» after it and never before.
- The last choice stored is the answer (D133). `sequence` grows with every choice under a question, on whichever device: read the stored one and go on from it. A choice whose `sequence` is not greater is 409 `stale_answer` with the stored one under `answer`.
- The same operation id again gets the first answer and changes nothing, also after the submission. With another choice it is 409 `operation_id_conflict`.
- After the submission, or once the time has ended: 409 `attempt_submitted` with the `receipt`. It was not counted.
- 404 `no_such_option` for a question or option that is not on the paper. An answer can be changed and not taken back.

`PUT /exams/attempts/{attempt_id}/marks` with `{"question_id": "q1", "marked": true}` is «علّم للمراجعة», with the same answer and refusals. A marked question without a choice is still blank.

## 6. Another device: `POST /exams/attempts/{attempt_id}/move` (no body)

One device holds a running attempt: the one it was started on or moved to, and only while that is the active study device. Any other gets 409 `attempt_on_other_device` with `attempt_id`, `answered` and `last_saved_at`, and nothing of the paper. So does the holder itself once study moved away. Signing in elsewhere or looking takes nothing, not even a free study place. A submitted attempt answers with its receipt on every device.

**The attempt follows study, and study leaves a running exam only with the password** («بعد التحقّق», D160). Two requests:

1. `POST /students/me/study-device` with `{"version", "password"}` (`docs/api-auth.md`). S01 checks the password; there is no second check here. Without it: 403 `study_confirmation_required`, and the first device goes on undisturbed.
2. `move`. It asks S01 whether study is here (409 `study_on_another_device`, `device_not_registered`) and came with the password (403 `study_confirmation_required`). The same operation id again moves nothing.

`move` makes the caller's device the holder and answers as section 3. From then on the first gets the 409. The attempt, the answers and the allowance go on as they were. **The time since the first device was last heard of is spent**, because moving gives none.

Between the two steps neither device answers, and the clock runs as for any silence. If study goes back to the holder without `move`, that silence counts as a lost connection: it uses the allowance that is left and no more.

## 7. Submission and result

`POST /exams/attempts/{attempt_id}/submit` (no body) answers 200 with the receipt:

```json
{"receipt_id": "…", "attempt_id": "…", "submitted_at": "…", "submitted_by": "student", "answered": 18, "question_count": 20}
```

- One receipt for each attempt, whatever arrives and however often: a second press, a retry, or a press after the time ended (`submitted_by` is then `time`). The table's key makes a second one impossible.
- When no answer comes, read the attempt: `submitted` means that it arrived. Do not send it again before the student says so.

`GET /exams/attempts/{attempt_id}/result`, from any device, is 409 `not_submitted` until then, and 409 `exam_in_progress` while another exam of the student runs, because its solutions would help there. It answers `started_at`, `score`, `total_marks`, `percentage` (to the nearest whole number), `correct`, `wrong`, `blank`, `review_status`, the `receipt`, and `questions`: each as on the paper, with `option_id` (null when blank), `outcome` (`correct`, `wrong`, `blank`), `answer`, `solution` (a list of steps), `why_wrong` (of the option chosen, or null), `idea`, `lesson` (which of the exam's it is from, or null; it is never told before), `place` (`{"book_id", "page", "boxes"}`: the book, the sheet and the regions on it, each `[left, top, right, bottom]` as shares of the page; null when the release did not say, and never told before, D278), `spent_seconds` and `changes` (every confirmed choice in order).

- The solution of a blank question comes with it. The web shows it only when asked (D134).
- Trying a blank question in the review is not stored and changes nothing.

## 8. What a plan opens

| Endpoint | Feature key | When a plan ends |
|---|---|---|
| `GET /exams`, `GET /exams/{exam_id}` | `exam.scopes` | open |
| `POST /exams/{exam_id}/attempts` | `exam.session` | locked |
| everything on a running attempt (sections 3 to 7) | `exam.session` | open, so a running exam is never cut (D199, D200) |
| `GET …/result` | `exam.results` | open |

All are in Basic. "Open" needs a plan that once covered them, and consent: once it is withdrawn nothing here answers. The exam of a trial lesson is open to everyone (D238). 401 and 403 are as in `docs/api-entitlements.md`.

## 9. The exam file

`uv run python -m src.modules.s09_exams.load --exam FILE --scripture-digests DIR (--ledger FILE | --unreviewed)`. The contract is `s07_quality/exam_release.py`, which belongs to S07 and is what its approval will send; until S07 exists the file stands in for it.

An exam for students is refused unless all of this holds:

- Every question names who approved it.
- The ledger has a line for this very file, and its last one says `{"exam_sha256", "generator_agent", "checker_agent", "recorded_by": "orchestrator", "use": "exam"}` with three different names, read as the ledger of the question bank is (`docs/api-question-bank.md`, section 3). It catches mistakes and not a forger: on a shared database, whoever keeps the ledger runs the loader.
- No words of a verse or a hadith in any field, drawings included, against the digests (`docs/scripture-digests.md`) and the pages of its lessons. So the exam names its lesson or lessons, and the library has them. What may be chance is refused too: the refusal names digests, and a line of `cleared.jsonl` with the id `EXAM/QUESTION` lets them pass once somebody looked at the page.
- No invisible characters, Persian letters or ready-joined forms: words written with them would pass unseen.

`--unreviewed` asks for no name and no line, works in development alone, and marks the exam whatever names it holds. Words of a verse or a hadith stop it too; the pages of its lessons are not compared.

```json
{
  "id": "TEST-1", "title": "…", "subject": "الرياضيات", "grade": 11, "kind": "unit", "scope": "الوحدة 1", "duration_minutes": 60,
  "questions": [{
    "id": "q1", "text": "كم يساوي $1+1$؟", "figure": {"svg": "<svg …>", "description": "…"},
    "options": [{"id": "a", "text": "$2$"}, {"id": "b", "text": "$3$", "why_wrong": "…"}],
    "answer": "a", "solution": ["$1+1=2$"], "idea": "…", "marks": 1, "approved_by": "…",
    "place": {"book_id": "MT11_SE1", "page": 8, "boxes": [[0.1, 0.2, 0.9, 0.35]]}
  }]
}
```

- `approved_by` names the teacher. With `--unreviewed` it is not kept, and the student is told.
- A lesson exam has `"kind": "lesson"` and `"lesson": {"book_id", "first_page"}`. `"counted_by_school": true` makes a counted school exam. Who may see one waits for S02: today it is listed like any other.
- A unit exam may name its lessons: `"lessons": [{"book_id", "first_page"}]`, and each question may then name one of them in `"lesson"`. Both are optional. An exam loaded before 2026-12-31 without them is still "unchanged" when its file is loaded again.
- `place` is where the book has the question or what it asks about, by the PDF sheet. `boxes` and `place` itself are optional, and a file loaded before it existed is still "unchanged".
- A figure is SVG of at most 256 KiB that points at nothing outside itself. `description` must not give the answer away.
- Checked whole before anything is written. The same content changes nothing; changed content is a new version, and attempts keep theirs.

## 10. Events

`ExamPublished` (the exam's id and version), `AttemptStarted`, `SaveAnswer`, `AttemptMoved`, `AttemptSubmitted`, `ExamScored` (the attempt's id, with a version that grows with each), `PlatformFaultRecorded`. None carries an answer or a score: a receiver asks S09. S11 receives `ExamScored` and asks `s09_exams/evidence.py` (`docs/api-progress.md`); nobody receives the others yet.

## 11. The web

| Address | For |
|---|---|
| `/exams` | «امتحاناتي»: running, not started, submitted. Reached from «تقدّمي» and «موادي» |
| `/exams/{exam_id}` | what it covers, the rules and «ابدأ الامتحان», or where a running one stands |
| `/exam/{attempt_id}` | the paper, outside the shell of the other pages: no way to a book, a hint or the plan |
| `/result/{attempt_id}` | the result and the review |

These follow the approved boards J70 to J74 (31 Dec 2026). The time is shown in minutes and as the hour it ends; `data-time-left` has it to the second. The draft beside a question (D132) is in the page's memory alone: it goes with the page, and is not on the server.

Offline the paper is not covered but gone: the page keeps none of it and reads it again at the return. An answer that takes more than 5 seconds, or a 5xx, counts as a lost connection. A choice that was never confirmed is sent again at the return with its operation id.

## 12. Not built

The custom exam, the ministerial simulation with its review time, leaving out questions the student has seen, the second equivalent form and its comparison (D131); keeping the pen draft of each question on the server, and the printed bubble sheet (D132); a school exam that opens at an hour; progress chart and timeline in «امتحاناتي» (D135); video, performance analysis and new exercises in the result (D134); a corrected key after scoring (D43, D114).

## 13. No book and no help while an exam runs (D20, D131, D278)

For another module, from `s09_exams/access.py`:

| | |
|---|---|
| `no_exam_running` | in a route's `dependencies`: 409 `exam_in_progress` with `attempt_id` and an Arabic `message` |
| `has_running_exam(db, student_id)` | only looks |

- Name `no_exam_running` **before** `require_study_device()`. It hands in an exam whose time ran out, which commits, and the place held for a write lasts only until a commit.
- Closed: `GET /library/explanation`, `GET /practice/hints`, `POST /practice/hints/open`, `POST /practice/solutions/opened`, and the result of an earlier exam. A repeated operation id is refused too.
- Closed since D278, whatever the exam's subject: a page, its picture (a copy the browser kept is not confirmed), the parts of a lesson (`/books/{book}/lessons/{first_page}`) and the contents pages.
- Open in the library: the books, subjects, covers, and the lists of lessons and prepared pages. They give names and numbers, nothing printed on a page.
- The student's own sheets and the copies a conflict refused are closed for reading: an earlier solution is a reference too (D278). Work can still be saved. A save that conflicts answers `exam_in_progress` instead of `sheet_conflict`, so that it does not bring the stored sheet, and the refused work is kept. Positions, places and the list of archived sheets, which has dates alone, stay open.
- What another tab had on its screen before the exam began stays there until it is asked for again. The web asks the server before it shows a solution it already has.

## 14. The request limit

100 requests a minute for each student and route address, by default (`DEFAULT_RATE_LIMIT_LIMIT`). Twenty questions opened, answered, changed, marked and unmarked within one minute, with the contacts of that minute, used 40 of 100 at the most (answers 40, marks 40, presence 32). Past the limit: 429 with `Retry-After`. The page keeps the paper open, says that the choice is not saved yet and sends it again; the other addresses still answer.
