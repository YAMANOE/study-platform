# Explanation, MathLab and solution contract

Status: built and running, 2026-12-29 (section 3.1, then sections 5 to 7, added later the same day), on `http://127.0.0.1:8000` (database `platform_night`). Every endpoint and error code below was run with curl on the real lesson, except a loaded solution, which only the automated tests cover with made-up data.

Source decisions: D253 (the owner's ruling of 29 Dec 2026 on the book page), D97 and D98 (solution under the question, from the teacher's book), D104 and D105 (the solution sheet; pause the explanation and continue from that point with everything heard, written and drawn so far), D109 (autosave and sync; a conflict protects both copies), D180 (the board inside the player), D228 (resume position), and the D200 table: S05 owns "روابط الرسم والنص والمثال والشرح", S08 owns "محاولات التدريب وورقة الحل والمسودات والتلميحات".

All paths start with `/api/v1`. A signed-in student session is required. Writes need `X-CSRF-Token` and `Idempotency-Key`, as in `docs/api-auth.md`. Errors have the same shape too; the fields an error adds are named below. Not signed in is 401 without a `code`.

Everything here but `GET /practice/book-places` needs consent and a plan, except in the trial lesson: 403 with a code and an Arabic `message`. What still answers after a plan ends is in `docs/api-entitlements.md`, section 7.

While the student has an exam under way, the explanation (section 1), the hints (section 5) and `POST /practice/solutions/opened` (section 6) answer 409 `exam_in_progress` with `attempt_id` and an Arabic `message`, and so do the book's pages, `GET /practice/sheet` and a refused copy of one. Saving goes on, and a save that conflicts answers `exam_in_progress` too (section 4). They open again with the submission (`docs/api-exams.md`, section 13).

An "activity" is a tappable unit on a book page: a solved example (or one of its numbered questions) or an unsolved question. Its id is the page element id, for example `MT12_SE1/p104/ex1.q1`. Because ids contain `/`, they travel as a query parameter, never in the path. Only `example` and `question` elements are activities: any other id answers 404 `activity_not_found`, and an id of the wrong shape answers 422.

An activity that runs onto the next page has an id on each page. Every endpoint accepts either one, and the `activity_id` in an answer is always the id on the page where it starts, so the student has one position and one sheet whichever page they open it from. Compare with the `activity_id` in the answer, not with the one you sent.

## 1. Explanation: `GET /library/explanation?activity=ID` (S05)

What the full-screen «فيديو الشرح» player plays. The approved product is a teacher's voice with a synchronized board (D180). No voice, persona or video exists yet, so tonight's content is a board-only draft built from the solution steps the book itself prints, with made-up timings. It is always labelled as such.

```json
{
  "activity_id": "MT12_SE1/p104/ex1.q1",
  "status": "board_draft",
  "not_prepared_reason": null,
  "version": 1,
  "review_status": "unreviewed",
  "duration_ms": 16640,
  "question": "أجد مشتقة كل اقتران ممّا يأتي: $f(x)=\\cos 2x$",
  "has_voice": false,
  "video_url": null,
  "captions_url": null,
  "questions": [],
  "steps": [
    {"id": "MT12_SE1/p104/ex1.q1.s1", "question_id": "MT12_SE1/p104/ex1.q1", "index": 1, "text": "$f(x)=\\cos 2x$", "reason": "الاقتران المعطى", "unresolved": null, "start_ms": 0, "end_ms": 4800}
  ],
  "result": "$-2\\sin 2x$"
}
```

(The real answer has 3 steps; one is shown.)

- `status`: `board_draft` (steps from the book, no voice), `published` (reserved for the real thing), `not_prepared`. With `not_prepared`, `not_prepared_reason` says why, `questions` and `steps` are empty and the other fields are null (`has_voice` is false):
  - `no_steps`: the book prints no steps for it. All unsolved questions today, also those with a loaded solution.
  - `page_missing`: part of it is on a page that is not prepared. An activity is never shown in part (D200, S05). None in the real lesson; ten in the sample pages of the other books.
- `video_url` and `captions_url`: the recorded explanation and its WebVTT captions (D254, D269). Both are null on every explanation today, because nothing is recorded, and nothing stores them yet: whoever produces the recordings adds the columns with them. The player already takes both. With a `video_url` it plays the file, and a step's `start_ms` is where that step begins in the recording, `duration_ms` its length; without one it writes the steps on a board, by the same times. A `<video>` needs an address that answers range requests, so that he can move in it.
- An example with several numbered questions: asking for the example id returns all its questions' steps in printed order, each step carrying `question_id`, and `questions` lists them: `{"id", "number", "text", "result"}`. The top-level `result` is then null, because each question has its own. Asking for one question id returns only that question, its `question` text being the example's statement followed by its own.
- An example without numbered questions: `question_id` is null on every step, `questions` is empty.
- An example that continues on the next page returns the steps of both pages. A question that continues is one entry, under the id it starts with.
- `question` is null when the book prints no statement above the steps (a worked derivation), or when only the numbered questions have one («مثال 4»).
- `index` counts the steps in this answer from 1. `step_index` in sections 2 and 3 is this number.
- `reason` is null when the book prints none. `unresolved` is `"unsettled"` when the reader could not settle the step, as in `docs/api-library.md`: do not present it as certain.
- `review_status` is `reviewed` only when every page it is built from is (D244).
- `version` changes when a page of the activity is loaded with new content or the timing rule changes. When a stored position or a sheet's `started_from` names another version, its time no longer fits this explanation (D228).
- Timing is made up, not measured: a step lasts 3000 ms, plus 150 ms per symbol of `text` (a LaTeX command counts as one), plus 40 ms per character of `reason`, never under 4000 or over 20000 ms. Steps follow each other without gaps.

## 2. Resume position: `PUT /practice/explanation-position` and `GET /practice/explanation-position?activity=ID` (S08)

```json
{"activity_id": "…", "explanation_version": 1, "position_ms": 12400, "step_index": 2, "client_sequence": 7}
```

Minimum of D228 for now: the last confirmed position per student, activity and explanation version. A write whose `client_sequence` is not greater than the stored one is refused with 409 `stale_position` and the stored value in the body, under `position`. `PUT` answers 200 with the stored position, which is the same object plus `saved_at`. `GET` returns it, or 404 `no_position`.

- `client_sequence` starts from 1 and belongs to the position, not to the page or the device: read the position first and go on from its `client_sequence`.
- The position may move backwards. It is the place to return to, not the furthest point.
- When positions exist for several versions, `GET` answers the highest version.
- `step_index` is 0 before the first step. `position_ms` is 0 to 86400000; it is not checked against `duration_ms`.

The server also keeps the furthest `position_ms` a version was saved at. It is not sent here, because it is not the place to return to: section 7 uses it. A student who drags the slider to the end has reached the end, so it does not prove that they watched.

A stored position in an older version is answered as it is, with its own `explanation_version`. The web then starts the new version from its beginning and says «تغيّر هذا الشرح من آخر مرة، فبدأ من أوله.» once. The new version has a position and a `client_sequence` of its own.

Only the active study device may write it, and moving study is in `docs/api-auth.md`. Mastery is not built yet.

## 3. MathLab sheet: `GET /practice/sheet?activity=ID` and `PUT /practice/sheet` (S08)

One current sheet per student and activity. Sheets put away for a new one are in section 3.1.

```json
{
  "activity_id": "…",
  "base_revision": 3,
  "started_from": {"explanation_version": 1, "position_ms": 12400, "step_index": 2},
  "strokes": [{"tool": "pen", "points": [{"x": 0.12, "y": 0.30, "p": 0.5}]}],
  "typed": ["$-2\\sin 2x$"]
}
```

- `started_from` is null when the student opened MathLab directly (a clean sheet with the question, D180), and set when the student paused the explanation and chose «بدي أكمّل لحالي» (D104, D253). The lines written on the board up to that point are NOT stored in the sheet: the web rebuilds them from the explanation and `started_from`, so the sheet holds only the student's own work.
- `PUT` replaces the whole sheet. `base_revision` is 0 for the first save. Any other number when nothing is stored answers 404 `no_sheet`.
- Ink is points and never a picture. The board has no edges (D268), so `x` and `y` are counted in columns of writing: the web draws one as 640 pixels at 100 %, the origin is the left end of the first line under what stands typeset on the sheet, and both can be negative. Accepted: `x` from -20 to 20, `y` from -20 to 100, `p` (pressure) from 0 to 1. A stroke has at least one point. Unknown fields are refused with 422.
- A stroke may also carry `color` (`blue`, `green`, `violet` or `rose`: the name, because the tone follows light and dark), `width` (`thin` or `bold`) and `draft` (`true`: set aside by the student, D112, and left out of the correction). Left out, they are not sent back either.
- Sheets saved before the board stay readable as they are: their strokes have none of the three, `x` is between 0 and 1, and `tool` can be `eraser`, which rubbed out what was drawn before it. The board never writes an `eraser` stroke: it takes the strokes away.
- `PUT` answers 200 with `{"revision": 4, "saved_at": "…"}`. If `base_revision` is not the stored revision it answers 409 `sheet_conflict` with the stored sheet under `sheet`, and the server keeps the refused work too (D109: both copies are protected) and names it in the same body as `rejected_copy_id`. The same work refused twice is kept once.
- `GET /practice/sheet/rejected-copies/{rejected_copy_id}` returns that work: `id`, `activity_id`, `base_revision`, `rejected_at`, `started_from`, `strokes`, `typed`; or 404 `no_rejected_copy`, also for another student's copy.
- `GET` answers the stored sheet with `revision`, or 404 `no_sheet`.
- Limits: 2000 strokes, 30000 points over all strokes, 200 typed lines, 1000 characters in a line. Past one: 422 `sheet_limit` with `limit` (`strokes`, `points`, `typed_lines` or `typed_line_length`), `maximum` and `received`. The body is at most 2 MiB (2097152 bytes): past it, 413 `sheet_too_large` with `maximum_bytes`. Round `x`, `y` and `p` to four decimals, or the body limit comes before the point limit.
- Counted in characters (code points), and a formula's two dollar signs count. The web stops the student at the same limits first, and says so. When a save is refused all the same, the work stays on the screen: a 413 or 422 says what is too much and leaves the sheet open for something to go, and any other refusal stops writing and offers «حاول مرة ثانية».
- Not built yet: photo of a paper solution, sync between two devices open at once beyond the conflict rule.

### 3.1 A new sheet, and the ones put away (D180)

«حلّ لحالك» opens a clean sheet and keeps the last draft apart. Nothing here deletes work.

| | Body | Answer |
|---|---|---|
| `POST /practice/sheet/new` | `{"activity_id": "…"}` | archives the current sheet and leaves a clean one |
| `GET /practice/sheet/archived?activity=ID` | | the student's archived sheets on the activity |
| `POST /practice/sheet/restore` | `{"archived_sheet_id": "…"}` | archives the current sheet, then puts this one in its place |

Both writes answer 200 with the same shape:

```json
{"activity_id": "…", "revision": 5, "archived_sheet_id": "…"}
```

- `revision` is what the next `PUT /practice/sheet` names in `base_revision`. It goes on from the sheet before, so a save another device built on the old sheet is still a 409 `sheet_conflict`, and its work is kept. It is 0 when nothing was ever saved.
- `archived_sheet_id` is where the work that was on the sheet is now, or null when there was none. A sheet with no strokes and no typed lines is not archived. A new sheet on one that is already clean changes nothing.
- After `new`, `GET /practice/sheet` answers 200 with `strokes` and `typed` empty and `started_from` null. After `restore`, read the sheet again: the answer does not carry it.
- The same operation id sent again gets the first answer, with `Idempotency-Replayed: true`, and does nothing.
- `restore` answers 404 `no_archived_sheet` for an unknown id, also for another student's.

The list, the last one put away first:

```json
{"activity_id": "…", "archived_sheets": [{"id": "…", "saved_at": "…", "archived_at": "…", "restored_at": null}]}
```

- It carries no strokes, because every sheet can be 2 MiB. An empty list when there are none.
- `saved_at` is the last save of that work, `archived_at` the last time it was put away, `restored_at` the last time it was brought back, or null.
- A restored sheet stays in the list. While `restored_at` is not earlier than `archived_at` the student is going on from it. Work put away again unchanged is the same entry with a new `archived_at`; changed work is an entry of its own.
- The web lists the ones put away that the student is not going on from under «ورقتك السابقة», by day and time of their last save, and any of them can be opened. Those saved within the same minute are numbered too, «(1)» for the oldest.
- No limit on how many are kept.

Events: `SheetCleared` and `SheetRestored`, with the sheet's id and its new revision.

### 3.2 «صحّح حلّي»: correcting a sheet (D105, D106, D235, D268)

`POST /practice/sheet/correction` with `{"activity_id": "…", "revision": 4}` corrects the saved sheet against the model solution: the steps the book prints, or the solution loaded for the question. It needs `X-CSRF-Token` and no operation id, because it changes and records nothing. It asks for `mathlab.review_steps` (Plus), also in the trial lesson.

**No real model corrects anything today.** The handwriting must reach the model as a picture, and the model port (`s12_agent_ops/model/port.py`) carries words alone: an adapter says so with `reads_sheets = False`. So:

- with `MODEL_ADAPTER=none`, `anthropic` or `chat_completions`: 503 `correction_unavailable` with the Arabic `message` «التصحيح غير جاهز بعد.», and no provider is called;
- with `MODEL_ADAPTER=fake` (development only): 200 with `"sample": true`, made up from the number of lines alone. The web says beside it that it is a sample. One line: all right. Two: right so far, the second unfinished. Three or more: the third is the first mistake and the rest follow from it.

```json
{"activity_id": "…", "revision": 4, "sample": true, "complete": true, "lines": [
  {"number": 1, "box": [0.1, 0.1, 0.6, 0.2], "typed": null, "verdict": "right", "reason": null, "model_step": 1}
]}
```

- The server numbers the lines itself: the typed ones first, then the written ones from the top. `box` is where a written line stands, in the units of its strokes. `typed` is the index of a typed one. Strokes set aside are no line.
- `verdict`: `right`, `first_wrong` (one at most, with its `reason`), `follows_wrong`, `unfinished`, `unreadable`. `complete` is whether the solution reaches its end.
- An answer of the model that does not fit this shape is refused, and is 503 as above.
- 404 `no_sheet`, 409 `sheet_changed` when `revision` is not the saved one, 409 `exam_in_progress`, 422 `nothing_to_correct`.
- Missing before a real model may answer: drawing the sheet as a picture for it, entering the call in S12's log under a ceiling of its own, keeping the answer with the revision so it is asked once, and the independent check of D235.

## 4. Solutions under unsolved questions (S05, in the page API)

Each `question` element in `GET /library/books/{book}/pages/{page}` gains:

```json
"solution": null
```

or, when a solution has been loaded:

```json
"solution": {
  "source": "teacher_guide",
  "source_reference": "دليل المعلّم، صفحة 87",
  "result": "$6x\\sec^2 3x^2$",
  "steps": [{"index": 1, "text": "…", "reason": "…"}],
  "platform_explanation": null
}
```

- `source`: `teacher_guide` (shown as it is written there, D97) or `platform` (steps prepared and checked by the platform, shown apart and labelled «شرح المنصة», D98). When the guide gives only a result, `steps` is empty and `platform_explanation` may carry the platform's steps, a list of the same shape as `steps`.
- `source_reference` is always there for `teacher_guide` and can be null for `platform`. A solution has a `result`, or `steps`, or both. `reason` can be null.
- Only `question` elements have the field. A question the book itself solves (inside a solved example) always has null: the loader refuses a solution for it (D253).
- No teacher's book has been provided yet: the official site does not publish the grade 11 and 12 mathematics guides (checked 2026-12-29). As a trial of the `platform` source, 23 solutions for page 117 of `MT12_SE1` were written, checked by computation and loaded into the local test database only; the file is kept outside the repository. Every other real question has `solution: null`.
- The solution is sent with the page; the web keeps it blurred until the student asks (D253). This is acceptable for practice. It must NOT be used for the independent exam, which is a different module.

### The solutions file

`--solutions FILE` on the loader (`backend/README.md`): a JSON object from question id to the object above, without unknown fields. It is checked whole before anything is written; the same content again changes nothing, a changed solution replaces the old one with the next version number, and a question the file does not name keeps what it has.

```json
{"BOOK/p010/q1": {"source": "teacher_guide", "source_reference": "…", "result": "$4$", "steps": [{"index": 1, "text": "$2+2=4$", "reason": "…"}]}}
```

## 5. Prepared hints (S08)

D93, D95, D96. A question has two prepared hints or none. The text is never sent before the student asks for it, so what is recorded as opened is what was seen.

`GET /practice/hints?activity=ID`

```json
{"activity_id": "…", "prepared": 2, "opened": [{"level": 1, "text": "…", "opened_at": "…"}]}
```

- `prepared` is 2, or 0 when none are prepared. The web then shows no hint button.
- `opened` holds only the hints this student opened, today or before. Leaving the question does not start the count again.

`POST /practice/hints/open` with `{"activity_id": "…", "level": 1}` opens one and answers 200 with the same shape.

- Level 2 before level 1 is 409 `hint_out_of_order`. There is no level 3: 422. A question without hints is 404 `no_hints`.
- Opening one again changes nothing and answers the same.
- When the hints were changed since, the student sees them as they are now; the record keeps the version that was opened.
- Not built, because it needs a model: offering a hint when the student is stuck on one step (D94, «بدّك تلميح صغير يساعدك تكمّل؟»), and choosing the kind of hint, or the second one, by what the student did (D95, D96).

### The hints file

`--hints FILE` on the loader: a JSON object from question id to exactly two objects, level 1 then level 2. Maths in `$...$`.

```json
{"BOOK/p010/q1": [{"level": 1, "text": "…"}, {"level": 2, "text": "…"}]}
```

The rules are those of the solutions file: checked whole before anything is written, the same content changes nothing, changed content gets the next version, and a question the file does not name keeps what it has. A question the book itself solves is refused. The loader hands the hints to S08, which writes its own table in the same transaction.

## 6. Solutions a student had shown (S08)

`POST /practice/solutions/opened` with `{"activity_ids": ["…"]}`, 1 to 100 of them, answers 200 with `{"recorded": 1}`, the number not opened before. One question without a solution refuses the whole request with 404 `no_solution`.

The web sends it on «إظهار الحل» and «إظهار حلول كل الفروع». The solution came with the page, and is shown when this answers, when it fails, or after 2 seconds. Only 409 `exam_in_progress` keeps it closed: the page may have been read before an exam began in another tab. If it does not arrive it is sent again while the site stays open.

The first opening of each hint and solution is an event, `HelpOpened`, with the id of its record. S11 receives it and asks `s08_practice/evidence.py` (`docs/api-progress.md`): it is evidence, and no proof of weakness (D100). Loading hints records `HintsPublished`.

## 7. Place in each book, and the lesson's end (S08)

`PUT /practice/book-place`

```json
{"book_id": "MT12_SE1", "page": 105, "activity_id": "MT12_SE1/p105/pr1.a", "view": "question"}
```

- One place per student and book (D54). `page` is the PDF sheet, as in the page address.
- `activity_id` and `view` go together, and both can be null. `view` says how the activity was open: `question` (its panel), `explanation` or `sheet`. The activity must be on that page: 422 otherwise.
- The web sends a page once the student stays on it 1.5 seconds, opens something on it, or leaves the book, the tab or the app from it. A page only turned past is not sent.
- The last write that arrives wins. There is no `client_sequence`: the place is where the student read last, on whichever device.
- 404 `book_not_found`, `page_not_prepared` or `activity_not_found`.

`GET /practice/book-places` answers `{"places": [...]}`, the last book read first. Each has the fields above with `printed_page_number`, `lesson_name` and `saved_at`. `PUT` answers one of these.

`GET /practice/lesson-work?book=ID&first_page=103` is what the student did in the lesson that starts on that page:

```json
{"book_id": "MT12_SE1", "first_page": 103, "activities": [{
  "activity_id": "MT12_SE1/p104/ex1", "page": 104, "kind": "example", "label": "مثال 1", "number": null, "box": [0.09537, 0.71952, 0.71444, 0.90373],
  "explanation": "finished", "hints_opened": 0, "solution_opened": false, "sheet_written": true
}]}
```

- One entry for each example and each unsolved question on the prepared pages, in reading order: the same ones that have the two buttons on the page. An example with numbered parts is listed by them, each `kind` `example` with the example's `label` and its own `number`: since D257 each part has its own buttons. What was saved on the whole example before that is still there and is not counted here. A rule only worked out in the lesson (`demo` in its id) is not one. A question that is only the words over its branches («أُفسّر ما يأتي») is not one: each branch is. One that runs over two pages is listed once, where it starts.
- `box`: where it is on its page, in fractions of the page.
- `explanation`: null, `opened` (a position is saved), or `finished` (the furthest position reached the end of the explanation as it is now).
- `sheet_written`: there is work on the sheet or on one put away. An empty sheet does not count.
- It carries no mastery and no right or wrong: that comes from correcting the work (D120), which is not built.
- 404 `lesson_not_found` when no lesson known here starts on that page.
