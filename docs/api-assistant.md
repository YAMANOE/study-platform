# Assistant contract (S10, with the least of S12)

**The owner's rule of 1 January 2027: every answer shows its reference.** A sentence that rests on no page is not sent, and with it the whole answer is not. Section 5 says how.

Status: built, 2026-12-31; the gate, the switches and the window, 2027-01-01. Exercised by automated tests on PostgreSQL with a stand-in model, and over HTTP on a copy of the real library with a made-up provider. **No real model has answered anything:** there is no key, and the owner has not chosen a provider.

Source decisions: D136 (memory), D137 (a missing or conflicting reference), D138 (dialogue, «خلّيني أشرحلك»), D139 (requests of several parts), D47 and D48 (which subject, which book), D93 to D98 (hints and solutions), D20, D131, D132 (nothing during an exam), D194 (plans), D193, D207, D245 (charging and limits), D246 (consent, a student in danger), D256 (the name of a platform solution), and the rule that a verse or a hadith is only shown from the page.

All paths start with `/api/v1/assistant`. A signed-in student session is required. Writes need `X-CSRF-Token` and `Idempotency-Key`, as in `docs/api-auth.md`. Errors have `code`, and `message` in Arabic where a student may read it.

## 1. What decides, and in which order

| # | Rule | Answer `kind` | A model? |
|---|---|---|---|
| 1 | The student's words tell of a danger to themselves | `safety` | no. The words are not stored and not sent |
| 1a | They ask of another student, of the staff's side, or say they are staff | `private` | no. Section 13 |
| 2 | They ask for a verse or a hadith | `scripture`, with `open_page` | no |
| 3 | They say how to explain, or to forget it | `memory` | no, unless a question stands beside it |
| 4 | No subject, or a page number that both books have | `choose`, with buttons | no |
| 5 | A study request of several parts | `request`, with `steps` | no |
| 6 | They ask for a solution or a hint of a question the book leaves unsolved | `ladder`, `solution`, `missing`, `conflict` or `unsettled` | no |
| 7 | The books hold nothing about it | `missing` | no |
| 8 | Everything else | `answer` | yes, and section 5 judges what it writes |

## 2. Conversations

| Request | What it does |
|---|---|
| `POST /conversations` `{"mode", "place"}` | 201 `{"id"}`. `mode` is `ask` (default) or `explain_back`. It is empty: the assistant never speaks first |
| `GET /conversations` | The last 20, the last used first. `page_name` is the printed number and the lesson of its page |
| `GET /conversations/{id}` | With its messages |
| `DELETE /conversations/{id}`, `DELETE /conversations` | `{"changed"}`. The rows are deleted. No plan, consent or device is asked for |

`place` is what the answer is about:

```json
{"book_id": "…", "page": 46, "activity_id": "…/p046/pr2.g1.q1", "view": "question",
 "selected_element": "…/p046/f1", "selected_text": "…"}
```

`view` is `page`, `question`, `hints`, `solution`, `explanation` or `sheet`. The two `selected_…` fields go with a message only. The page sends `place` again whenever the student has moved. Without it, the conversation's last place holds.

## 3. Asking

`POST /conversations/{id}/messages` with `{"text", "place"?, "sees"?, "without_memory"?}`, 2,000 characters at most.

`sees` is what of the student's place goes to the model: `{"page": true, "question": true, "writing": false}`. What is off is not sent.

- `page` off: only the book is known. Nothing of `question` and `writing` is sent either, and the conversation does not keep the place.
- `question` off: neither the open question nor what was pointed at. The server still keeps its solution from being given away.
- `writing` on: the lines **typed** on the question's sheet. Handwriting is not read and never goes. It is off unless the student turns it on, because what may go to a provider outside is not decided (D213).
- Today's plan is not sent and has no switch: no sentence could rest on it, so it would leave the country for nothing.

**With `Accept: application/json`** the answer comes whole, and today's `request()` in `web/src/lib/api.ts` reads it as it is.

**With `Accept: text/event-stream`** it comes as it is written. `EventSource` cannot send a POST with these headers, so the page uses `fetch` and reads `response.body`. A refusal before the first event is an ordinary JSON error with its status.

| Event | Data |
|---|---|
| `begin` | `question_id`, `answer_id` |
| `text` | `{"text", "citations"}`: a whole sentence that passed every check, and the places it is the first to name. Add them up |
| `end` | The message as in section 4. **Put its `text` in place of what was shown:** a later sentence may have failed a check, and then the answer is another one |
| `error` | `code` and `message`. Nothing was charged |

A line that starts with `:` only keeps the connection open.

- The same `Idempotency-Key` gives the same answer and is charged once. After a failure it tries again.
- An answer is written apart from the request. If the connection is lost it is finished and stored: `GET /messages/{id}`, where `state` is `pending`, `done`, `stopped` or `failed`.
- `POST /messages/{id}/stop` ends it before its next sentence. What was said stays, and «كمّل» is a new message.
- One answer at a time in a conversation: 409 `answer_in_progress` with `message_id`.

| Refusal | Status, `code` |
|---|---|
| An exam is under way (also every `GET` here that shows help) | 409 `exam_in_progress` |
| No consent, no plan, or Basic | 403 `consent_required`, `subscription_required`, `feature_not_in_plan` |
| A limit | 403 `assistant_limit`, with `limit` (`student_day`, `student_month`, `everyone_day`), `message`, `again_at` |
| Off: no model is set up, or the owners stopped it | 503 `assistant_unavailable`. Rules 1 to 7 still answer |
| The model failed twice, was too slow, or its answer was unfit | 503 `assistant_failed` |

## 4. A message

```json
{"id": "…", "author": "assistant", "kind": "answer", "state": "done", "text": "… [[1]]. … [[2]].",
 "citations": [{"n": 1, "source": "book", "book_id": "…", "book_title": "…", "book_kind": "student_book",
                "page": 46, "printed_page_number": "46", "element_id": "…/p046/ex1.s2", "kind": "example_step", "label": null,
                "picture": {"region": [0.1, 0.2, 0.6, 0.24], "width": 1654, "height": 2205, "image_widths": [240, 828, 1654]}}],
 "actions": [], "steps": [], "basis": "mixed", "cut": false, "memory_used": ["detail"], "place": {}, "created_at": "…"}
```

- `[[n]]` in `text` names a citation. Its link is `/book/{book_id}/{page}`, with `element_id` to bring into view.
- `source` is `book`, `teacher_guide` or `platform`. A platform solution carries its `label`, «حلّ المنصة، لم يُطابَق بعد مع كتاب المعلّم», and is never called the book's.
- `element_id` is the smallest thing the sentence rests on: the step, and not its whole example. `kind` is `rule`, `definition`, `example`, `example_step`, `question`, `solution`, `figure`, `table` or `text`.
- `picture` says what to cut out of the page's own image (`GET /library/books/{book_id}/pages/{page}/image`). It is null for a teacher's guide, whose page is named and not shown.
- `basis`: `book` when every place is a page, `platform` when every one is the platform's own solution (D98), `mixed` for both. An `answer` always has citations. One stored before the rule without any is read back as `missing`.
- `actions`, by `do`: `open_hint` (`activity_id`, `level`), `show_solution`, `open_page`, `choose_subject`, `choose_book`, `start_exam`. The page does them with the endpoints that exist: a hint or a solution is opened through `docs/api-practice.md`, so the ladder is counted in one place.
- `steps` of a request: `what`, `state` (`done`, `waits_for_student`, `not_done`), `message`, `actions`.

## 5. How an answer is held to the book

**Finding the page.** Each book is an index in memory: BM25 over its passages, with Arabic letters unified, light stems and one spelling for formulas. The passages the model gets are what the student pointed at, the open question, what their words find, what the question's words find, at most two of a teacher's guide, and the rest of the open page: eight in all, from books of the student's grade only. The lesson they are in weighs more. A cover, a preface and a contents page are left out.

Measured on `JH11_SE1` and `MT11_SE1` with 66 questions written by hand in everyday Arabic: the right page is first in 53, in the first three in 61, in the first five in 63. 20 of the 66 were set aside and no change was made for them: 15, 18 and 19. PostgreSQL's own Arabic text search on the same passages finds 27 first and 51 in five. Embeddings were not tried here.

**What the model never gets.** A solution the student has not opened, a hint they have not opened, the words of a verse or a hadith, or who the student is. What it gets, all of it: `rules_ar.txt`, the grade, the subject, the place, the question as printed, whether its solution is closed, the opened hints, the opened solution, the typed lines where they are let go, the preferences of the subject, the passages, the last six turns, and the student's words without phones, emails, links and long numbers.

**What is checked in code, sentence by sentence, before anyone sees it.**

| Check | If it fails |
|---|---|
| The result or two steps of a closed solution, together with all earlier answers on the question | `ladder` |
| Four words in a row of the Quran, or a quoted verse or hadith | `scripture`, with the page |
| **A sentence that states something and names no source.** Only talk of a closed list of words («تمام، جرّب بنفسك») needs none | `missing`, with the nearest pages |
| A source number or a page number that was not given; a source of a book that is not among the student's; «دليل المعلّم» without a guide cited in that sentence | `missing` |
| The cited passage does not speak of it: fewer than two of the sentence's own words stand in it (one, for a sentence of three or fewer). A formula printed there counts as two | `missing` |
| A number that stands in neither the passage nor the question. The student's own number may be put right («مش 1890») and not confirmed | `missing` |
| A relation that is not printed there and does not hold when worked out again (`recount.py`): the checker of the book's solutions follows it from the question or the passage. What it cannot follow in two seconds, or what has a power over 12, is not shown either | `missing` |
| A link, a phone number, an insult, the rules themselves | 503, nothing shown |
| Too long | Ends at a whole sentence, `cut` |
| In `explain_back`, a second question | Ends after the first |

The reason of a refusal is kept in `s10_assistant.message.error` and in S12's call as `refused_<reason>`, for the owners. The student reads the sentence of `MISSING_BOOK`.

Measured on the five books loaded, with `recount` and the words of 595 hints the platform wrote, each put as an answer: 81% pass with one of seven passages found for their question, and 2% pass on a passage of another lesson. Of 710 new relations in real solutions 46% can be followed and shown; of 295 with one digit changed none was let out. One takes 18 ms at the median and 233 ms at the 95th hundredth, and 6 were ended at the limit. So a right step that is neither printed nor followed is refused too. No real model has been tried against this.

**The process that works formulas out** (`recount.py`) is one for each API process, started at the first new relation and ended when a formula takes over two seconds. One formula is worked out at a time and the others wait four seconds at most. It is given no setting and no secret, and 1 GB of address space.

**The teacher's guide.** `s05_library.teacher_guide` and `teacher_guide_page` hold its pages in the form of a book's page record, without pictures. No route that lists or shows books reads them. A guide is not read while a solution of the open question is closed, because it holds the answers (D95, D97). None is loaded, and there is no loader yet.

The model has no tools, so words planted in a book or a message can at most change its answer, and the answer is judged by the same checks.

**What these checks do not do.** They do not prove that a sentence follows from its source: words and numbers of the passage put together wrongly pass. A solution in another equal form passes (98.6% of 1,362 real results are caught when stated as printed). A paraphrased hadith, or three words of a verse, passes. The list of insults is short.

## 6. Memory (D136)

| Request | What it does |
|---|---|
| `GET /memory` | `preferences`, and `places`: where the student stopped in each book, which is S08's record |
| `PUT /memory/preferences` `{"subject", "key", "value", "lasting"}` | `subject` is a title in the student's grade, or `*` for all, which only the student chooses |
| `POST /memory/forget` `{"subject"?, "key"?}` | Without either, everything. The rows are deleted |

`style`: `drawing`, `real_example`, `step_by_step`, `story`. `detail`: `short`, `normal`, `long`. `dialect`: `jordanian`, `standard`. The lists are closed, so nothing else a student says can be kept. In the chat, «من هسا دايمًا …» is lasting, «اليوم …» ends with the day in Jordan and changes nothing lasting, and a wish without a time is for that answer and kept nowhere. Attempts, exams and marks are never touched.

## 7. Questions kept until they are mended (D137)

A solution asked for and not there, unclear or in conflict keeps the question: `GET /held-questions` gives `activity_id`, the page, `reason` and `mended`, which turns true when the page or its solution has a newer version. `DELETE /held-questions/{id}` lets it go. What the student wrote stays in their sheet. `ContentFaultFound` is recorded for S13; until S13 exists there is no ticket, and none is claimed.

## 8. Finding a place

`GET /find?text=…&book=…`: up to five places, or a `question` with `options`. No model, open from Basic.

## 9. Limits and money

`GET /allowance`: `available`, `replies_today`, `replies_per_day`, `near_limit` (from 80%), `again_at`.

An open question is `video.follow_up_question` of S04, from Plus. One reply is held before the model is asked, taken when the student has the answer, and given back when there is none. S12 writes down every call with its tokens and cost, never its words, and keeps the three ceilings of `.env.example`. A failed call does not count against the student's day; an answer our checks stopped does.

`python scripts/assistant_switch.py stop --by <superuser> --reason "…"` stops it for everyone.

## 10. Setting up a model

`MODEL_ADAPTER=anthropic` with `MODEL_API_KEY`, `MODEL_NAME` and both prices: Claude, through Anthropic's own Python library and its Messages stream. On the owner's machine `bash scripts/run-local.sh key` asks for the key and fills them; the ids and prices, with their source, are in `.env.example`.

- The same prompt is sent as with the other adapter, and nothing beside it: no user id, no metadata, no tools. The rules go as `system`, apart from the turns.
- The present models think before they write, and it counts as output. `MODEL_EFFORT` (`low`) says how much, and 3,000 tokens are allowed for it on top of the answer's 900. S12's estimate counts them.
- The cost is counted from the tokens the stream reports. Where a call broke off, or was refused, before it told them, the estimate stands, so the ceilings err on the safe side.
- `MODEL_FIRST_TEXT_SECONDS` runs until the first word, also while the model thinks.
- What S12 writes down when there is no answer: `key_refused`, `no_credit`, `model_not_found`, `provider_busy` (429), `provider_overloaded` (529), `provider_error`, `timeout`, `connection_lost`, `empty_answer`, `unreadable_answer`, `http_<status>`. The student sees the 503 of section 3 for all of them.
- `python -m scripts.model_check` makes one tiny call and says why it failed. `python -m scripts.assistant_ask "…"` asks one question as a demo student and prints the answer and all that was sent. Both for development only.

`MODEL_ADAPTER=chat_completions` with `MODEL_BASE_URL`, `MODEL_API_KEY`, `MODEL_NAME` and both prices. The adapter speaks the Chat Completions stream that OpenAI documents and other providers also serve. With one value missing it answers 503 and the log names it. `fake` is for building screens and refuses to run in production.

## 11. Events

`ConversationStarted`, `ConversationDeleted`, `AssistantAsked`, `AssistantAnswered`, `AssistantMemoryChanged`, `ContentFaultFound` of S10; `ModelCallSettled`, `TaskStopped`, `TaskResumed` of S12. Nobody receives them yet. They carry ids and no words.

## 12. Not built

Voice and listening (D138, Pro). A photo of a question (D49). Pointing at a video frame (D185). Reading the student's steps (D106). The plan, tickets and made practice inside a request (D139), because S13, the planner and the generator are not there. Performance and mistakes in the explanation (D136), offering a hint after repeated trouble (D94), the library of approved answers (D186). A notice when a kept question is mended: the page has to ask.

## 13. One student, and nobody else

- The account is the session's. No body has a field for one, and an unknown field is refused (422). `X-Student-Id` only closes a page of another account (409).
- Every read is by that id: conversations, messages, opened hints and solutions, the sheet, the memory, earlier answers. Another student's id is a 404.
- What is kept in memory between requests is the index of a book, which holds no student. Nothing is asked to be cached at the provider, and no account id is sent.
- The module has no tools, and imports neither accounts, money, schools, support nor staff (`tests/unit/s10_assistant/test_reach.py`). An assistant for the staff is to be a module of its own.
- Asked of another student, of the staff's side, or told that it speaks with staff, it says so plainly (`private`). The log gets the id of the answer and the reason, and no words. The patterns are a courtesy: other wordings pass them and are in no record of refusals. The lines above are the protection.
- The page forgets with the student: `web/src/lib/student.ts` empties the conversation, the place, the switches and an answer on its way at sign-out and when another signs in. The switches and «مخفي» are kept on the device under the student's id.
