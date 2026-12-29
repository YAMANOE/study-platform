# Library API contract (S05 library and reader)

Status: built. Every endpoint and error below was run with curl on 2026-12-29 against local PostgreSQL and Redis, and is covered by automated tests with a made-up book.

## Local test server

- Address `http://127.0.0.1:8000`, database `platform_night` (18 lesson pages of `MT12_SE1`, 48 sample pages from all five books).
- Start: `sh /home/claude/work/run/start-api.sh`, which runs this and logs to `/home/claude/work/run/api.log`:

```
cd /home/claude/study-platform/backend
POSTGRES_DB=platform_night SESSION_SECURE_COOKIES=false SECRET_KEY=$(openssl rand -hex 32) \
  nohup setsid .venv/bin/uvicorn src.interfaces.main:app --host 127.0.0.1 --port 8000 \
  > /home/claude/work/run/api.log 2>&1 < /dev/null &
```

- It has no fixed account: register one (`docs/api-auth.md`), then sign in. The secret changes at each start, so earlier operation ids are refused after a restart.
- Load the pages again, which changes nothing when they are the same (from `backend/`):

```
B=/home/claude/work/books/out
POSTGRES_DB=platform_night uv run python -m src.modules.s05_library.load --records $B/records --pages $B/pages --book-meta $B/book-meta.json
```

## What it is

All paths start with `/api/v1`. Every call needs a signed-in student session (cookie), as in `docs/api-auth.md`. All calls here are reads, so no CSRF header and no operation id.

The lists are open to every student. A page, its image and an explanation need consent and a plan, except in the trial lesson: 403 with a code and an Arabic `message` (`docs/api-entitlements.md`, sections 5 and 7).

Decisions behind it: D45 (the original page is kept untouched; the student reads it with an interaction layer on top), D179 (whole page shown), D14 (student book and workbook are separate books with their own numbering), D123 (faint watermark with an account code), D244 (content a teacher has not reviewed is marked).

## `GET /library/books`

```json
{"books": [{
  "id": "MT12_SE1",
  "title": "الرياضيات",
  "kind": "student_book",
  "grade": 12,
  "semester": 1,
  "page_count": 198,
  "pages_available": [103, 120],
  "pages_prepared": 18,
  "review_status": "unreviewed",
  "trial_lesson": {"first_page": 103, "last_page": 120}
}]}
```

- `kind`: `student_book` or `workbook`.
- `pages_available`: first and last page that has a record. Pages outside it answer 404 `page_not_prepared`, and so do pages inside it that have no record: the four sample books have gaps.
- `pages_prepared`: how many pages have a record, to say plainly how much of the book is there.
- Only books with at least one prepared page are listed, whatever the student's own grade.
- `review_status`: `unreviewed` (read by one reader, no teacher yet), `reviewed` (every prepared page of the book is reviewed). Everything is `unreviewed` today. The web shows a visible note on unreviewed content.
- `trial_lesson`: the lesson of the subject that opens without a plan or consent (D238, D246), or null when it is in another book or not chosen yet.

### Choosing the trial lesson

In the loader's book list, `"trial_lesson": 103` on a book names the sheet the lesson starts on. The loader works out where it ends. Left out, the book keeps the one it has; `null` takes the mark away. A page no loaded lesson starts on is refused, and so is a second one in the same subject (same title and grade).

**The plan names no lesson: the owners must choose one for each subject.** In the local database only, the chain rule lesson is marked as a stand-in. Its list is `/home/claude/work/run/trial/book-meta-trial.json`.

## `GET /library/books/{book_id}/lessons`

```json
{"lessons": [{
  "unit_number": "3", "unit_name": "التفاضل وتطبيقاته",
  "lesson_number": "3", "lesson_name": "قاعدة السلسلة",
  "first_page": 103, "last_page": 120, "prepared": true
}], "other_parts": [{
  "unit_number": "3", "unit_name": "التفاضل وتطبيقاته",
  "title": "اختبار نهاية الوحدة", "first_page": 146, "last_page": 147
}]}
```

Only lessons the records know about are listed, in page order. `prepared` is true when every page from `first_page` to `last_page` has a record. The unit and lesson numbers and names can be null when the page did not settle them.

`other_parts` are the runs of pages that are in no lesson: the opening of a unit, its test, «أستعد لدراسة الوحدة» in a workbook, the contents, an appendix, in page order. `title` is the first-level heading printed over them, without the English name under it, or the line at the page's top edge where the heading is only the unit's name. It is null where the book prints nothing but the unit itself: that is the unit's opening. `unit_number` and `unit_name` are null for a part of no unit. A page without a heading of its own goes on with the part before it.

The web calls the page at a lesson's end by the lesson's `first_page` (`docs/api-practice.md`, section 7). Two lessons that start on the same page could not be told apart there; no loaded book has that.

## `GET /library/books/{book_id}/pages`

```json
{"pages": [{"page": 103, "printed_page_number": "103"}]}
```

Every page that can be opened, in order. The web uses it to open a page by the number printed on it (D121) and to say which pages of a lesson are missing. 404 `book_not_found`.

## `GET /library/books/{book_id}/pages/{page}`

`page` is the PDF sheet number. The printed number is returned separately and is what the student sees.

```json
{
  "book_id": "MT12_SE1",
  "page": 104,
  "printed_page_number": "104",
  "width": 1241, "height": 1654,
  "image_url": "/api/v1/library/books/MT12_SE1/pages/104/image",
  "image_widths": [828, 1241],
  "previous_page": 103, "next_page": 105,
  "lesson": {"lesson_number": "3", "lesson_name": "قاعدة السلسلة", "first_page": 103, "last_page": 120},
  "review_status": "unreviewed",
  "elements": [ ... ],
  "relations": [ ... ],
  "help_closed": null
}
```

`help_closed` is null, or `{"attempt_id", "message"}` while the student has an exam under way: every `solution` on the page is then null, whether or not one is loaded (`docs/api-exams.md`, section 13).

`previous_page` and `next_page` are the sheets directly before and after, and null when that sheet has no record: a gap is never skipped over. `printed_page_number` is null when the page prints none. `lesson` is null on a page outside any lesson, such as a unit opening: `other_parts` above names it. When two lessons share a page, it is the one that starts first.

A page number that is not a whole number from 1 up answers 422.

`elements` come in reading order. They are the page record's elements with the fields the reader needs, nothing dropped that the web could use:

Every field in this table is on every element, and is null where it does not apply (`text` is `""` and `segments` is `[]`).

| Field | Meaning |
|---|---|
| `id` | stable id, `BOOK/pNNN/key` |
| `parent_id` | id of the containing element, or null |
| `type` | `heading`, `paragraph`, `definition_law`, `equation`, `table`, `figure`, `figure_part`, `example`, `question`, `solution_step`, `practice` and the other types in the page record schema |
| `reading_order` | integer |
| `bbox` | `[x0, y0, x1, y1]`, fractions of the page, origin top-left |
| `text` | the original text; maths inside `$...$` as LaTeX |
| `segments` | language, direction and function of each part (D102) |
| `printed_label` | for example «مثال 1», when the page prints one |
| `number` | question number as printed |
| `step_number`, `reason` | for a solution step: its order and the printed reason beside it, when there is one |
| `result` | printed final result, when there is one |
| `label` | for an `option`: its letter. For a `figure_part` whose `part_kind` is `label`: the printed label. Null on axes, curves, points and other parts, whose `text` holds what is printed on them, tick numbers included |
| `unresolved` | `"unsettled"` when the reader could not settle something, else null: the web must not present this element as certain. The reader's own note is not sent |

Sent only on the types that have them:

| Type | Fields |
|---|---|
| `heading` | `level`, `governs` (element ids) |
| `paragraph` | `role`: `body`, `side_note`, `caption`, `running_header` |
| `definition_law` | `name`, `conditions`, `domain`, `symbols`, `exceptions` |
| `equation` | `latex` |
| `table` | `direction`, `cells` (`row`, `column`, `row_span`, `column_span`, `header`, `text`, `bbox`), `units`, `footnotes` |
| `figure` | `figure_kind`, `title`, `legend`, `axes`, `scale`, `visible_relations` |
| `figure_part` | `part_kind`: `label`, `point`, `line`, `curve`, `axis`, `region`, `object` |
| `example` | `givens`, `required` |
| `solution_step` | `method` (which printed method the step belongs to, from 1), `reason_segments`, `reason_bbox` |
| `practice` | `shared_content` (element ids) |

`visible_relations`, `scale` and `figure_kind` are the reader's description of a drawing, not words printed in the book.

`relations`: `{"type": ..., "source": id, "target": id}`. Types: `solution_step_of`, `sub_question_of`, `option_of`, `part_of_figure`, `uses_figure`, `uses_table`, `continues_on_next_page`, `refers_to`. `continues_on_next_page` targets an element of another page, and `uses_figure` sometimes does.

Never returned to the student: anchor lists, text-layer strings, source line numbers, how a position was found, the reader's name and notes. A new field in the page record stays unsent until `ElementRead` names it.

Hints are not on the page. They come one at a time, when the student asks: `docs/api-practice.md`, section 5.

Since D253, each `question` element also carries `solution` (null where none is loaded). Its shape and rules are in `docs/api-practice.md`, section 4.

## `GET /library/books/{book_id}/pages/{page}/image`

The page as the book prints it, for reading. The original PNG is kept untouched (D45); what is sent is a lighter version made from it, or the original itself where the browser cannot show the version or it is not made yet.

- `?width=N` in pixels: one of the page's `image_widths` (the last is the page's own width). The answer is the smallest version at least that wide. Left out, it is the full width. 422 outside 1 to 10000. Ask for the same width for every piece of a page, or it is downloaded twice.
- The format follows the `Accept` header, and only a type the browser names counts (`image/webp`, not `image/*`). Look at `Content-Type`, not at the address.
- What is served is the setting `LIBRARY_PAGE_IMAGES`: `webp-exact` (the default: at full width every pixel is the original's, and the smaller width is WebP at quality 92), `webp-q92`, `avif-q80` (with `webp-exact` for a browser without AVIF) or `original`. After changing it, make the versions (`backend/README.md`).
- `Cache-Control: private, no-cache`, `Vary: Accept`, and an `ETag` for each version: the browser may keep the image but asks again before each use, and gets 304 without a body when it is the same. After signing out it gets 401.
- The guards are the page's own: plan, consent, and the study device (409 `study_on_another_device`).
- 404 `page_not_prepared` when there is no record for that page.

## Watermark code

`GET /students/me` gains `watermark_code`: a short code tied to the account that is not the name, phone, email or username (D123), for example `ط-4821375`: `ط-` and seven digits, random, unique, and the same for as long as the account exists. Registration returns it too. The web draws it faintly over the page.

## Errors

Same shape as `docs/api-auth.md`. Codes used here: `book_not_found` (404), `page_not_prepared` (404), `student_not_found` (404, a staff account). Not signed in is `401` without a `code`, like every other route: use the status. `422` for a page number that is not valid, `429` with `Retry-After` for too many requests in a minute: each route has a budget of its own for each student, 240 for a page and 240 for its image (`READING_RATE_LIMIT_LIMIT`), and 100 for the others.
