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
POSTGRES_DB=platform_night uv run python -m src.modules.s05_library.load --records $B/records --pages $B/pages --book-meta $B/book-meta.json --scripture-digests $D
```

`$D` is the folder of digests in `docs/scripture-digests.md`: Islamic education, Arabic and the history of Jordan are refused without it.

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
  "trial_lesson": {"first_page": 103, "last_page": 120},
  "cover_url": "/api/v1/library/books/MT12_SE1/cover"
}]}
```

- `kind`: `student_book` or `workbook`.
- `pages_available`: first and last page that has a record. Pages outside it answer 404 `page_not_prepared`, and so do pages inside it that have no record: the four sample books have gaps.
- `pages_prepared`: how many pages have a record, to say plainly how much of the book is there.
- Only books with at least one prepared page are listed, whatever the student's own grade.
- `review_status`: `unreviewed` (read by one reader, no teacher yet), `reviewed` (every prepared page of the book is reviewed). Everything is `unreviewed` today. The web shows a visible note on unreviewed content.
- `trial_lesson`: the lesson of the subject that opens without a plan or consent (D238, D246), or null when it is in another book or not chosen yet.

- `cover_url`: where the book's cover is, or null when there is none. See «Covers» below.

## `GET /library/subjects`

«موادي»: the subjects of the signed-in student, each with its books.

```json
{"complete": true, "subjects": [
  {"title": "الكيمياء", "exam": "required", "books": []},
  {"title": "الرياضيات", "exam": "choice", "books": [{"id": "MT12_SE1", "...": "as in /library/books"}]}
]}
```

- `complete: true`: these are all the subjects of the student's field (`docs/api-auth.md`, the fields), in the order to show them. One with empty `books` is «غير جاهزة بعد».
- `complete: false`: in grade 11, without a field, and while the field's list is not confirmed from an official source. Then only the subjects of the grade that have a book are here, and `exam` is null. **Every field answers this today.**
- `exam`: `required`, `choice` or `none`, as in the fields.
- A book whose title no field names is listed at the end with `exam: null`. A book finds its subject by its `title`, which has to be the same words as the subject's name in `study_plan.toml`.

It decides what the shelf shows and locks nothing: `GET /library/books` and the pages answer for every subject as before.

### Choosing the trial lesson

In the loader's book list, `"trial_lesson": 103` on a book names the sheet the lesson starts on. The loader works out where it ends. Left out, the book keeps the one it has; `null` takes the mark away. A page no loaded lesson starts on is refused, and so is a second one in the same subject (same title and grade).

**The plan names no lesson: the owners must choose one for each subject.** In the local database only, the chain rule lesson is marked as a stand-in. Its list is `/home/claude/work/run/trial/book-meta-trial.json`.

## Covers

`GET /library/covers` lists every cover there is, also of books whose pages are not loaded: `{"covers": [{"book_id": "MT12_SE1", "cover_url": "/api/v1/library/books/MT12_SE1/cover"}]}`. An empty list when there are none.

`GET /library/books/{book_id}/cover` is the picture, `image/webp`, as it was given: one size, about 20 to 35 kB for the official ones. 404 `no_cover` for a book without one, whether the book is loaded or not. It is cached like a page's image: `Cache-Control: private, no-cache` with an `ETag`, so a changed cover shows at once.

Both are open to every signed-in student, without consent or a plan. Store or change covers (from `backend/`) from a folder of `BOOK_ID.webp` files, which stays outside the repository:

```
uv run python -m src.modules.s05_library.covers /home/claude/work/books/covers
```

They go to `LIBRARY_STORAGE_DIR/covers`. One file that is not a whole WebP picture, is over 2 MB, or is not named by a book id, and nothing is stored. A cover the folder does not name stays; to take one away, delete its file. No table knows of them.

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

## `GET /library/books/{book_id}/lessons/{first_page}`

What the page at a lesson's end is made of (D120, D255): the lesson's pages as pictures, the rules it prints, and its boxes to check oneself. `first_page` is the sheet the lesson starts on.

```json
{
  "book_id": "MT12_SE1", "first_page": 103, "last_page": 120,
  "pages": [{"page": 103, "printed_page_number": "103", "width": 1241, "height": 1654, "image_url": "…", "image_widths": [240, 828, 1241]}],
  "laws": [{
    "id": "MT12_SE1/p104/law1", "page": 104, "label": "نظرية", "name": "قاعدة السلسلة", "box": [0.09441, 0.11958, 0.73228, 0.32624],
    "example": {"activity_id": "MT12_SE1/p104/ex1", "page": 104, "label": "مثال 1"}
  }],
  "checks": [{
    "id": "MT12_SE1/p105/pr1", "page": 105, "label": "أتحقَّق من فهمي", "box": [0.07145, 0.43789, 0.69052, 0.5328],
    "questions": ["MT12_SE1/p105/pr1.a", "MT12_SE1/p105/pr1.b", "MT12_SE1/p105/pr1.c"]
  }]
}
```

- Nothing in it is written by us or by a model: every name is the book's, and a box is a place on its page. It is no summary: the words of one are not made yet (D127).
- `laws` are the `definition_law` elements, in reading order. `name` can be null, and can have formulas between dollar signs. `example` is the first labelled example that begins after it in the lesson, or null.
- `checks` are «اختبر نفسك» (D255): the boxes printed «أتحقَّق من فهمي», and «أتحقّق من تعلّمي» in the history book, whatever vowel signs they are written with. `questions` are the ids of `lesson-work` (`docs/api-practice.md`, section 7), so the words over branches are not one. A box with no question is left out.
- The guard is that of `lesson-work`: `book.lesson_end`, open in the trial lesson, and still open after a plan ends. The pictures keep the guards of a page.
- 404 `book_not_found`, or `lesson_not_found` when no lesson known here starts on that page.

## `GET /library/books/{book_id}/contents`

The book's own contents pages, line by line, so that each printed line can be pressed on the picture.

```json
{"pages": [{
  "page": 5, "printed_page_number": "5",
  "width": 1241, "height": 1654,
  "image_url": "/api/v1/library/books/MT12_SE1/pages/5/image", "image_widths": [240, 828, 1241],
  "lines": [{
    "kind": "lesson", "label": "الدرس 3", "title": "قاعدة السلسلة",
    "printed_page_number": "103", "page": 103, "first_page": 103, "unit": 0,
    "words": [0.557, 0.3643, 0.8643, 0.3827], "number": [0.18333, 0.218]
  }]
}]}
```

- Open to every student, like the lists. The pictures keep the guards of a page: plan, consent and the study device.
- The first page is the one with the heading «قائمة المحتويات», and the ones right after it follow while every line of their tables ends in a page number. `pages` is empty when the book has none that is loaded and reads so: the web then lists the lessons.
- `kind`: `unit`, `lesson`, or `part` for anything else (a unit's test, an appendix).
- `printed_page_number` is null for a unit's name that prints none; `page` is then where its first line opens. `page` is the sheet, null while it is not prepared. `first_page` is set where the library knows the lesson, for its end page.
- `unit` counts the units of that page from 0.
- `words` is the box of the words, and `number` the left and right edge of the page number where dots lead to it, else null. Fractions of the page.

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
  "image_widths": [240, 828, 1241],
  "previous_page": 103, "next_page": 105,
  "lesson": {"lesson_number": "3", "lesson_name": "قاعدة السلسلة", "first_page": 103, "last_page": 120},
  "review_status": "unreviewed",
  "layout": { ... },
  "elements": [ ... ],
  "relations": [ ... ]
}
```

While the student has an exam under way the page, its picture, a lesson's parts and the contents pages are 409 `exam_in_progress` (D278; `docs/api-exams.md`, section 13).

`layout` says where the page may open; it has a section of its own below.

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
| `line_boxes` | only on an element shown from the page's picture over several lines, such as a verse: one box for each printed line, from the top. `bbox` is the one around them. Absent on every other element |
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

### `layout`: where the page opens

The web cuts the picture at blank rows and puts the buttons of D253 and D257 in the openings, so that nothing of ours lies on print. Which rows are blank is in the pixels, so the server works it out (`s06_content_prep/page_layout.py`), once for a picture and its record. Every number is a fraction of the page.

```json
"layout": {
  "rows": [
    {"above": [0.2025, 0.217], "below": [0.23, 0.256], "frame": null, "stacked": false,
     "units": ["MT12_SE1/p117/pr1.g1.q1", "MT12_SE1/p117/pr1.g1.q2", "MT12_SE1/p117/pr1.g1.q3"]},
    {"top": 0.41, "bottom": 0.8, "columns": [{"left": 0.62, "right": 1.0, "rows": []}, {"left": 0.0, "right": 0.62, "rows": [ ... ]}]}
  ],
  "parts": [{"box": [0.1, 0.05, 0.9, 0.2], "side": "right", "unit": null}],
  "figures": [{"id": "MT12_SE1/p119/f1", "cut": 0.52}]
}
```

- `rows`, from the top. A row holds the things to work on that share an opening: every question, every example, and an example with numbered parts by its parts. The words over branches are not one, and neither is a rule worked out in the lesson.
  - `above` and `below`: the blank rows over and under them, first and last. The page is cut at the last row of `above` and at the first of `below`. When `below` of one row is `above` of the next, they share that paper.
  - `frame`: where the side of a frame crosses the opening at their right; null when none does.
  - `stacked`: they stand one under the other with no blank row between, so their place does not say which is which. `units` is then from the top, else from the left.
- A row can be a split instead: a part of the page with no blank row all across, `top` to `bottom`, whose `columns` (from the right) each open on their own. A column can hold a split.
- `parts`: the pieces the page is read in larger on a phone, in reading order, each cut to its print. `side` is where it stands: `right` for Arabic, `left` for maths, `middle` for a figure.
- `figures`: those whose parts have names, with a blank row under each for the list of them.
- `layout` is null only when the picture cannot be read.

A run of blank rows has no ink, or only the side of a frame. Where the nearest one is more than 8% of the page away, or more than two questions would share it, the page opens through a coloured box, or in columns. Measured on the 597 loaded pages (1,925 rows): 24 rows are still further than that, or share an opening between three and five questions, 17 of them in the history book, where the letters of neighbouring lines overlap.

## `GET /library/books/{book_id}/pages/{page}/image`

The page as the book prints it, for reading. The original PNG is kept untouched (D45); what is sent is drawn from a lighter version of it, with the student's code at the edges (D282): once at the foot and once at each side, in another place on every page. Cutting the edges takes it off.

- `?width=N` in pixels: one of the page's `image_widths` (240 is for the small pages of the lesson's strip, and the last is the page's own width). The answer is the smallest version at least that wide. Left out, it is the full width. 422 outside 1 to 10000. Ask for the same width for every piece of a page, or it is downloaded twice.
- It is WebP when the browser names it in `Accept` (`image/webp`, not `image/*`), and JPEG when it does not. Every width carries the code and counts as the page: one of 240 pixels can be read when it is enlarged. Look at `Content-Type`, not at the address.
- What it is drawn from is the setting `LIBRARY_PAGE_IMAGES`: `webp-exact` (the default: at full width every pixel is the original's, until the code is drawn and the picture written at quality 92), `webp-q92`, `avif-q80` (with `webp-exact` for a browser without AVIF) or `original`. After changing it, make the versions (`backend/README.md`).
- `Cache-Control: private, no-cache`, `Vary: Accept`, and an `ETag` for each version and student: the browser may keep the image but asks again before each use, and gets 304 without a body when it is the same. After signing out it gets 401.
- The guards are the page's own: plan, consent, no exam under way (409 `exam_in_progress`), and the study device (409 `study_on_another_device`).
- 429 `pages_of_the_day_reached`, with `Retry-After` until midnight in Jordan, after 600 different pages in a day (`LIBRARY_PAGES_A_DAY`). The page's JSON and its picture count as one, and the same page again is free. An activity's explanation prints the words of its pages, so it counts them too and answers the same 429 and 503.
- 503 `page_not_counted`, with `Retry-After: 5`, when the limiter does not answer: nobody knows how many pages the student opened, so the page stays closed. It is not the day's limit: say «try again in a moment», and keep what is already on the screen.
- 404 `page_not_prepared` when there is no record for that page.

## Watermark code

`GET /students/me` gains `watermark_code`: a short code tied to the account that is not the name, phone, email or username (D123), for example `ط-4821375`: `ط-` and seven digits, random, unique, and the same for as long as the account exists. Registration returns it too. The web draws it faintly over the page, and the server draws its digits inside the picture.

## Errors

Same shape as `docs/api-auth.md`. Codes used here: `book_not_found` (404), `page_not_prepared` (404), `student_not_found` (404, a staff account). Not signed in is `401` without a `code`, like every other route: use the status. `422` for a page number that is not valid, `429` with `Retry-After` for too many requests in a minute: each route has a budget of its own for each student, 240 for a page and 240 for its image (`READING_RATE_LIMIT_LIMIT`), and 100 for the others.
