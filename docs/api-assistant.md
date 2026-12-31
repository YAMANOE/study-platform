# Assistant contract (S10, with the least of S12)

Status: built, 2026-12-31. Exercised by automated tests on PostgreSQL with a stand-in model, and over HTTP on a copy of the real library with a made-up provider. **No real model has answered anything:** there is no key, and the owner has not chosen a provider.

Source decisions: D136 (memory), D137 (a missing or conflicting reference), D138 (dialogue, «خلّيني أشرحلك»), D139 (requests of several parts), D47 and D48 (which subject, which book), D93 to D98 (hints and solutions), D20, D131, D132 (nothing during an exam), D194 (plans), D193, D207, D245 (charging and limits), D246 (consent, a student in danger), D256 (the name of a platform solution), and the rule that a verse or a hadith is only shown from the page.

All paths start with `/api/v1/assistant`. A signed-in student session is required. Writes need `X-CSRF-Token` and `Idempotency-Key`, as in `docs/api-auth.md`. Errors have `code`, and `message` in Arabic where a student may read it.

## 1. What decides, and in which order

| # | Rule | Answer `kind` | A model? |
|---|---|---|---|
| 1 | The student's words tell of a danger to themselves | `safety` | no. The words are not stored and not sent |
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
| `GET /conversations` | The last 100, the last used first |
| `GET /conversations/{id}` | With its messages |
| `DELETE /conversations/{id}`, `DELETE /conversations` | `{"changed"}`. The rows are deleted. No plan, consent or device is asked for |

`place` is what the answer is about:

```json
{"book_id": "…", "page": 46, "activity_id": "…/p046/pr2.g1.q1", "view": "question",
 "selected_element": "…/p046/f1", "selected_text": "…"}
```

`view` is `page`, `question`, `hints`, `solution`, `explanation` or `sheet`. The two `selected_…` fields go with a message only. The page sends `place` again whenever the student has moved. Without it, the conversation's last place holds.

## 3. Asking

`POST /conversations/{id}/messages` with `{"text", "place"?, "without_memory"?}`, 2,000 characters at most.

**With `Accept: application/json`** the answer comes whole, and today's `request()` in `web/src/lib/api.ts` reads it as it is.

**With `Accept: text/event-stream`** it comes as it is written. `EventSource` cannot send a POST with these headers, so the page uses `fetch` and reads `response.body`. A refusal before the first event is an ordinary JSON error with its status.

| Event | Data |
|---|---|
| `begin` | `question_id`, `answer_id` |
| `text` | `{"text"}`: one or more whole sentences that passed every check. Add them up |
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
                "page": 46, "printed_page_number": "46", "element_id": "…/p046/p1", "label": null}],
 "actions": [], "steps": [], "basis": "mixed", "cut": false, "memory_used": ["detail"], "place": {}, "created_at": "…"}
```

- `[[n]]` in `text` names a citation. Its link is `/book/{book_id}/{page}`, with `element_id` to bring into view.
- `source` is `book`, `teacher_guide` or `platform`. A platform solution carries its `label`, «حلّ المنصة، لم يُطابَق بعد مع كتاب المعلّم», and is never called the book's.
- `basis`: `book` when every sentence names its place. `platform` or `mixed` when some of it does not, and that is shown as «شرح المنصة» (D98).
- `actions`, by `do`: `open_hint` (`activity_id`, `level`), `show_solution`, `open_page`, `choose_subject`, `choose_book`, `start_exam`. The page does them with the endpoints that exist: a hint or a solution is opened through `docs/api-practice.md`, so the ladder is counted in one place.
- `steps` of a request: `what`, `state` (`done`, `waits_for_student`, `not_done`), `message`, `actions`.

## 5. How an answer is held to the book

**Finding the page.** Each book is an index in memory: BM25 over its passages, with Arabic letters unified, light stems and one spelling for formulas. The passages the model gets are the open question, what the student pointed at, what their words find, what the question's words find, and the rest of the open page, eight at most. A cover, a preface and a contents page are left out.

Measured on `JH11_SE1` and `MT11_SE1` with 66 questions written by hand in everyday Arabic: the right page is first in 53, in the first three in 61, in the first five in 63. 20 of the 66 were set aside and no change was made for them: 15, 18 and 19. PostgreSQL's own Arabic text search on the same passages finds 27 first and 51 in five. Embeddings were not tried here.

**What the model never gets.** A solution the student has not opened, a hint they have not opened, the words of a verse or a hadith, or who the student is. What it gets, all of it: `rules_ar.txt`, the grade, the subject, the place, the question as printed, whether its solution is closed, the opened hints, the opened solution, the preferences of the subject, the passages, the last six turns, and the student's words without phones, emails, links and long numbers.

**What is checked in code, sentence by sentence, before anyone sees it.**

| Check | If it fails |
|---|---|
| The result or two steps of a closed solution, together with all earlier answers on the question | `ladder` |
| Four words in a row of the Quran, or a quoted verse or hadith | `scripture`, with the page |
| A source number or a page number that was not given; a year that stands in no source; a sentence that shares no word with its source; «دليل المعلّم» without one; no source at all when no question is open | `missing`, with the nearest pages |
| A link, a phone number, an insult, the rules themselves | 503, nothing shown |
| Too long | Ends at a whole sentence, `cut` |
| In `explain_back`, a second question | Ends after the first |

The model has no tools, so words planted in a book or a message can at most change its answer, and the answer is judged by the same checks.

**What these checks do not do.** They do not prove that a sentence follows from its source. A solution in another equal form passes (98.6% of 1,362 real results are caught when stated as printed). A paraphrased hadith, or three words of a verse, passes. The list of insults is short.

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
