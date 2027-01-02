# Register of data ownership

Written by `backend/scripts/data_register.py` from `backend/data_register.toml`. Do not edit this page: change the
register and run the script.

Every table, and every store outside the database, has a card. A card says what the information is for, who owns the
approved copy, who reads and changes it, where it comes from, and what happens when it is corrected, lost, deleted or
withdrawn. The questions are those of [28-Data](plan/28-Data.md), sections 28.1 (D208) and 28.2 (D209).

- **Open** means that the documents do not decide it yet. The number is the decision that has to settle it.
- The documents approve the scale: seven purposes, four levels of sensitivity, and the effect of loss and of an outage.
  They place five examples on it. **Every other placing on this page is a proposal for the owners to review.**
- "Readers" and "Writers" say what the program allows today. Whoever holds the database password can read and change
  everything: all modules use one database account.

## In short

| | Tables | Stores outside the module tables |
|---|---|---|
| With a card | 103 | 15 |
| How long to keep it is open | 93 | 10 |
| How to delete it is open | 92 | 6 |
| The effect of losing it is open | 2 | 2 |
| No module is named as its owner | 0 | 5 |

29 kinds of information that the documents name have no table yet. They are listed at the end.

## Production of content (إنتاج المحتوى)

### Production of content: tables

#### `s05_library.book_edition`

| | |
|---|---|
| Purpose | One edition of a student book or a workbook: title, grade, semester, number of pages, and the hash of the file it came from (D03, D45). |
| Kind of purpose | published content (محتوى منشور) |
| Owner | s05_library |
| Readers | Every signed-in student. |
| Writers | Only the loader, run by hand. It stands in for the release S07 will send. |
| Source | books.json, given to the loader. The hash ties it to the ministry's PDF. |
| Relations | `library.books` |
| Original or copy | original (أصلية) |
| Version | `version`. `curriculum_version` is the study plan's, empty until the ministry confirms it (D248) |
| When corrected | Overwritten in place under the next version. Another source file is another edition (D45). |
| Sensitivity | restricted by a right of access (مقيّد بحق وصول) |
| If lost | can be rebuilt (يمكن إعادة بنائه). From: The books.json given to the loader, which the platform does not keep |
| If it is down | blocks the task (يمنع المهمة) |
| Kept | For as long as the edition is offered: a full original of every edition is kept (D45). No end is named. |
| Deleted | **Open** (D210, D243): what to delete when a licence ends is not decided |
| Withdrawn | **Open** (D210): taking content back from students is S07's decision, and no step is designed or built |

#### `s05_library.book_page`

| | |
|---|---|
| Purpose | One prepared page: which picture is its original, and beside it the text, questions, figures and places read from it (D45). |
| Kind of purpose | published content (محتوى منشور) |
| Owner | s05_library |
| Readers | A student whose plan opens the full page, or anyone signed in for the trial lesson, on the device they study on. |
| Writers | Only the loader, run by hand. No teacher's review is recorded by any route yet. |
| Source | Page records read from the book by the tools of S06, and the page's picture. |
| Relations | `s05_library.book_edition`, `library.originals`, `library.books` |
| Original or copy | original (أصلية) |
| Version | `version`, with `record_hash` and `image_hash` for the exact content |
| When corrected | Overwritten in place under the next version, and marked unreviewed again (D244). The record before is not kept. |
| Sensitivity | restricted by a right of access (مقيّد بحق وصول) |
| If lost | can be rebuilt (يمكن إعادة بنائه). From: The page records and pictures given to the loader. The platform does not keep the records |
| If it is down | allows a substitute (يسمح ببديل) |
| Kept | For as long as the edition is offered (D45). No end is named. |
| Deleted | **Open** (D210, D243): what to delete when a licence ends is not decided |
| Withdrawn | **Open** (D210): taking content back from students is S07's decision, and no step is designed or built |

#### `s05_library.question_solution`

| | |
|---|---|
| Purpose | The solution of a question the book leaves unsolved, from the teacher's book or the platform (D97, D98). |
| Kind of purpose | published content (محتوى منشور) |
| Owner | s05_library |
| Readers | A student whose plan opens it, and never while an exam runs. |
| Writers | Only the loader, run by hand. |
| Source | The solutions file given to the loader. |
| Relations | `s05_library.book_page` |
| Original or copy | original (أصلية) |
| Version | `version`, with `content_hash` |
| When corrected | Overwritten in place under the next version. The solution before is not kept. |
| Sensitivity | restricted by a right of access (مقيّد بحق وصول) |
| If lost | can be rebuilt (يمكن إعادة بنائه). From: The solutions file given to the loader, which the platform does not keep |
| If it is down | blocks the task (يمنع المهمة) |
| Kept | **Open** (D210): no period is decided |
| Deleted | **Open** (D210): a solution left out of the next load stays |
| Withdrawn | **Open** (D210): taking content back from students is S07's decision, and no step is designed or built |

#### `s05_library.teacher_guide`

| | |
|---|---|
| Purpose | An edition of a teacher's guide, tied to the student's books by subject and grade (D97, D137). |
| Kind of purpose | source and production (مصدر وإنتاج) |
| Owner | s05_library |
| Readers | Only the student's assistant, as what an answer rests on. No route lists it or shows it. |
| Writers | None yet: no guide is loaded and there is no loader. |
| Source | An official teacher's guide the owner brings. |
| Relations | `s05_library.book_edition` |
| Original or copy | original (أصلية) |
| Version | none: another file is another edition |
| When corrected | Overwritten in place under the next version. |
| Sensitivity | restricted by a right of access (مقيّد بحق وصول) |
| If lost | can be rebuilt (يمكن إعادة بنائه). From: The guide and its page records, which the platform does not keep |
| If it is down | allows a substitute (يسمح ببديل) |
| Kept | **Open** (D210): no period is decided |
| Deleted | **Open** (D210, D243): what to delete when a licence ends is not decided |
| Withdrawn | **Open** (D210): taking content back is S07's decision, and no step is designed or built |

#### `s05_library.teacher_guide_page`

| | |
|---|---|
| Purpose | What a page of a teacher's guide says, in the form of a book's page record. No picture of it is kept. |
| Kind of purpose | source and production (مصدر وإنتاج) |
| Owner | s05_library |
| Readers | Only the student's assistant, as what an answer rests on. No route lists it or shows it. |
| Writers | None yet: no guide is loaded and there is no loader. |
| Source | An official teacher's guide the owner brings. |
| Relations | `s05_library.teacher_guide` |
| Original or copy | original (أصلية) |
| Version | `version` |
| When corrected | Overwritten in place under the next version. |
| Sensitivity | restricted by a right of access (مقيّد بحق وصول) |
| If lost | can be rebuilt (يمكن إعادة بنائه). From: The guide and its page records, which the platform does not keep |
| If it is down | allows a substitute (يسمح ببديل) |
| Kept | **Open** (D210): no period is decided |
| Deleted | **Open** (D210, D243): what to delete when a licence ends is not decided |
| Withdrawn | **Open** (D210): taking content back is S07's decision, and no step is designed or built |

#### `s06_content_prep.generated_question`

| | |
|---|---|
| Purpose | A question of the platform's own bank by its id, and which version of it is the newest (D72, D172). |
| Kind of purpose | published content (محتوى منشور) |
| Owner | s06_content_prep |
| Readers | S07, which decides who may see a question. |
| Writers | S07's loader, through S06's own code. Run by hand. |
| Source | The generator's file given to the loader. |
| Relations | `s06_content_prep.generated_question_version` |
| Original or copy | original (أصلية) |
| Version | `latest_version` counts what is in the versions table |
| When corrected | A changed question is another version. |
| Sensitivity | restricted by a right of access (مقيّد بحق وصول) |
| If lost | may not be lost once confirmed (لا يجوز فقده بعد التأكيد) |
| If it is down | blocks the task (يمنع المهمة) |
| Kept | **Open** (D210): no period is decided |
| Deleted | **Open** (D210): no erasure step is designed, and nothing deletes a row today |
| Withdrawn | S07 takes a question back at once for every student. What it said stays here. |

#### `s06_content_prep.generated_question_version`

| | |
|---|---|
| Purpose | What a generated question said in one version: the question, its options with why each wrong one is wrong, the solution and two hints, and where it stands in its lesson. Its place in the reference bank is a pointer, with no word of the bank (D06). Words of a verse or a hadith are not kept: the page that shows them is named instead (D258). |
| Kind of purpose | published content (محتوى منشور) |
| Owner | s06_content_prep |
| Readers | S07 alone. It gives a student a confirmed version, and staff with question_bank.read any. |
| Writers | S07's loader, through S06's own code. A row is never changed, but for words of a verse or a hadith found later, which are taken out. |
| Source | The generator's file given to the loader. The questions follow the depth of a teacher's bank and rest on pages of a book, so they fall under the rules for both (D243). |
| Relations | `s06_content_prep.generated_question`, `s06_content_prep.generation_run`, `s05_library.book_page` |
| Original or copy | original (أصلية) |
| Version | `version`, with `content_hash` |
| When corrected | A repair is the next version, and the versions before stay, without their words when a verse or a hadith is found in the question. |
| Sensitivity | restricted by a right of access (مقيّد بحق وصول) |
| If lost | may not be lost once confirmed (لا يجوز فقده بعد التأكيد) |
| If it is down | blocks the task (يمنع المهمة) |
| Kept | **Open** (D210): no period is decided |
| Deleted | **Open** (D210): no erasure step is designed, and nothing deletes a row today |
| Withdrawn | S07 takes a question back at once for every student. What it said stays here. |

#### `s06_content_prep.generation_run`

| | |
|---|---|
| Purpose | Which file of generated questions each version came in with. |
| Kind of purpose | source and production (مصدر وإنتاج) |
| Owner | s06_content_prep |
| Readers | Staff with question_bank.read see its name beside a version. |
| Writers | S07's loader, through S06's own code. |
| Source | The file given to the loader: its digest, and the name the operator gave it. |
| Relations | `s06_content_prep.generated_question_version` |
| Original or copy | original (أصلية) |
| Version | none: one row for one run, written once |
| When corrected | Nothing to correct. |
| Sensitivity | restricted by a right of access (مقيّد بحق وصول) |
| If lost | may not be lost once confirmed (لا يجوز فقده بعد التأكيد) |
| If it is down | can wait (يقبل الانتظار) |
| Kept | **Open** (D210): no period is decided |
| Deleted | **Open** (D210): no erasure step is designed, and nothing deletes a row today |
| Withdrawn | Nothing to withdraw: it names a file. |

#### `s06_content_prep.idea`

| | |
|---|---|
| Purpose | The ideas of a lesson, each with what belongs to it and the sheets that explain it. Mastery is of an idea and not of a question (D86, D140). |
| Kind of purpose | published content (محتوى منشور) |
| Owner | s06_content_prep |
| Readers | Nobody yet: no route and no other module reads it. |
| Writers | The loader of ideas, run by hand, and the one command that confirms a lesson's list. |
| Source | An agent's file, inside the frame of the book's headings. The names are the platform's own words. |
| Relations | `s06_content_prep.question_idea`, `s05_library.book_page` |
| Original or copy | original (أصلية) |
| Version | none: the id never changes, and a changed idea waits to be confirmed again |
| When corrected | The lesson is loaded again. An idea is not taken away: it is joined to another with `merged_into`. |
| Sensitivity | restricted by a right of access (مقيّد بحق وصول) |
| If lost | may not be lost once confirmed (لا يجوز فقده بعد التأكيد) |
| If it is down | can wait (يقبل الانتظار) |
| Kept | **Open** (D210): no period is decided |
| Deleted | **Open** (D210): no erasure step is designed, and nothing deletes a row today |
| Withdrawn | Join it to another idea. What was kept by its id still counts. |

#### `s06_content_prep.question_idea`

| | |
|---|---|
| Purpose | Which idea a question is about, where two agents said the same without seeing each other's answer, and what other ideas it needs. |
| Kind of purpose | published content (محتوى منشور) |
| Owner | s06_content_prep |
| Readers | Nobody yet: no route and no other module reads it. |
| Writers | The loader of ideas, run by hand. |
| Source | The two agents' files, named by their digest. |
| Relations | `s06_content_prep.idea`, `s06_content_prep.generated_question` |
| Original or copy | original (أصلية) |
| Version | none: of the question, whatever its version |
| When corrected | Loading the lesson again replaces the rows of its questions. |
| Sensitivity | restricted by a right of access (مقيّد بحق وصول) |
| If lost | may not be lost once confirmed (لا يجوز فقده بعد التأكيد) |
| If it is down | can wait (يقبل الانتظار) |
| Kept | **Open** (D210): no period is decided |
| Deleted | **Open** (D210): no erasure step is designed, and only loading the lesson again replaces rows |
| Withdrawn | Load the lesson again without an idea for the question. |

#### `s07_quality.question_release`

| | |
|---|---|
| Purpose | The present decision about each version of a question, and what it may be used for: practice, a similar question, an exam, mastery, opening a lesson. The table refuses a row that breaks the gate. |
| Kind of purpose | published content (محتوى منشور) |
| Owner | s07_quality |
| Readers | Every module that serves a question asks S07. Staff with question_bank.read. |
| Writers | The loader, and staff with question_bank.withdraw. |
| Source | The checker's verdict, the rules of the loader, and a person's decision to withdraw. |
| Relations | `s07_quality.question_check`, `s06_content_prep.generated_question_version` |
| Original or copy | original (أصلية) |
| Version | `version` is the question's, `revision` goes up with every decision about it |
| When corrected | Overwritten by the next decision. What each run found stays in s07_quality.question_check, and a withdrawal keeps its reason and time but not who made it: that is in s07_quality.operation. |
| Sensitivity | restricted by a right of access (مقيّد بحق وصول) |
| If lost | may not be lost once confirmed (لا يجوز فقده بعد التأكيد) |
| If it is down | blocks the task (يمنع المهمة) |
| Kept | **Open** (D210): no period is decided |
| Deleted | **Open** (D210): no erasure step is designed, and nothing deletes a row today |
| Withdrawn | This is where a question is withdrawn. It stops at once, for those who have it open too. |

#### `s07_quality.question_reveal`

| | |
|---|---|
| Purpose | Pairs of questions of which the first gives the second one's answer away, so that no student is given the second after it (D66). |
| Kind of purpose | operation, quality and audit (تشغيل وجودة وتدقيق) |
| Owner | s07_quality |
| Readers | S08, through S07, when it chooses a question. |
| Writers | The loader. |
| Source | The independent checker's summary. |
| Relations | `s07_quality.question_load`, `s06_content_prep.generated_question` |
| Original or copy | original (أصلية) |
| Version | none |
| When corrected | A checker's next reading of the same questions replaces the pairs among them. |
| Sensitivity | restricted by a right of access (مقيّد بحق وصول) |
| If lost | can be rebuilt (يمكن إعادة بنائه). From: The checker's summary given to the loader, which the platform does not keep |
| If it is down | can wait (يقبل الانتظار) |
| Kept | **Open** (D210): no period is decided |
| Deleted | **Open** (D210): no erasure step is designed, and nothing deletes a row today |
| Withdrawn | Nothing to withdraw. |

#### `s08_practice.question_hints`

| | |
|---|---|
| Purpose | The two prepared hints of a question the book leaves unsolved (D96). |
| Kind of purpose | published content (محتوى منشور) |
| Owner | s08_practice |
| Readers | A student who opens a hint, the first before the second, and never while an exam runs. |
| Writers | S08's own code, called by S05's loader. |
| Source | The hints file given to the loader. |
| Relations | `s05_library.book_page` |
| Original or copy | original (أصلية) |
| Version | `version`, with `content_hash` |
| When corrected | Overwritten in place under the next version. The hints before are not kept. |
| Sensitivity | restricted by a right of access (مقيّد بحق وصول) |
| If lost | can be rebuilt (يمكن إعادة بنائه). From: The hints file given to the loader, which the platform does not keep |
| If it is down | allows a substitute (يسمح ببديل) |
| Kept | **Open** (D210): no period is decided |
| Deleted | **Open** (D210): no erasure step is designed, and nothing deletes a row today |
| Withdrawn | **Open** (D210): taking content back from students is S07's decision, and no step is designed or built |

### Production of content: stores outside the module tables

#### `library.originals`

| | |
|---|---|
| Purpose | The untouched picture of every page of every edition (D45). |
| Kind of purpose | published content (محتوى منشور) |
| Where | LIBRARY_STORAGE_DIR/pages, one PNG named by the hash of its bytes |
| Owner | s05_library |
| Readers | A student whose plan opens the full page, or anyone signed in for the trial lesson, through S05's route. No other address serves the folder. |
| Writers | Only S05's loader, run by hand. A file is never changed. |
| Source | Pictures drawn from the book's PDF by tools/extract_pages.py. |
| Relations | `library.books`, `s05_library.book_page` |
| Original or copy | original (أصلية) |
| Version | none: the file's name is the hash of its content |
| When corrected | Another file with another name, and the page points at it. The file before stays. |
| Sensitivity | restricted by a right of access (مقيّد بحق وصول) |
| If lost | can be rebuilt (يمكن إعادة بنائه). From: The book's PDF, which the platform does not keep, drawn again with the same tool and settings |
| If it is down | blocks the task (يمنع المهمة) |
| Kept | For as long as the edition is offered (D45). No end is named, and a picture no page points at any more stays too. |
| Deleted | **Open** (D210, D243): what to delete when a licence ends is not decided |
| Withdrawn | **Open** (D210): taking content back from students is S07's decision, and no step is designed or built |

#### `library.versions`

| | |
|---|---|
| Purpose | Lighter copies of the page pictures, sent to students in place of the originals. |
| Kind of purpose | published content (محتوى منشور) |
| Where | LIBRARY_STORAGE_DIR/versions, WebP or AVIF named by the original's hash, the recipe and the width |
| Owner | s05_library |
| Readers | The same as library.originals. |
| Writers | Only the command src.modules.s05_library.versions, run by hand. |
| Source | library.originals |
| Relations | `library.originals` |
| Original or copy | a copy that can be rebuilt (قابلة لإعادة البناء) |
| Version | none: the name holds the original's hash and the recipe |
| When corrected | Made again from the new original. |
| Sensitivity | restricted by a right of access (مقيّد بحق وصول) |
| If lost | can be rebuilt (يمكن إعادة بنائه). From: library.originals |
| If it is down | allows a substitute (يسمح ببديل) |
| Kept | **Open** (D210): copies whose original is no longer used stay |
| Deleted | May be deleted at any time and made again. |
| Withdrawn | **Open** (D210): taking content back from students is S07's decision, and no step is designed or built |

#### `library.layouts`

| | |
|---|---|
| Purpose | Where each page may be opened for its buttons without covering its print, and the pieces it is read in on a phone (D257). |
| Kind of purpose | published content (محتوى منشور) |
| Where | LIBRARY_STORAGE_DIR/layouts, JSON named by the hashes of the picture and of the record, and the version of the rules |
| Owner | s05_library |
| Readers | The same as library.originals, as part of the page. The lines of a book's contents pages: every signed-in student. |
| Writers | The command src.modules.s05_library.layouts, run by hand, and the API for a page that has none yet. |
| Source | library.originals, and the page's record in s05_library.book_page |
| Relations | `library.originals`, `s05_library.book_page` |
| Original or copy | a copy that can be rebuilt (قابلة لإعادة البناء) |
| Version | none: the name holds both hashes and the version of the rules |
| When corrected | Made again from the new picture or record. |
| Sensitivity | restricted by a right of access (مقيّد بحق وصول) |
| If lost | can be rebuilt (يمكن إعادة بنائه). From: library.originals and s05_library.book_page |
| If it is down | allows a substitute (يسمح ببديل) |
| Kept | **Open** (D210): layouts whose page is no longer used stay |
| Deleted | May be deleted at any time and made again. |
| Withdrawn | **Open** (D210): taking content back from students is S07's decision, and no step is designed or built |

#### `library.covers`

| | |
|---|---|
| Purpose | The official cover of each book, for «موادي» and the home. A book whose pages are not loaded may have one. |
| Kind of purpose | published content (محتوى منشور) |
| Where | LIBRARY_STORAGE_DIR/covers, one WebP named by the id of the book |
| Owner | s05_library |
| Readers | Every signed-in student, through S05's route. No other address serves the folder. |
| Writers | Only the command src.modules.s05_library.covers, run by hand. |
| Source | The folder of covers the owner gives. |
| Relations | `s05_library.book_edition` |
| Original or copy | original (أصلية) |
| Version | none: the last one stored takes the place of the one before, and its ETag is the hash of its bytes |
| When corrected | The command, with another file for the same book. |
| Sensitivity | restricted by a right of access (مقيّد بحق وصول) |
| If lost | can be rebuilt (يمكن إعادة بنائه). From: The owner's folder of covers, stored again with the same command |
| If it is down | allows a substitute (يسمح ببديل) |
| Kept | **Open** (D210): no end is named |
| Deleted | **Open** (D210, D243): what to delete when a licence ends is not decided |
| Withdrawn | **Open** (D210): taking content back from students is S07's decision, and no step is designed or built. Removing the file takes the cover away at once |

#### `library.books`

| | |
|---|---|
| Purpose | The ministry's PDF of each book, the page records read from it, and the files of solutions, hints and exams given to the loaders (D45, D243). |
| Kind of purpose | source and production (مصدر وإنتاج) |
| Where | Outside the platform: the folder of books and the loader's input files on the computer that runs the loader |
| Owner | s06_content_prep |
| Readers | Whoever runs the tools on that computer. |
| Writers | Whoever runs the tools on that computer. |
| Source | The ministry's books, and the reading, solving and writing done on them. |
| Relations | none |
| Original or copy | original (أصلية) |
| Version | none in the platform: book_edition holds the hash of the PDF, and nothing holds a hash of the input files as a whole |
| When corrected | A new file, loaded again. |
| Sensitivity | restricted by a right of access (مقيّد بحق وصول) |
| If lost | may not be lost once confirmed (لا يجوز فقده بعد التأكيد) |
| If it is down | can wait (يقبل الانتظار) |
| Kept | A full independent original of every edition is kept (D45). No end is named. |
| Deleted | **Open** (D210, D243): what to delete when a licence ends is not decided |
| Withdrawn | **Open** (D243): it depends on the owner of the books' agreement |

#### `assistant.book_index`

| | |
|---|---|
| Purpose | The words of a book's pages made ready for searching, so a question finds its page (D47, D48). |
| Kind of purpose | published content (محتوى منشور) |
| Where | the memory of each API process |
| Owner | s10_assistant |
| Readers | S10. Parts of it go to the model with a question. |
| Writers | S10, when a book is first searched and again when a page of it changes. |
| Source | `s05_library.book_page` |
| Relations | `s05_library.book_page` |
| Original or copy | a copy that can be rebuilt (قابلة لإعادة البناء) |
| Version | the count and versions of the book's pages |
| When corrected | Built again. |
| Sensitivity | restricted by a right of access (مقيّد بحق وصول) |
| If lost | can be rebuilt (يمكن إعادة بنائه). From: `s05_library.book_page` |
| If it is down | allows a substitute (يسمح ببديل) |
| Kept | Until the process ends or the book changes |
| Deleted | Goes with the process |
| Withdrawn | Built again without a page that S05 no longer has |

## Learning (التعلّم)

### Learning: tables

#### `s08_practice.sheet`

| | |
|---|---|
| Purpose | The student's own work on one question: strokes and typed lines (D104, D109). |
| Kind of purpose | learning and assessment (تعلّم وتقييم) |
| Owner | s08_practice |
| Readers | The student reads their own. No staff screen shows it. |
| Writers | The student, on the device they study on. |
| Source | The student's hand. |
| Relations | `s01_identity.student`, `s05_library.book_page` |
| Original or copy | original (أصلية) |
| Version | `revision`: work built on an older one is refused and kept as a copy |
| When corrected | The student changes it. The content before is not kept, unless it was archived. |
| Sensitivity | private to its owner and to those authorised for a named purpose (خاص بصاحبه وبالمخوّلين لغرض محدد) |
| If lost | may not be lost once confirmed (لا يجوز فقده بعد التأكيد) |
| If it is down | blocks the task (يمنع المهمة) |
| Kept | **Open** (D210): no period is decided |
| Deleted | **Open** (D210): no erasure step is designed, and nothing deletes a row today |
| Withdrawn | **Open** (D246, D210): withdrawing consent locks the student's work, and the erasure it should start is not designed |

#### `s08_practice.archived_sheet`

| | |
|---|---|
| Purpose | Work put away when another sheet took its place (D180). |
| Kind of purpose | learning and assessment (تعلّم وتقييم) |
| Owner | s08_practice |
| Readers | The student reads their own. No staff screen shows it. |
| Writers | S08, when the student starts a new sheet or takes an old one back. |
| Source | The student's sheet, as it was. |
| Relations | `s08_practice.sheet` |
| Original or copy | original (أصلية) |
| Version | none: `content_hash` names the work, and `archived_at` and `restored_at` change |
| When corrected | Nothing to correct. |
| Sensitivity | private to its owner and to those authorised for a named purpose (خاص بصاحبه وبالمخوّلين لغرض محدد) |
| If lost | may not be lost once confirmed (لا يجوز فقده بعد التأكيد) |
| If it is down | can wait (يقبل الانتظار) |
| Kept | **Open** (D210): no period is decided |
| Deleted | **Open** (D210): no erasure step is designed, and nothing deletes a row today |
| Withdrawn | **Open** (D246, D210): withdrawing consent locks the student's work, and the erasure it should start is not designed |

#### `s08_practice.rejected_sheet_copy`

| | |
|---|---|
| Purpose | Work that arrived on an old revision, kept so that a conflict loses neither copy (D109). |
| Kind of purpose | learning and assessment (تعلّم وتقييم) |
| Owner | s08_practice |
| Readers | The student reads their own. No staff screen shows it. |
| Writers | S08 adds a row when it refuses a save. None is changed. |
| Source | The save that was refused. |
| Relations | `s08_practice.sheet` |
| Original or copy | original (أصلية) |
| Version | `base_revision` is the revision the work was built on |
| When corrected | Nothing to correct. |
| Sensitivity | private to its owner and to those authorised for a named purpose (خاص بصاحبه وبالمخوّلين لغرض محدد) |
| If lost | may not be lost once confirmed (لا يجوز فقده بعد التأكيد) |
| If it is down | can wait (يقبل الانتظار) |
| Kept | **Open** (D210): no period is decided |
| Deleted | **Open** (D210): no erasure step is designed, and nothing deletes a row today |
| Withdrawn | **Open** (D246, D210): withdrawing consent locks the student's work, and the erasure it should start is not designed |

#### `s08_practice.explanation_position`

| | |
|---|---|
| Purpose | Where the student stopped in an explanation, and the furthest point reached. Neither says anything of mastery (D228). |
| Kind of purpose | learning and assessment (تعلّم وتقييم) |
| Owner | s08_practice |
| Readers | The student reads their own. No staff screen shows it. |
| Writers | The student, on the device they study on. |
| Source | The player on the student's device. |
| Relations | `s01_identity.student`, `s05_library.book_page` |
| Original or copy | original (أصلية) |
| Version | `client_sequence`: a save that is not later is refused. `explanation_version` is the explanation's |
| When corrected | The next save replaces it. |
| Sensitivity | private to its owner and to those authorised for a named purpose (خاص بصاحبه وبالمخوّلين لغرض محدد) |
| If lost | may not be lost once confirmed (لا يجوز فقده بعد التأكيد) |
| If it is down | allows a substitute (يسمح ببديل) |
| Kept | **Open** (D210): no period is decided |
| Deleted | **Open** (D210): no erasure step is designed, and nothing deletes a row today |
| Withdrawn | **Open** (D246, D210): withdrawing consent locks the student's work, and the erasure it should start is not designed |

#### `s08_practice.book_place`

| | |
|---|---|
| Purpose | Where the student stopped in each book (D54). |
| Kind of purpose | learning and assessment (تعلّم وتقييم) |
| Owner | s08_practice |
| Readers | The student reads their own. No staff screen shows it. |
| Writers | The student, on the device they study on. |
| Source | The reader on the student's device. |
| Relations | `s01_identity.student`, `s05_library.book_page` |
| Original or copy | original (أصلية) |
| Version | none: the last save to arrive replaces the one before |
| When corrected | The next save replaces it. |
| Sensitivity | private to its owner and to those authorised for a named purpose (خاص بصاحبه وبالمخوّلين لغرض محدد) |
| If lost | may not be lost once confirmed (لا يجوز فقده بعد التأكيد) |
| If it is down | allows a substitute (يسمح ببديل) |
| Kept | **Open** (D210): no period is decided |
| Deleted | **Open** (D210): no erasure step is designed, and nothing deletes a row today |
| Withdrawn | **Open** (D246, D210): withdrawing consent locks the student's work, and the erasure it should start is not designed |

#### `s08_practice.student_activity`

| | |
|---|---|
| Purpose | That a student opened a page, moved in an explanation, saved work on a sheet or answered a question, once a day for each page. The saved places keep the last one alone (D54, D178). Other uses: The daily figures count different students from it. They keep no id. |
| Kind of purpose | learning and assessment (تعلّم وتقييم) |
| Owner | s08_practice |
| Readers | Nobody reads a student's rows. S16 asks S08 who was active on a day, to count them. |
| Writers | The student's own acts, through one function, and only while a consent is in force (D246). |
| Source | The same requests that save the place, the position, the sheet or the answer. |
| Relations | `s01_identity.student`, `s05_library.book_page` |
| Original or copy | original (أصلية) |
| Version | none: a row is never changed |
| When corrected | None. A row says that something was done, and not how well. |
| Sensitivity | private to its owner and to those authorised for a named purpose (خاص بصاحبه وبالمخوّلين لغرض محدد) |
| If lost | may not be lost once confirmed (لا يجوز فقده بعد التأكيد) |
| If it is down | allows a substitute (يسمح ببديل) |
| Kept | **Open** (D210): 90 days is proposed, in ACTIVITY_RETENTION_DAYS |
| Deleted | **Open** (D210): the daily job deletes older rows only once ACTIVITY_PURGE_ENABLED is switched on, and it is off |
| Withdrawn | **Open** (D246, D210): withdrawing consent stops new rows, and the erasure it should start is not designed |

#### `s08_practice.student_lesson`

| | |
|---|---|
| Purpose | The day a student started a lesson and the day they completed it, by a rule whose version is on the row (D178). Other uses: The daily figures count lessons from it. They keep no id. |
| Kind of purpose | learning and assessment (تعلّم وتقييم) |
| Owner | s08_practice |
| Readers | S16 asks S08 for the lessons of a day, to count them. No screen shows it. |
| Writers | The daily job. |
| Source | Worked out from s08_practice.student_activity, and kept after its rows are deleted. |
| Relations | `s01_identity.student`, `s05_library.book_edition` |
| Original or copy | original (أصلية) |
| Version | `rule_version` |
| When corrected | A new version of the rule writes new rows beside the old. |
| Sensitivity | private to its owner and to those authorised for a named purpose (خاص بصاحبه وبالمخوّلين لغرض محدد) |
| If lost | may not be lost once confirmed (لا يجوز فقده بعد التأكيد) |
| If it is down | allows a substitute (يسمح ببديل) |
| Kept | **Open** (D210): no period is decided |
| Deleted | **Open** (D210): no erasure step is designed, and nothing deletes a row today |
| Withdrawn | **Open** (D246, D210): withdrawing consent stops new rows, also for the day it is withdrawn on, and the erasure it should start is not designed |

#### `s08_practice.help_opening`

| | |
|---|---|
| Purpose | The first time the student opened a hint or a solution. It proves no weakness (D100). |
| Kind of purpose | learning and assessment (تعلّم وتقييم) |
| Owner | s08_practice |
| Readers | The student sees what they opened. S11 asks for it by its id. |
| Writers | S08 adds a row. None is changed. |
| Source | The student opening it. |
| Relations | `s01_identity.student`, `s08_practice.question_hints`, `s05_library.question_solution`, `s06_content_prep.generated_question_version` |
| Original or copy | original (أصلية) |
| Version | `content_version` is that of the hints or the solution opened |
| When corrected | Nothing to correct. |
| Sensitivity | private to its owner and to those authorised for a named purpose (خاص بصاحبه وبالمخوّلين لغرض محدد) |
| If lost | may not be lost once confirmed (لا يجوز فقده بعد التأكيد) |
| If it is down | blocks the task (يمنع المهمة) |
| Kept | **Open** (D210): no period is decided |
| Deleted | **Open** (D210): no erasure step is designed, and nothing deletes a row today |
| Withdrawn | **Open** (D246, D210): withdrawing consent locks the student's work, and the erasure it should start is not designed |

#### `s08_practice.bank_attempt`

| | |
|---|---|
| Purpose | Each time a student was given a question of the platform's bank: which version, the first answer, when it was given and whether it was right, how many tries, and what help was open (D241). It decides what they are given next, and no question comes twice as new (D72). Other uses: Counted by day, subject and lesson on the student's own home and practice page. |
| Kind of purpose | learning and assessment (تعلّم وتقييم) |
| Owner | s08_practice |
| Readers | The student sees their own. S11 asks for it by its id, and for the student's counts by day and lesson. |
| Writers | The student, on the device they study on. |
| Source | What the student chose. |
| Relations | `s01_identity.student`, `s06_content_prep.generated_question_version`, `s08_practice.help_opening` |
| Original or copy | original (أصلية) |
| Version | `version` goes up with every answer. `question_version` is that of the question |
| When corrected | The first answer is never changed. The last one takes the place of the one before, and those between are not kept. |
| Sensitivity | private to its owner and to those authorised for a named purpose (خاص بصاحبه وبالمخوّلين لغرض محدد) |
| If lost | may not be lost once confirmed (لا يجوز فقده بعد التأكيد) |
| If it is down | blocks the task (يمنع المهمة) |
| Kept | **Open** (D210): no period is decided |
| Deleted | **Open** (D210): no erasure step is designed, and nothing deletes a row today |
| Withdrawn | **Open** (D246, D210): withdrawing consent locks the student's work, and the erasure it should start is not designed |

#### `s09_exams.exam`

| | |
|---|---|
| Purpose | What a student reads of an exam before starting it, with the lessons it covers (D131). |
| Kind of purpose | learning and assessment (تعلّم وتقييم) |
| Owner | s09_exams |
| Readers | Students whose plan opens exams, and anyone signed in for the trial lesson's exam. |
| Writers | Only the loader, run by hand. It stands in for the release S07 will send. |
| Source | The exam release, as S07's form describes it. |
| Relations | `s05_library.book_edition` |
| Original or copy | original (أصلية) |
| Version | `version` of the paper and its key, with `content_hash`. `curriculum_version` is the study plan's (D248) |
| When corrected | Overwritten in place under the next version. |
| Sensitivity | restricted by a right of access (مقيّد بحق وصول) |
| If lost | may not be lost once confirmed (لا يجوز فقده بعد التأكيد) |
| If it is down | blocks the task (يمنع المهمة) |
| Kept | **Open** (D210): no period is decided |
| Deleted | **Open** (D210): no erasure step is designed, and nothing deletes a row today |
| Withdrawn | **Open** (D210): taking content back from students is S07's decision, and no step is designed or built |

#### `s09_exams.exam_paper`

| | |
|---|---|
| Purpose | One version of an exam's questions, without the answers (D131). |
| Kind of purpose | learning and assessment (تعلّم وتقييم) |
| Owner | s09_exams |
| Readers | A student with a running attempt at that version. After submission the questions come with the results. |
| Writers | Only the loader adds a version. None is changed. |
| Source | The exam release. |
| Relations | `s09_exams.exam` |
| Original or copy | original (أصلية) |
| Version | `version`, part of the key |
| When corrected | A new version. An attempt keeps the one it started with (D131). |
| Sensitivity | restricted by a right of access (مقيّد بحق وصول) |
| If lost | may not be lost once confirmed (لا يجوز فقده بعد التأكيد) |
| If it is down | blocks the task (يمنع المهمة) |
| Kept | **Open** (D210): a version is needed for as long as an attempt at it is kept |
| Deleted | **Open** (D210): no erasure step is designed, and nothing deletes a row today |
| Withdrawn | **Open** (D210): taking content back from students is S07's decision, and no step is designed or built |

#### `s09_exams.exam_key`

| | |
|---|---|
| Purpose | The right answers and the solutions of that version, kept apart from the paper (D130). |
| Kind of purpose | learning and assessment (تعلّم وتقييم) |
| Owner | s09_exams |
| Readers | S09's scoring, and the student's results after submission. No route gives it before. |
| Writers | Only the loader adds a version. None is changed. |
| Source | The exam release. |
| Relations | `s09_exams.exam_paper` |
| Original or copy | original (أصلية) |
| Version | `version`, part of the key |
| When corrected | **Open** (D43): correcting a key of an exam that was taken needs S07's correction, which is not built |
| Sensitivity | highly restricted, by special authorisation (شديد التقييد بتفويض خاص) |
| If lost | may not be lost once confirmed (لا يجوز فقده بعد التأكيد) |
| If it is down | can wait (يقبل الانتظار) |
| Kept | **Open** (D210): a key is needed for as long as an attempt at it is kept |
| Deleted | **Open** (D210): no erasure step is designed, and nothing deletes a row today |
| Withdrawn | **Open** (D210): taking content back from students is S07's decision, and no step is designed or built |

#### `s09_exams.attempt`

| | |
|---|---|
| Purpose | The student's one attempt at an exam: its paper, its device and its clock (D130, D160). |
| Kind of purpose | learning and assessment (تعلّم وتقييم) |
| Owner | s09_exams |
| Readers | The student reads their own. S11 asks for it by its id once it is scored. |
| Writers | The student, on the one device that may answer. The scheduled job hands it in when the time is over. |
| Source | The student starting the exam. |
| Relations | `s01_identity.student`, `s01_identity.student_device`, `s09_exams.exam`, `s09_exams.exam_paper` |
| Original or copy | original (أصلية) |
| Version | `version`, and `paper_version` for the paper it started with. The clock's own fields change without it |
| When corrected | Never started again. A fault of the platform stops its clock (D130). |
| Sensitivity | private to its owner and to those authorised for a named purpose (خاص بصاحبه وبالمخوّلين لغرض محدد) |
| If lost | may not be lost once confirmed (لا يجوز فقده بعد التأكيد) |
| If it is down | blocks the task (يمنع المهمة) |
| Kept | **Open** (D210): no period is decided |
| Deleted | **Open** (D210): no erasure step is designed, and nothing deletes a row today |
| Withdrawn | **Open** (D246, D210): withdrawing consent locks the student's work, and the erasure it should start is not designed |

#### `s09_exams.answer`

| | |
|---|---|
| Purpose | The last confirmed choice under each question, the mark to come back to it, and the time spent (D133, D134). |
| Kind of purpose | learning and assessment (تعلّم وتقييم) |
| Owner | s09_exams |
| Readers | The student reads their own. S11 gets right, wrong or blank, and never the choice. |
| Writers | The student, while the attempt runs, on the one device that may answer. |
| Source | The student's choice. |
| Relations | `s09_exams.attempt`, `s09_exams.exam_paper` |
| Original or copy | original (أصلية) |
| Version | `sequence`: a choice that is not later is refused. `marked` has none |
| When corrected | A later choice, until the submission. |
| Sensitivity | private to its owner and to those authorised for a named purpose (خاص بصاحبه وبالمخوّلين لغرض محدد) |
| If lost | may not be lost once confirmed (لا يجوز فقده بعد التأكيد) |
| If it is down | blocks the task (يمنع المهمة) |
| Kept | **Open** (D210): no period is decided |
| Deleted | **Open** (D210): no erasure step is designed, and nothing deletes a row today |
| Withdrawn | **Open** (D246, D210): withdrawing consent locks the student's work, and the erasure it should start is not designed |

#### `s09_exams.answer_change`

| | |
|---|---|
| Purpose | Every confirmed choice in order: the proof behind the last one, and the changes the results show (D134). |
| Kind of purpose | learning and assessment (تعلّم وتقييم) |
| Owner | s09_exams |
| Readers | The student, in their results. |
| Writers | S09 adds a row with each choice. None is changed. |
| Source | The student's choices. |
| Relations | `s09_exams.attempt` |
| Original or copy | original (أصلية) |
| Version | `sequence`, part of the key |
| When corrected | Never corrected. |
| Sensitivity | private to its owner and to those authorised for a named purpose (خاص بصاحبه وبالمخوّلين لغرض محدد) |
| If lost | may not be lost once confirmed (لا يجوز فقده بعد التأكيد) |
| If it is down | blocks the task (يمنع المهمة) |
| Kept | **Open** (D210): no period is decided |
| Deleted | **Open** (D210): no erasure step is designed, and nothing deletes a row today |
| Withdrawn | **Open** (D246, D210): withdrawing consent locks the student's work, and the erasure it should start is not designed |

#### `s09_exams.submission`

| | |
|---|---|
| Purpose | The one receipt of an attempt, with its score (D130). |
| Kind of purpose | learning and assessment (تعلّم وتقييم) |
| Owner | s09_exams |
| Readers | The student reads their own. S11 gets the score. |
| Writers | S09 once, for the student or when the time is over. |
| Source | The confirmed answers and the key. |
| Relations | `s09_exams.attempt`, `s09_exams.exam_key` |
| Original or copy | original (أصلية) |
| Version | none: written once |
| When corrected | **Open** (D43): a corrected key has to show the score before and after, and the table holds one score |
| Sensitivity | private to its owner and to those authorised for a named purpose (خاص بصاحبه وبالمخوّلين لغرض محدد) |
| If lost | may not be lost once confirmed (لا يجوز فقده بعد التأكيد) |
| If it is down | blocks the task (يمنع المهمة) |
| Kept | **Open** (D210): no period is decided |
| Deleted | **Open** (D210): no erasure step is designed, and nothing deletes a row today |
| Withdrawn | **Open** (D246, D210): withdrawing consent locks the student's work, and the erasure it should start is not designed |

#### `s09_exams.outage`

| | |
|---|---|
| Purpose | Each time the student's connection was lost during an attempt, which their allowance makes good (D130). |
| Kind of purpose | learning and assessment (تعلّم وتقييم) |
| Owner | s09_exams |
| Readers | S09's clock. The student sees what is left of the allowance. |
| Writers | S09 adds a row. None is changed. |
| Source | The silence between two contacts. |
| Relations | `s09_exams.attempt` |
| Original or copy | original (أصلية) |
| Version | none: a row is never changed |
| When corrected | Nothing to correct. |
| Sensitivity | private to its owner and to those authorised for a named purpose (خاص بصاحبه وبالمخوّلين لغرض محدد) |
| If lost | may not be lost once confirmed (لا يجوز فقده بعد التأكيد) |
| If it is down | blocks the task (يمنع المهمة) |
| Kept | **Open** (D210): no period is decided |
| Deleted | **Open** (D210): no erasure step is designed, and nothing deletes a row today |
| Withdrawn | **Open** (D246, D210): withdrawing consent locks the student's work, and the erasure it should start is not designed |

#### `s11_progress.exam_record`

| | |
|---|---|
| Purpose | One submitted exam on the student's record (D87, D140). |
| Kind of purpose | learning and assessment (تعلّم وتقييم) |
| Owner | s11_progress |
| Readers | The student reads their own, right after an exam or later. |
| Writers | S11, when S09 reports a scored exam. |
| Source | S09's attempt, submission and exam. |
| Relations | `s01_identity.student`, `s09_exams.attempt`, `s09_exams.submission`, `s09_exams.exam`, `s05_library.book_edition` |
| Original or copy | a copy that can be rebuilt (قابلة لإعادة البناء) |
| Version | `version` of the attempt it was read from: an older one never replaces it |
| When corrected | A later version of the attempt replaces it. The score before is not kept. |
| Sensitivity | private to its owner and to those authorised for a named purpose (خاص بصاحبه وبالمخوّلين لغرض محدد) |
| If lost | can be rebuilt (يمكن إعادة بنائه). From: s09_exams.attempt, s09_exams.submission and s09_exams.exam |
| If it is down | can wait (يقبل الانتظار) |
| Kept | **Open** (D210): no period is decided |
| Deleted | **Open** (D210): no erasure step is designed, and nothing deletes a row today |
| Withdrawn | **Open** (D246, D210): withdrawing consent locks the student's work, and the erasure it should start is not designed |

#### `s11_progress.evidence`

| | |
|---|---|
| Purpose | What each answer shows of the idea it asks about: right, wrong or blank (D140, D251). |
| Kind of purpose | learning and assessment (تعلّم وتقييم) |
| Owner | s11_progress |
| Readers | The student reads their own. |
| Writers | S11, when S09 reports a scored exam. |
| Source | S09's answers and key. |
| Relations | `s11_progress.exam_record`, `s09_exams.answer`, `s09_exams.exam_key` |
| Original or copy | a copy that can be rebuilt (قابلة لإعادة البناء) |
| Version | none of its own: it goes with the version of its exam_record |
| When corrected | A later version of the attempt replaces every row of it. The rows before are not kept. |
| Sensitivity | private to its owner and to those authorised for a named purpose (خاص بصاحبه وبالمخوّلين لغرض محدد) |
| If lost | can be rebuilt (يمكن إعادة بنائه). From: s09_exams.answer, s09_exams.exam_paper and s09_exams.exam_key |
| If it is down | can wait (يقبل الانتظار) |
| Kept | **Open** (D210): no period is decided |
| Deleted | **Open** (D210): no erasure step is designed, and nothing deletes a row today |
| Withdrawn | **Open** (D246, D210): withdrawing consent locks the student's work, and the erasure it should start is not designed |

#### `s11_progress.help_record`

| | |
|---|---|
| Purpose | That a hint or a solution was opened, on the student's record. It proves neither weakness nor mastery (D100, D140). |
| Kind of purpose | learning and assessment (تعلّم وتقييم) |
| Owner | s11_progress |
| Readers | The student reads their own. |
| Writers | S11, when S08 reports an opening. |
| Source | S08's openings. |
| Relations | `s01_identity.student`, `s08_practice.help_opening` |
| Original or copy | a copy that can be rebuilt (قابلة لإعادة البناء) |
| Version | none: written once |
| When corrected | Nothing to correct. |
| Sensitivity | private to its owner and to those authorised for a named purpose (خاص بصاحبه وبالمخوّلين لغرض محدد) |
| If lost | can be rebuilt (يمكن إعادة بنائه). From: s08_practice.help_opening |
| If it is down | can wait (يقبل الانتظار) |
| Kept | **Open** (D210): no period is decided |
| Deleted | **Open** (D210): no erasure step is designed, and nothing deletes a row today |
| Withdrawn | **Open** (D246, D210): withdrawing consent locks the student's work, and the erasure it should start is not designed |

#### `s11_progress.card_work`

| | |
|---|---|
| Purpose | What the student did to a card of their mistakes notebook: their note, and taking it back (D141). |
| Kind of purpose | learning and assessment (تعلّم وتقييم) |
| Owner | s11_progress |
| Readers | The student reads their own, on a plan that opens the notebook. |
| Writers | The student, on the device they study on. |
| Source | The student's own words. |
| Relations | `s01_identity.student`, `s11_progress.evidence` |
| Original or copy | original (أصلية) |
| Version | `version`, which a save does not name, so the last one to arrive replaces the one before |
| When corrected | The student changes the note. The words before are not kept. |
| Sensitivity | private to its owner and to those authorised for a named purpose (خاص بصاحبه وبالمخوّلين لغرض محدد) |
| If lost | may not be lost once confirmed (لا يجوز فقده بعد التأكيد) |
| If it is down | can wait (يقبل الانتظار) |
| Kept | **Open** (D210): no period is decided |
| Deleted | **Open** (D210): no erasure step is designed, and nothing deletes a row today |
| Withdrawn | **Open** (D246, D210): withdrawing consent locks the student's work, and the erasure it should start is not designed |

#### `s11_progress.plan_task`

| | |
|---|---|
| Purpose | One thing the student plans to study: its place in a book, its day and hour, whether it was begun and done, and what it was before their last change, so that it can be taken back (D143, D144, D233). |
| Kind of purpose | learning and assessment (تعلّم وتقييم) |
| Owner | s11_progress |
| Readers | The student reads their own. |
| Writers | The student, on the device they study on, by hand or by applying a plan. S11, when the exam of the lesson is handed in or a question of it is answered. |
| Source | The student's own choice, or the planner's rule from their hours and the library's lessons. |
| Relations | `s01_identity.student`, `s05_library.book_page`, `s11_progress.plan_round` |
| Original or copy | original (أصلية) |
| Version | `version`: a change names the one it was made on, and an older one is refused (D212) |
| When corrected | The student changes, moves or removes it. Only the state before the last change is kept. |
| Sensitivity | private to its owner and to those authorised for a named purpose (خاص بصاحبه وبالمخوّلين لغرض محدد) |
| If lost | may not be lost once confirmed (لا يجوز فقده بعد التأكيد) |
| If it is down | allows a substitute (يسمح ببديل) |
| Kept | **Open** (D210): no period is decided |
| Deleted | **Open** (D210): a task the student removes is hidden, so that it can be taken back, and nothing deletes the row today |
| Withdrawn | **Open** (D246, D210): withdrawing consent locks the student's work, and the erasure it should start is not designed |

#### `s11_progress.plan_round`

| | |
|---|---|
| Purpose | One time the student applied a plan of the planner, so that all of it can be taken back at once (D143). |
| Kind of purpose | learning and assessment (تعلّم وتقييم) |
| Owner | s11_progress |
| Readers | The student sees whether their last one can be taken back. |
| Writers | The student, when they apply a plan or take it back. |
| Source | The planner. |
| Relations | `s01_identity.student` |
| Original or copy | original (أصلية) |
| Version | `version`: 1, and 2 once it was taken back |
| When corrected | Nothing to correct: another plan is another row. |
| Sensitivity | private to its owner and to those authorised for a named purpose (خاص بصاحبه وبالمخوّلين لغرض محدد) |
| If lost | may not be lost once confirmed (لا يجوز فقده بعد التأكيد) |
| If it is down | allows a substitute (يسمح ببديل) |
| Kept | **Open** (D210): no period is decided |
| Deleted | **Open** (D210): no erasure step is designed, and nothing deletes a row today |
| Withdrawn | **Open** (D246, D210): withdrawing consent locks the student's work, and the erasure it should start is not designed |

#### `s11_progress.plan_setting`

| | |
|---|---|
| Purpose | The student's time as they gave it: free hours, the day's limit, protected times with a short name such as a private lesson, exam days, and the lesson each subject begins with (D143, D144). |
| Kind of purpose | learning and assessment (تعلّم وتقييم) |
| Owner | s11_progress |
| Readers | The student reads their own. |
| Writers | The student, on the device they study on. |
| Source | The student. Nothing is assumed of an hour they did not describe. |
| Relations | `s01_identity.student`, `s05_library.book_edition` |
| Original or copy | original (أصلية) |
| Version | `version`: a save names the one it was made on, and an older one is refused (D212) |
| When corrected | The student saves it again. What was there before is not kept. |
| Sensitivity | private to its owner and to those authorised for a named purpose (خاص بصاحبه وبالمخوّلين لغرض محدد) |
| If lost | may not be lost once confirmed (لا يجوز فقده بعد التأكيد) |
| If it is down | allows a substitute (يسمح ببديل) |
| Kept | **Open** (D210): no period is decided |
| Deleted | **Open** (D210): the student can empty it, and no erasure step is designed |
| Withdrawn | **Open** (D246, D210): withdrawing consent locks the student's work, and the erasure it should start is not designed |

#### `s10_assistant.conversation`

| | |
|---|---|
| Purpose | A student's conversation with the assistant: its mode, and the book, page and question it was last about (D136, D138). |
| Kind of purpose | learning and assessment (تعلّم وتقييم) |
| Owner | s10_assistant |
| Readers | The student reads their own, and not while an exam runs. No staff screen shows it. Who else may is for the privacy review (D136). |
| Writers | The student begins one, only after consent and with a plan that has it (D246). |
| Source | The student. |
| Relations | `s01_identity.student`, `s05_library.book_page` |
| Original or copy | original (أصلية) |
| Version | none: `last_message_at` moves |
| When corrected | The place changes when the student asks from another page. |
| Sensitivity | private to its owner and to those authorised for a named purpose (خاص بصاحبه وبالمخوّلين لغرض محدد) |
| If lost | may not be lost once confirmed (لا يجوز فقده بعد التأكيد) |
| If it is down | allows a substitute (يسمح ببديل) |
| Kept | **Open** (D136, D210): the period is left to the privacy review |
| Deleted | The student deletes one or all of them, and the row goes at once with its messages. What backups hold is open (D210). |
| Withdrawn | **Open** (D246, D210): withdrawing consent closes the assistant, and the erasure it should start is not designed. The student can still delete |

#### `s10_assistant.message`

| | |
|---|---|
| Purpose | What the student wrote and what was answered, with the pages it came from, so that a lost answer is read again and not made again (D207), and so that D95 can judge an answer with those before it. |
| Kind of purpose | learning and assessment (تعلّم وتقييم) |
| Owner | s10_assistant |
| Readers | The student reads their own, and not while an exam runs. The last turns of the same conversation go to the model, without names, phones, emails or links. |
| Writers | S10. An answer is written once, after its checks. One that was stopped or failed keeps no words. |
| Source | The student's words, a rule of S10, or the model of S12. |
| Relations | `s10_assistant.conversation`, `s05_library.book_page`, `s12_agent_ops.model_call`, `s04_entitlements.usage_reservation` |
| Original or copy | original (أصلية) |
| Version | none: `state` goes from pending to done, stopped or failed |
| When corrected | Nothing to correct. The citations name the page an answer came from, and not its version. |
| Sensitivity | private to its owner and to those authorised for a named purpose (خاص بصاحبه وبالمخوّلين لغرض محدد) |
| If lost | may not be lost once confirmed (لا يجوز فقده بعد التأكيد) |
| If it is down | allows a substitute (يسمح ببديل) |
| Kept | **Open** (D136, D210): the period is left to the privacy review |
| Deleted | Goes with its conversation. Words that tell of a danger to the student are never written down, here or anywhere (D246). |
| Withdrawn | **Open** (D246, D210): withdrawing consent closes the assistant, and the erasure it should start is not designed. The student can still delete |

#### `s10_assistant.preference`

| | |
|---|---|
| Purpose | How the student likes things explained in each subject: one value of a closed list for the manner, the detail and the dialect (D136). |
| Kind of purpose | learning and assessment (تعلّم وتقييم) |
| Owner | s10_assistant |
| Readers | The student reads their own. The values, without the student, go to the model with a question. |
| Writers | The student, in the settings or by saying so in the chat. Nothing is concluded from other words. |
| Source | The student's own choice. |
| Relations | `s01_identity.student` |
| Original or copy | original (أصلية) |
| Version | none: `set_at` |
| When corrected | The student chooses again, and the value before is not kept. |
| Sensitivity | private to its owner and to those authorised for a named purpose (خاص بصاحبه وبالمخوّلين لغرض محدد) |
| If lost | may not be lost once confirmed (لا يجوز فقده بعد التأكيد) |
| If it is down | allows a substitute (يسمح ببديل) |
| Kept | A lasting choice until the student forgets it. A passing one until the end of its day; its row goes with the student's next question. |
| Deleted | The student makes the assistant forget one, a subject or all. The row goes at once. What backups hold is open (D210). |
| Withdrawn | **Open** (D246, D210): withdrawing consent closes the assistant, and the erasure it should start is not designed. The student can still delete |

#### `s10_assistant.held_question`

| | |
|---|---|
| Purpose | A question whose solution was missing, unclear or in conflict when the student asked, so they can go back to it once it is mended (D137). |
| Kind of purpose | learning and assessment (تعلّم وتقييم) |
| Owner | s10_assistant |
| Readers | The student reads their own. |
| Writers | S10, when the reference fails the student. The student lets it go. |
| Source | The question's place and the versions of its page and solution. |
| Relations | `s01_identity.student`, `s05_library.book_page`, `s05_library.question_solution` |
| Original or copy | original (أصلية) |
| Version | `page_version` and `solution_version` are those the student met |
| When corrected | Asking again brings it up to date. |
| Sensitivity | private to its owner and to those authorised for a named purpose (خاص بصاحبه وبالمخوّلين لغرض محدد) |
| If lost | may not be lost once confirmed (لا يجوز فقده بعد التأكيد) |
| If it is down | can wait (يقبل الانتظار) |
| Kept | Until the student lets it go |
| Deleted | The student deletes it, and the row goes at once. What backups hold is open (D210). |
| Withdrawn | **Open** (D246, D210): withdrawing consent closes the assistant, and the erasure it should start is not designed. The student can still delete |

### Learning: stores outside the module tables

#### `model.provider`

| | |
|---|---|
| Purpose | What a model needs to answer one question: grade, subject, passages of the book, opened hints, chosen manner, the last turns and the question. docs/api-assistant.md lists it whole. |
| Kind of purpose | learning and assessment (تعلّم وتقييم) |
| Where | outside the platform, with the provider the owner chooses. None is chosen, and nothing is sent today |
| Owner | s12_agent_ops |
| Readers | **Open** (D213): the provider's own terms |
| Writers | S12, for each question a rule does not answer. |
| Source | S10 |
| Relations | `s10_assistant.message`, `s05_library.book_page` |
| Original or copy | a copy that can be rebuilt (قابلة لإعادة البناء) |
| Version | none |
| When corrected | Nothing to correct. |
| Sensitivity | private to its owner and to those authorised for a named purpose (خاص بصاحبه وبالمخوّلين لغرض محدد) |
| If lost | can be rebuilt (يمكن إعادة بنائه). From: Asked again |
| If it is down | allows a substitute (يسمح ببديل) |
| Kept | **Open** (D213, D246): the provider's terms, and a Jordanian lawyer's view of sending it abroad |
| Deleted | **Open** (D213, D210): it depends on the provider the owner chooses and its terms |
| Withdrawn | **Open** (D213, D246): it depends on the provider the owner chooses and its terms |

## Operation (التشغيل)

### Operation: tables

#### `s01_identity.user`

| | |
|---|---|
| Purpose | The login of every person, student or staff: name, username, password digest, and an email. A student's email is here only once a code or a link proved that it reaches them (D157, D158). Other uses: The display name is shown to the guardian who opens a consent link. The table also has columns for signing in with Google or GitHub and for a profile picture. They came with the base, and no document gives them a purpose. |
| Kind of purpose | account, school and permissions (حساب ومدرسة وصلاحيات) |
| Owner | s01_identity |
| Readers | The person reads their own. Staff with user.read list staff accounts, and the owners list all. The password digest is given to nobody. The base's admin panel, off by default, shows every account to its one administrator. |
| Writers | The person changes their own profile and closes their own account, a student with the password. Staff with user.create or user.update act on other accounts, and only an administrator closes or erases another person's. A recovery sets the password. A student who confirms their email puts it here. |
| Source | Typed by the person at sign-up, or by staff who create an account. |
| Relations | `s01_identity.user_roles`, `s01_identity.student` |
| Original or copy | original (أصلية) |
| Version | none for the row. `token_version` only makes older sessions worthless |
| When corrected | Overwritten in place. The value before is not kept. |
| Sensitivity | private to its owner and to those authorised for a named purpose (خاص بصاحبه وبالمخوّلين لغرض محدد) |
| If lost | may not be lost once confirmed (لا يجوز فقده بعد التأكيد) |
| If it is down | blocks the task (يمنع المهمة) |
| Kept | **Open** (D210): no period is decided |
| Deleted | **Open** (D210): closing an account marks the row. The administrator's deletion blanks the name, username and password and keeps the email |
| Withdrawn | **Open** (D246, D210): closing an account or withdrawing consent leaves every other table as it is |

#### `s01_identity.roles`

| | |
|---|---|
| Purpose | Named sets of permissions for staff (D151). |
| Kind of purpose | account, school and permissions (حساب ومدرسة وصلاحيات) |
| Owner | s01_identity |
| Readers | Staff with role.read. |
| Writers | Staff with role.create, role.update or role.delete, and only for permissions they hold themselves. |
| Source | Typed by authorised staff. |
| Relations | `s01_identity.role_permissions`, `s01_identity.user_roles` |
| Original or copy | original (أصلية) |
| Version | none |
| When corrected | Overwritten in place. The value before is not kept. |
| Sensitivity | private to its owner and to those authorised for a named purpose (خاص بصاحبه وبالمخوّلين لغرض محدد) |
| If lost | may not be lost once confirmed (لا يجوز فقده بعد التأكيد) |
| If it is down | blocks the task (يمنع المهمة) |
| Kept | **Open** (D210): no period is decided |
| Deleted | **Open** (D210): authorised staff delete a role at once, and its assignments with it. No trace is kept |
| Withdrawn | Deleting the role takes it from everyone who holds it. |

#### `s01_identity.role_permissions`

| | |
|---|---|
| Purpose | Which permissions each role carries (D151). |
| Kind of purpose | account, school and permissions (حساب ومدرسة وصلاحيات) |
| Owner | s01_identity |
| Readers | Staff with role.read, and the code that checks permissions. |
| Writers | Staff with role.create or role.update, and only for permissions they hold themselves. |
| Source | Chosen by authorised staff from the permissions the code declares. |
| Relations | `s01_identity.roles` |
| Original or copy | original (أصلية) |
| Version | none |
| When corrected | The whole set is deleted and written again. The set before is not kept. |
| Sensitivity | private to its owner and to those authorised for a named purpose (خاص بصاحبه وبالمخوّلين لغرض محدد) |
| If lost | may not be lost once confirmed (لا يجوز فقده بعد التأكيد) |
| If it is down | blocks the task (يمنع المهمة) |
| Kept | **Open** (D210): no period is decided |
| Deleted | **Open** (D210): rows go with their role, and no trace is kept |
| Withdrawn | Taking a permission off a role takes it from everyone who holds the role. |

#### `s01_identity.user_roles`

| | |
|---|---|
| Purpose | Which roles each person holds (D151, D152). |
| Kind of purpose | account, school and permissions (حساب ومدرسة وصلاحيات) |
| Owner | s01_identity |
| Readers | Staff with role.read, and the code that checks permissions. |
| Writers | Staff with role.assign, and only for roles whose permissions they hold. |
| Source | Assigned by authorised staff. |
| Relations | `s01_identity.user`, `s01_identity.roles` |
| Original or copy | original (أصلية) |
| Version | none |
| When corrected | The row is deleted and another written. |
| Sensitivity | private to its owner and to those authorised for a named purpose (خاص بصاحبه وبالمخوّلين لغرض محدد) |
| If lost | may not be lost once confirmed (لا يجوز فقده بعد التأكيد) |
| If it is down | blocks the task (يمنع المهمة) |
| Kept | **Open** (D210): no period is decided |
| Deleted | **Open** (D210): rows go when the role is taken away, and no trace is kept |
| Withdrawn | Taking the role away ends the permission at the next request. |

#### `s01_identity.student`

| | |
|---|---|
| Purpose | Who the student is on the platform, with a fixed id: grade, track, the family's phone, an email that was not confirmed yet, when each of the two was confirmed, whether the student said they are 18, whether the account is a real student's, a demo or a test, and the code drawn over the pages (D123, D157). Other uses: The watermark code can lead from a leaked page back to the account. Only the owners may make that link (D161, D206), and no screen for it exists. |
| Kind of purpose | account, school and permissions (حساب ومدرسة وصلاحيات) |
| Owner | s01_identity |
| Readers | The student reads their own. Other modules ask S01 whether a student exists and which grade they are in. The phone is also counted, never shown, to limit how many accounts confirm one number. |
| Writers | The end of the student's sign-up. Afterwards a confirmation changes the row (a code to the phone or to the email, or the link of a changed email), and the student changes the track. |
| Source | Typed by the student at sign-up, the family's phone with them. That the student is 18 is their word. The watermark code is random. |
| Relations | `s01_identity.user` |
| Original or copy | original (أصلية) |
| Version | `version` |
| When corrected | The student corrects the track, and the email. No route corrects the rest today. |
| Sensitivity | private to its owner and to those authorised for a named purpose (خاص بصاحبه وبالمخوّلين لغرض محدد) |
| If lost | may not be lost once confirmed (لا يجوز فقده بعد التأكيد) |
| If it is down | blocks the task (يمنع المهمة) |
| Kept | **Open** (D210): no period is decided |
| Deleted | **Open** (D210): deleting the login leaves this row, the family's phone and an unconfirmed email with it |
| Withdrawn | **Open** (D246, D210): withdrawing consent locks the student's work, and the erasure it should start is not designed |

#### `s01_identity.student_device`

| | |
|---|---|
| Purpose | The devices a student registered, three at most (D160). |
| Kind of purpose | account, school and permissions (حساب ومدرسة وصلاحيات) |
| Owner | s01_identity |
| Readers | The student reads their own. |
| Writers | The student registers a device, and removes one with the password. The code notes when it was last used. |
| Source | The browser the student signs in from, and the name the student gives it. |
| Relations | `s01_identity.student` |
| Original or copy | original (أصلية) |
| Version | `version`, which does not grow when `last_activity_at` does |
| When corrected | Removed and registered again. |
| Sensitivity | private to its owner and to those authorised for a named purpose (خاص بصاحبه وبالمخوّلين لغرض محدد) |
| If lost | can be rebuilt (يمكن إعادة بنائه). From: The student registering the device again |
| If it is down | blocks the task (يمنع المهمة) |
| Kept | Until the student removes the device (D160). What happens after the account closes is part of D210. |
| Deleted | The student removes it with the password, and its sessions end (D160). |
| Withdrawn | **Open** (D246, D210): withdrawing consent locks the student's work, and the erasure it should start is not designed |

#### `s01_identity.active_study`

| | |
|---|---|
| Purpose | The one device the student studies on now (D160). |
| Kind of purpose | account, school and permissions (حساب ومدرسة وصلاحيات) |
| Owner | s01_identity |
| Readers | The student reads their own. S05, S08, S09 and S11 ask whether a request comes from it. |
| Writers | S01, when a device takes the place, when the student moves study, and when a device is removed. |
| Source | The student's requests to study. |
| Relations | `s01_identity.student`, `s01_identity.student_device` |
| Original or copy | original (أصلية) |
| Version | `version`: a move names the one it saw, so of two at once one is refused |
| When corrected | The next move replaces it. |
| Sensitivity | private to its owner and to those authorised for a named purpose (خاص بصاحبه وبالمخوّلين لغرض محدد) |
| If lost | can be rebuilt (يمكن إعادة بنائه). From: The next request to study, which takes the free place |
| If it is down | blocks the task (يمنع المهمة) |
| Kept | **Open** (D210): no period is decided |
| Deleted | **Open** (D210): no erasure step is designed, and nothing deletes a row today |
| Withdrawn | **Open** (D246, D210): withdrawing consent locks the student's work, and the erasure it should start is not designed |

#### `s01_identity.study_move`

| | |
|---|---|
| Purpose | Each move of study between two devices, to notice unusual switching (D160). |
| Kind of purpose | account, school and permissions (حساب ومدرسة وصلاحيات) |
| Owner | s01_identity |
| Readers | S01 counts a student's own moves. No screen shows them. |
| Writers | S01 adds a row at each move. None is changed. |
| Source | The student's confirmed move. |
| Relations | `s01_identity.student`, `s01_identity.student_device` |
| Original or copy | original (أصلية) |
| Version | none: a row is never changed |
| When corrected | Nothing to correct. |
| Sensitivity | private to its owner and to those authorised for a named purpose (خاص بصاحبه وبالمخوّلين لغرض محدد) |
| If lost | **Open** (D209): it cannot be rebuilt, and 28.2 does not say whether losing it is allowed |
| If it is down | can wait (يقبل الانتظار) |
| Kept | **Open** (D210): only the last 24 hours are counted, and rows stay for ever today |
| Deleted | **Open** (D210): no erasure step is designed, and nothing deletes a row today |
| Withdrawn | **Open** (D246, D210): withdrawing consent locks the student's work, and the erasure it should start is not designed |

#### `s01_identity.consent_link`

| | |
|---|---|
| Purpose | A link the student sends to a guardian, good once and for a short time (D246). |
| Kind of purpose | account, school and permissions (حساب ومدرسة وصلاحيات) |
| Owner | s01_identity |
| Readers | Whoever holds the link reads the student's name and the text of the consent. |
| Writers | The student makes one. Consenting uses it up and closes the others. |
| Source | The student's request. The token is signed from the id and not stored. |
| Relations | `s01_identity.student` |
| Original or copy | original (أصلية) |
| Version | none, though `used_at` and `expires_at` change |
| When corrected | The student makes another. |
| Sensitivity | private to its owner and to those authorised for a named purpose (خاص بصاحبه وبالمخوّلين لغرض محدد) |
| If lost | can be rebuilt (يمكن إعادة بنائه). From: The student making another link |
| If it is down | blocks the task (يمنع المهمة) |
| Kept | **Open** (D210): the link stops working when its time is over, and the row stays for ever today |
| Deleted | **Open** (D210): no erasure step is designed, and nothing deletes a row today |
| Withdrawn | **Open** (D246, D210): withdrawing consent locks the student's work, and the erasure it should start is not designed |

#### `s01_identity.consent`

| | |
|---|---|
| Purpose | Each consent, with its time and the exact text agreed to, and its withdrawal (D246). |
| Kind of purpose | account, school and permissions (حساب ومدرسة وصلاحيات) |
| Owner | s01_identity |
| Readers | The student reads their own. Other modules only learn whether one is in force. |
| Writers | A guardian through the link, or a student of 18 or more. Either may withdraw it. |
| Source | The guardian's or the student's own act. The birth date is the student's word, and only an adult is asked for it. |
| Relations | `s01_identity.student`, `s01_identity.consent_link` |
| Original or copy | original (أصلية) |
| Version | `version` |
| When corrected | A consent is not corrected: it is withdrawn, and another given. |
| Sensitivity | private to its owner and to those authorised for a named purpose (خاص بصاحبه وبالمخوّلين لغرض محدد) |
| If lost | may not be lost once confirmed (لا يجوز فقده بعد التأكيد) |
| If it is down | blocks the task (يمنع المهمة) |
| Kept | **Open** (D210): no period is decided |
| Deleted | **Open** (D210): no erasure step is designed, and nothing deletes a row today |
| Withdrawn | The row is marked with the time and who withdrew, and only the trial lesson stays open (D246). The erasure this starts is open under D210. |

#### `s01_identity.recovery_code`

| | |
|---|---|
| Purpose | The digest of the one recovery code in force for a student (D158, D159). |
| Kind of purpose | account, school and permissions (حساب ومدرسة وصلاحيات) |
| Owner | s01_identity |
| Readers | Nobody. The student reads only when it was issued. |
| Writers | The student, with the password. Using it replaces it, and a password reset by email voids it. |
| Source | Worked out from the student's id and the request. The code itself is never stored. |
| Relations | `s01_identity.student` |
| Original or copy | original (أصلية) |
| Version | `version` |
| When corrected | A new code takes the old one's place. |
| Sensitivity | highly restricted, by special authorisation (شديد التقييد بتفويض خاص) |
| If lost | can be rebuilt (يمكن إعادة بنائه). From: The student issuing a new code with the password |
| If it is down | allows a substitute (يسمح ببديل) |
| Kept | Until it is used, replaced or voided (D159). |
| Deleted | Voided by a password reset by email (D159). After the account closes, it is part of D210. |
| Withdrawn | **Open** (D246, D210): withdrawing consent locks the student's work, and the erasure it should start is not designed |

#### `s01_identity.recovery_request`

| | |
|---|---|
| Purpose | A request for a person to check whose account it is, from someone who lost both ways in (D158, D165). |
| Kind of purpose | account, school and permissions (حساب ومدرسة وصلاحيات) |
| Owner | s01_identity |
| Readers | Staff with recovery.read, and of the username and the typed texts only the owners. The one who asked reads only where it stands, through their link. |
| Writers | Anyone may ask. Staff with recovery.decide decide it, and an owner when it was referred. |
| Source | Typed by the one who asks, true or not. |
| Relations | `s01_identity.student`, `s01_identity.recovery_decision` |
| Original or copy | original (أصلية) |
| Version | `version` |
| When corrected | Another request. |
| Sensitivity | highly restricted, by special authorisation (شديد التقييد بتفويض خاص) |
| If lost | may not be lost once confirmed (لا يجوز فقده بعد التأكيد) |
| If it is down | can wait (يقبل الانتظار) |
| Kept | **Open** (D210): no period is decided |
| Deleted | **Open** (D210): no erasure step is designed, and nothing deletes a row today |
| Withdrawn | **Open** (D246, D210): withdrawing consent locks the student's work, and the erasure it should start is not designed |

#### `s01_identity.recovery_decision`

| | |
|---|---|
| Purpose | Who decided on a recovery request, on what evidence and why: the audit record (D165). |
| Kind of purpose | operation, quality and audit (تشغيل وجودة وتدقيق) |
| Owner | s01_identity |
| Readers | Staff with recovery.read, and of the username and the typed texts only the owners. |
| Writers | Staff with recovery.decide add a row. None is changed. |
| Source | The decision of an authorised person. |
| Relations | `s01_identity.recovery_request`, `s01_identity.user` |
| Original or copy | original (أصلية) |
| Version | none: a row is never changed |
| When corrected | Another decision is another row. |
| Sensitivity | highly restricted, by special authorisation (شديد التقييد بتفويض خاص) |
| If lost | may not be lost once confirmed (لا يجوز فقده بعد التأكيد) |
| If it is down | can wait (يقبل الانتظار) |
| Kept | **Open** (D210): no period is decided |
| Deleted | **Open** (D210): no erasure step is designed, and nothing deletes a row today |
| Withdrawn | Not withdrawn: it is the proof of who decided. |

#### `s01_identity.signup`

| | |
|---|---|
| Purpose | A sign-up under way, before there is an account: the username, the password digest, the family's phone and the email, and which of the two was confirmed (D157). |
| Kind of purpose | account, school and permissions (حساب ومدرسة وصلاحيات) |
| Owner | s01_identity |
| Readers | Whoever holds the token that the first step answered with reads the username, phone and email back. |
| Writers | The one signing up, with that token. No session exists yet. |
| Source | Typed by the student, who may be under 18, before any consent is given. |
| Relations | none |
| Original or copy | original (أصلية) |
| Version | `version` |
| When corrected | The phone or the email is changed while it is not confirmed. For the rest the student starts again. |
| Sensitivity | highly restricted, by special authorisation (شديد التقييد بتفويض خاص) |
| If lost | can be rebuilt (يمكن إعادة بنائه). From: The student signing up again |
| If it is down | blocks the task (يمنع المهمة) |
| Kept | One hour from the first step, SIGNUP_LIFETIME in the code. No document gives a number: open (D210) |
| Deleted | When the account is made, or by the hourly sweep once the hour is over. Without a running worker nothing sweeps. |
| Withdrawn | Leaving the page is enough: the row goes after its hour. |

#### `s01_identity.verification_code`

| | |
|---|---|
| Purpose | The codes sent to confirm a phone or an email, as keyed digests, with the guesses made. It also counts how many went to one address (D157). |
| Kind of purpose | account, school and permissions (حساب ومدرسة وصلاحيات) |
| Owner | s01_identity |
| Readers | Nobody. The module compares what is typed, and counts. |
| Writers | The module, when a code is asked for or typed. |
| Source | Random. The address is kept as a digest that needs the server's key. |
| Relations | `s01_identity.signup`, `s01_identity.student` |
| Original or copy | original (أصلية) |
| Version | none: a new code is a new row |
| When corrected | A new code takes the old one's place. |
| Sensitivity | highly restricted, by special authorisation (شديد التقييد بتفويض خاص) |
| If lost | can be rebuilt (يمكن إعادة بنائه). From: Asking for another code. The count towards the limits would start again |
| If it is down | blocks the task (يمنع المهمة) |
| Kept | A day after it was sent, as long as the limits look back. No document gives a number: open (D210) |
| Deleted | By the hourly sweep. Without a running worker nothing sweeps. |
| Withdrawn | Not tied to consent. |

#### `s01_identity.development_message`

| | |
|---|---|
| Purpose | What the development sender would have sent: the address and the code, in the clear. For developers and tests, and empty anywhere real students are. |
| Kind of purpose | operation, quality and audit (تشغيل وجودة وتدقيق) |
| Owner | s01_identity |
| Readers | A developer or a test, where ENVIRONMENT is development or local. The code that reads it refuses elsewhere, and no route shows it. |
| Writers | The development sender, which refuses to work in staging and production. |
| Source | A sign-up on a development machine, with made-up data. |
| Relations | none |
| Original or copy | original (أصلية) |
| Version | none: rows are only added |
| When corrected | Nothing to correct. |
| Sensitivity | highly restricted, by special authorisation (شديد التقييد بتفويض خاص) |
| If lost | can be rebuilt (يمكن إعادة بنائه). From: Asking for another code |
| If it is down | can wait (يقبل الانتظار) |
| Kept | A day. No document gives a number: open (D210) |
| Deleted | By the hourly sweep. Without a running worker nothing sweeps. |
| Withdrawn | Not tied to consent: no real student's data belongs here. |

#### `s01_identity.crudauth_store`

| | |
|---|---|
| Purpose | Sessions and sign-in tokens, only when SESSION_BACKEND is `database`. Empty with the default settings, which use Redis. |
| Kind of purpose | account, school and permissions (حساب ومدرسة وصلاحيات) |
| Owner | s01_identity |
| Readers | The sign-in library. The student sees a list of their own sessions. |
| Writers | The sign-in library. |
| Source | A sign-in: the address, the browser and the times. |
| Relations | `s01_identity.user` |
| Original or copy | original (أصلية) |
| Version | `version`, the library's own |
| When corrected | Signing in again. |
| Sensitivity | highly restricted, by special authorisation (شديد التقييد بتفويض خاص) |
| If lost | can be rebuilt (يمكن إعادة بنائه). From: The person signing in again |
| If it is down | blocks the task (يمنع المهمة) |
| Kept | **Open** (D210): a session ends after SESSION_TIMEOUT_MINUTES without use, 30 by default. That is a setting of the code and no document gives it |
| Deleted | The library deletes what expired. A person ends their own sessions (D160). |
| Withdrawn | Changing the password or the address ends the account's sessions. |

#### `s01_identity.crudauth_counters`

| | |
|---|---|
| Purpose | Counts of failed sign-ins and of requests, only when RATE_LIMITER_BACKEND is `database`. Empty with the default settings, which use Redis. |
| Kind of purpose | operation, quality and audit (تشغيل وجودة وتدقيق) |
| Owner | s01_identity |
| Readers | The sign-in library and the request limiter. |
| Writers | The sign-in library and the request limiter. |
| Source | Failed sign-ins and requests, by address and by account. |
| Relations | none |
| Original or copy | original (أصلية) |
| Version | none: a count that starts again |
| When corrected | scripts/unlock_account.py clears an account's count. |
| Sensitivity | private to its owner and to those authorised for a named purpose (خاص بصاحبه وبالمخوّلين لغرض محدد) |
| If lost | **Open** (D209): it cannot be rebuilt, and 28.2 does not say whether losing it is allowed |
| If it is down | blocks the task (يمنع المهمة) |
| Kept | **Open** (D210): a count ends with its window, a setting of the code that no document gives |
| Deleted | A count that expired starts again from nothing. |
| Withdrawn | Not tied to consent. |

#### `s01_identity.operation`

| | |
|---|---|
| Purpose | Remembers the answer to each modifying request, so that sending it again changes nothing twice (D200). The answers of a sign-up hold ids and times, and no name, phone, email, code or token. The answer to a recovery decision holds the words of the one who asked, and one to a registration from before the sign-up in steps holds the name, username and family phone. |
| Kind of purpose | operation, quality and audit (تشغيل وجودة وتدقيق) |
| Owner | s01_identity |
| Readers | Only the code that repeats an answer to the same actor with the same operation id. No screen shows it. |
| Writers | The module's own code, in the transaction that makes the change. A row is never changed after its request ends. |
| Source | The request itself: a keyed digest of what was asked, and the answer given. |
| Relations | `s01_identity.student`, `s01_identity.user` |
| Original or copy | original (أصلية) |
| Version | none: one row for one operation id, written once |
| When corrected | Nothing is corrected. A repeated request gets the first answer, also when the record behind it changed since. |
| Sensitivity | highly restricted, by special authorisation (شديد التقييد بتفويض خاص) |
| If lost | may not be lost once confirmed (لا يجوز فقده بعد التأكيد) |
| If it is down | blocks the task (يمنع المهمة) |
| Kept | **Open** (D210): no period is decided, and rows stay for ever today |
| Deleted | **Open** (D210): no erasure step is designed, and nothing deletes a row today |
| Withdrawn | **Open** (D246, D210): withdrawing consent locks the student's work, and the erasure it should start is not designed |

#### `s01_identity.outbox_event`

| | |
|---|---|
| Purpose | Events the module has to tell others about, written with the change they report (D200). It names the student, device, consent or request that changed, by id. |
| Kind of purpose | operation, quality and audit (تشغيل وجودة وتدقيق) |
| Owner | s01_identity |
| Readers | The scheduled delivery job. The receiving module gets the seven fields of the event and asks the owner for the rest. |
| Writers | The module's own code adds a row. The delivery job marks it sent, failed or set aside. |
| Source | The change made in the same transaction. |
| Relations | `s01_identity.student` |
| Original or copy | original (أصلية) |
| Version | `contract_version` is the version of the event's form, `record_version` that of the record it names |
| When corrected | An event is not corrected: another change is another event. |
| Sensitivity | private to its owner and to those authorised for a named purpose (خاص بصاحبه وبالمخوّلين لغرض محدد) |
| If lost | may not be lost once confirmed (لا يجوز فقده بعد التأكيد) |
| If it is down | can wait (يقبل الانتظار) |
| Kept | **Open** (D210): no period is decided, and sent events stay for ever today |
| Deleted | **Open** (D210): no erasure step is designed, and nothing deletes a row today |
| Withdrawn | **Open** (D246, D210): withdrawing consent locks the student's work, and the erasure it should start is not designed |

#### `s01_identity.processed_event`

| | |
|---|---|
| Purpose | Marks which events this module has handled, so that a repeated delivery has no second effect (D200). |
| Kind of purpose | operation, quality and audit (تشغيل وجودة وتدقيق) |
| Owner | s01_identity |
| Readers | The module's own event handlers. |
| Writers | The module's own event handlers, in the transaction of the effect. |
| Source | Events of other modules. |
| Relations | none |
| Original or copy | original (أصلية) |
| Version | none: one row for one event, written once |
| When corrected | Nothing to correct. |
| Sensitivity | private to its owner and to those authorised for a named purpose (خاص بصاحبه وبالمخوّلين لغرض محدد) |
| If lost | may not be lost once confirmed (لا يجوز فقده بعد التأكيد) |
| If it is down | can wait (يقبل الانتظار) |
| Kept | **Open** (D210): no period is decided, and marks stay for ever today |
| Deleted | **Open** (D210): no erasure step is designed, and nothing deletes a row today |
| Withdrawn | **Open** (D246, D210): withdrawing consent locks the student's work, and the erasure it should start is not designed |

#### `s03_finance.activation_code`

| | |
|---|---|
| Purpose | A code good once: the plan and months it opens, and how it ended. Either an owner issued it for one matched CliQ transfer and one account (D247), or it is one of a batch for paper and names its student only once used. |
| Kind of purpose | finance and subscriptions (مالية واشتراكات) |
| Owner | s03_finance |
| Readers | Staff with activation_code.read. The code itself is in no column: a digest and its last four signs are. |
| Writers | Staff with activation_code.issue, activation_code.batch or activation_code.revoke, which the documents leave to the owners. The student who uses it marks it used. |
| Source | Typed by the owner from the bank's application. A single code is drawn from the server's key, a batch's codes at random. |
| Relations | `s01_identity.student`, `s01_identity.user`, `s03_finance.code_batch`, `s04_entitlements.entitlement` |
| Original or copy | original (أصلية) |
| Version | `version` grows with each change |
| When corrected | A wrong code is revoked with a reason, and its transfer may then have another. |
| Sensitivity | highly restricted, by special authorisation (شديد التقييد بتفويض خاص) |
| If lost | may not be lost once confirmed (لا يجوز فقده بعد التأكيد) |
| If it is down | allows a substitute (يسمح ببديل) |
| Kept | **Open** (D210): no period is decided, and a transfer's record may have a legal one |
| Deleted | **Open** (D210): no erasure step is designed, and nothing deletes a row today |
| Withdrawn | **Open** (D246, D210): withdrawing consent leaves the payment's record as it is |

#### `s03_finance.code_batch`

| | |
|---|---|
| Purpose | A set of activation codes made at once for paper: its label, why, the plan and months, how many, and who made, activated and stopped it. No student is named here. |
| Kind of purpose | finance and subscriptions (مالية واشتراكات) |
| Owner | s03_finance |
| Readers | Staff with activation_code.read. |
| Writers | Staff with activation_code.batch, which no role has unless the owners give it. |
| Source | Typed by the owner who makes the batch. |
| Relations | `s01_identity.user`, `s03_finance.activation_code` |
| Original or copy | original (أصلية) |
| Version | `version` grows with each change |
| When corrected | A wrong batch is stopped with a reason, and another is made. |
| Sensitivity | highly restricted, by special authorisation (شديد التقييد بتفويض خاص) |
| If lost | may not be lost once confirmed (لا يجوز فقده بعد التأكيد) |
| If it is down | allows a substitute (يسمح ببديل) |
| Kept | **Open** (D210): no period is decided, and a sale's record may have a legal one |
| Deleted | **Open** (D210): nothing deletes a row today |
| Withdrawn | none: no student is in it |

#### `s03_finance.operation`

| | |
|---|---|
| Purpose | Remembers the answer to each modifying request, so that sending it again changes nothing twice (D200). The answer holds the student's username, the plan, the transfer reference and the last four signs of a code, and never the whole code. |
| Kind of purpose | operation, quality and audit (تشغيل وجودة وتدقيق) |
| Owner | s03_finance |
| Readers | Only the code that repeats an answer to the same actor with the same operation id. No screen shows it. |
| Writers | The module's own code, in the transaction that makes the change. A row is never changed after its request ends. |
| Source | The request itself: a keyed digest of what was asked, and the answer given. |
| Relations | `s01_identity.student`, `s01_identity.user` |
| Original or copy | original (أصلية) |
| Version | none: one row for one operation id, written once |
| When corrected | Nothing is corrected. A repeated request gets the first answer, also when the record behind it changed since. |
| Sensitivity | private to its owner and to those authorised for a named purpose (خاص بصاحبه وبالمخوّلين لغرض محدد) |
| If lost | may not be lost once confirmed (لا يجوز فقده بعد التأكيد) |
| If it is down | blocks the task (يمنع المهمة) |
| Kept | **Open** (D210): no period is decided, and rows stay for ever today |
| Deleted | **Open** (D210): no erasure step is designed, and nothing deletes a row today |
| Withdrawn | **Open** (D246, D210): withdrawing consent locks the student's work, and the erasure it should start is not designed |

#### `s03_finance.outbox_event`

| | |
|---|---|
| Purpose | Events the module has to tell others about, written with the change they report (D200). It names the activation code that changed, by id. |
| Kind of purpose | operation, quality and audit (تشغيل وجودة وتدقيق) |
| Owner | s03_finance |
| Readers | The scheduled delivery job. The receiving module gets the seven fields of the event and asks the owner for the rest. |
| Writers | The module's own code adds a row. The delivery job marks it sent, failed or set aside. |
| Source | The change made in the same transaction. |
| Relations | `s01_identity.student` |
| Original or copy | original (أصلية) |
| Version | `contract_version` is the version of the event's form, `record_version` that of the record it names |
| When corrected | An event is not corrected: another change is another event. |
| Sensitivity | private to its owner and to those authorised for a named purpose (خاص بصاحبه وبالمخوّلين لغرض محدد) |
| If lost | may not be lost once confirmed (لا يجوز فقده بعد التأكيد) |
| If it is down | can wait (يقبل الانتظار) |
| Kept | **Open** (D210): no period is decided, and sent events stay for ever today |
| Deleted | **Open** (D210): no erasure step is designed, and nothing deletes a row today |
| Withdrawn | **Open** (D246, D210): withdrawing consent locks the student's work, and the erasure it should start is not designed |

#### `s03_finance.processed_event`

| | |
|---|---|
| Purpose | Marks which events this module has handled, so that a repeated delivery has no second effect (D200). |
| Kind of purpose | operation, quality and audit (تشغيل وجودة وتدقيق) |
| Owner | s03_finance |
| Readers | The module's own event handlers. |
| Writers | The module's own event handlers, in the transaction of the effect. |
| Source | Events of other modules. |
| Relations | none |
| Original or copy | original (أصلية) |
| Version | none: one row for one event, written once |
| When corrected | Nothing to correct. |
| Sensitivity | private to its owner and to those authorised for a named purpose (خاص بصاحبه وبالمخوّلين لغرض محدد) |
| If lost | may not be lost once confirmed (لا يجوز فقده بعد التأكيد) |
| If it is down | can wait (يقبل الانتظار) |
| Kept | **Open** (D210): no period is decided, and marks stay for ever today |
| Deleted | **Open** (D210): no erasure step is designed, and nothing deletes a row today |
| Withdrawn | **Open** (D246, D210): withdrawing consent locks the student's work, and the erasure it should start is not designed |

#### `s04_entitlements.entitlement`

| | |
|---|---|
| Purpose | Which plan a student holds and for which period, who gave it and why, and its end (D193, D196). |
| Kind of purpose | finance and subscriptions (مالية واشتراكات) |
| Owner | s04_entitlements |
| Readers | The student reads their own plan. Staff with entitlement.read read a student's history. Other modules ask only whether a feature is open. |
| Writers | Staff with entitlement.grant add a row, and with entitlement.revoke end one. Payments will add rows once S03 exists. |
| Source | An administrative grant. No payment is connected yet. |
| Relations | `s01_identity.student`, `s01_identity.user` |
| Original or copy | original (أصلية) |
| Version | `version` |
| When corrected | Revoked with a reason, and another granted. |
| Sensitivity | private to its owner and to those authorised for a named purpose (خاص بصاحبه وبالمخوّلين لغرض محدد) |
| If lost | may not be lost once confirmed (لا يجوز فقده بعد التأكيد) |
| If it is down | blocks the task (يمنع المهمة) |
| Kept | **Open** (D210): no period is decided |
| Deleted | **Open** (D210): no erasure step is designed, and nothing deletes a row today |
| Withdrawn | Revoked with who, when and why. The row stays. Withdrawing consent does not end it (D246). |

#### `s04_entitlements.usage_reservation`

| | |
|---|---|
| Purpose | Units of a counted service, held before the work and then confirmed or released (D207). |
| Kind of purpose | finance and subscriptions (مالية واشتراكات) |
| Owner | s04_entitlements |
| Readers | The student reads what is left of each service. No screen shows the rows. |
| Writers | S04, asked by the module that does the work. |
| Source | The student's use of a counted service. |
| Relations | `s01_identity.student`, `s04_entitlements.entitlement` |
| Original or copy | original (أصلية) |
| Version | `version` |
| When corrected | Released when the work failed. |
| Sensitivity | private to its owner and to those authorised for a named purpose (خاص بصاحبه وبالمخوّلين لغرض محدد) |
| If lost | may not be lost once confirmed (لا يجوز فقده بعد التأكيد) |
| If it is down | blocks the task (يمنع المهمة) |
| Kept | **Open** (D210): no period is decided |
| Deleted | **Open** (D210): no erasure step is designed, and nothing deletes a row today |
| Withdrawn | Units that are held are released. Units that were confirmed stay counted (D207). |

#### `s04_entitlements.operation`

| | |
|---|---|
| Purpose | Remembers the answer to each modifying request, so that sending it again changes nothing twice (D200). The answer holds the student's plan and the staff member's reason. |
| Kind of purpose | operation, quality and audit (تشغيل وجودة وتدقيق) |
| Owner | s04_entitlements |
| Readers | Only the code that repeats an answer to the same actor with the same operation id. No screen shows it. |
| Writers | The module's own code, in the transaction that makes the change. A row is never changed after its request ends. |
| Source | The request itself: a keyed digest of what was asked, and the answer given. |
| Relations | `s01_identity.student`, `s01_identity.user` |
| Original or copy | original (أصلية) |
| Version | none: one row for one operation id, written once |
| When corrected | Nothing is corrected. A repeated request gets the first answer, also when the record behind it changed since. |
| Sensitivity | private to its owner and to those authorised for a named purpose (خاص بصاحبه وبالمخوّلين لغرض محدد) |
| If lost | may not be lost once confirmed (لا يجوز فقده بعد التأكيد) |
| If it is down | blocks the task (يمنع المهمة) |
| Kept | **Open** (D210): no period is decided, and rows stay for ever today |
| Deleted | **Open** (D210): no erasure step is designed, and nothing deletes a row today |
| Withdrawn | **Open** (D246, D210): withdrawing consent locks the student's work, and the erasure it should start is not designed |

#### `s04_entitlements.outbox_event`

| | |
|---|---|
| Purpose | Events the module has to tell others about, written with the change they report (D200). It names the entitlement or the reservation that changed, by id. |
| Kind of purpose | operation, quality and audit (تشغيل وجودة وتدقيق) |
| Owner | s04_entitlements |
| Readers | The scheduled delivery job. The receiving module gets the seven fields of the event and asks the owner for the rest. |
| Writers | The module's own code adds a row. The delivery job marks it sent, failed or set aside. |
| Source | The change made in the same transaction. |
| Relations | `s01_identity.student` |
| Original or copy | original (أصلية) |
| Version | `contract_version` is the version of the event's form, `record_version` that of the record it names |
| When corrected | An event is not corrected: another change is another event. |
| Sensitivity | private to its owner and to those authorised for a named purpose (خاص بصاحبه وبالمخوّلين لغرض محدد) |
| If lost | may not be lost once confirmed (لا يجوز فقده بعد التأكيد) |
| If it is down | can wait (يقبل الانتظار) |
| Kept | **Open** (D210): no period is decided, and sent events stay for ever today |
| Deleted | **Open** (D210): no erasure step is designed, and nothing deletes a row today |
| Withdrawn | **Open** (D246, D210): withdrawing consent locks the student's work, and the erasure it should start is not designed |

#### `s04_entitlements.processed_event`

| | |
|---|---|
| Purpose | Marks which events this module has handled, so that a repeated delivery has no second effect (D200). |
| Kind of purpose | operation, quality and audit (تشغيل وجودة وتدقيق) |
| Owner | s04_entitlements |
| Readers | The module's own event handlers. |
| Writers | The module's own event handlers, in the transaction of the effect. |
| Source | Events of other modules. |
| Relations | none |
| Original or copy | original (أصلية) |
| Version | none: one row for one event, written once |
| When corrected | Nothing to correct. |
| Sensitivity | private to its owner and to those authorised for a named purpose (خاص بصاحبه وبالمخوّلين لغرض محدد) |
| If lost | may not be lost once confirmed (لا يجوز فقده بعد التأكيد) |
| If it is down | can wait (يقبل الانتظار) |
| Kept | **Open** (D210): no period is decided, and marks stay for ever today |
| Deleted | **Open** (D210): no erasure step is designed, and nothing deletes a row today |
| Withdrawn | **Open** (D246, D210): withdrawing consent locks the student's work, and the erasure it should start is not designed |

#### `s05_library.operation`

| | |
|---|---|
| Purpose | Remembers the answer to each modifying request, so that sending it again changes nothing twice (D200). No route of S05 changes anything yet, so the table is empty. |
| Kind of purpose | operation, quality and audit (تشغيل وجودة وتدقيق) |
| Owner | s05_library |
| Readers | Only the code that repeats an answer to the same actor with the same operation id. No screen shows it. |
| Writers | The module's own code, in the transaction that makes the change. A row is never changed after its request ends. |
| Source | The request itself: a keyed digest of what was asked, and the answer given. |
| Relations | `s05_library.book_edition` |
| Original or copy | original (أصلية) |
| Version | none: one row for one operation id, written once |
| When corrected | Nothing is corrected. A repeated request gets the first answer, also when the record behind it changed since. |
| Sensitivity | restricted by a right of access (مقيّد بحق وصول) |
| If lost | may not be lost once confirmed (لا يجوز فقده بعد التأكيد) |
| If it is down | blocks the task (يمنع المهمة) |
| Kept | **Open** (D210): no period is decided, and rows stay for ever today |
| Deleted | **Open** (D210): no erasure step is designed, and nothing deletes a row today |
| Withdrawn | **Open** (D246, D210): withdrawing consent locks the student's work, and the erasure it should start is not designed |

#### `s05_library.outbox_event`

| | |
|---|---|
| Purpose | Events the module has to tell others about, written with the change they report (D200). It names the book, page or solution that was published. |
| Kind of purpose | operation, quality and audit (تشغيل وجودة وتدقيق) |
| Owner | s05_library |
| Readers | The scheduled delivery job. The receiving module gets the seven fields of the event and asks the owner for the rest. |
| Writers | The module's own code adds a row. The delivery job marks it sent, failed or set aside. |
| Source | The change made in the same transaction. |
| Relations | `s05_library.book_edition` |
| Original or copy | original (أصلية) |
| Version | `contract_version` is the version of the event's form, `record_version` that of the record it names |
| When corrected | An event is not corrected: another change is another event. |
| Sensitivity | private to its owner and to those authorised for a named purpose (خاص بصاحبه وبالمخوّلين لغرض محدد) |
| If lost | may not be lost once confirmed (لا يجوز فقده بعد التأكيد) |
| If it is down | can wait (يقبل الانتظار) |
| Kept | **Open** (D210): no period is decided, and sent events stay for ever today |
| Deleted | **Open** (D210): no erasure step is designed, and nothing deletes a row today |
| Withdrawn | **Open** (D246, D210): withdrawing consent locks the student's work, and the erasure it should start is not designed |

#### `s05_library.processed_event`

| | |
|---|---|
| Purpose | Marks which events this module has handled, so that a repeated delivery has no second effect (D200). |
| Kind of purpose | operation, quality and audit (تشغيل وجودة وتدقيق) |
| Owner | s05_library |
| Readers | The module's own event handlers. |
| Writers | The module's own event handlers, in the transaction of the effect. |
| Source | Events of other modules. |
| Relations | none |
| Original or copy | original (أصلية) |
| Version | none: one row for one event, written once |
| When corrected | Nothing to correct. |
| Sensitivity | private to its owner and to those authorised for a named purpose (خاص بصاحبه وبالمخوّلين لغرض محدد) |
| If lost | may not be lost once confirmed (لا يجوز فقده بعد التأكيد) |
| If it is down | can wait (يقبل الانتظار) |
| Kept | **Open** (D210): no period is decided, and marks stay for ever today |
| Deleted | **Open** (D210): no erasure step is designed, and nothing deletes a row today |
| Withdrawn | **Open** (D246, D210): withdrawing consent locks the student's work, and the erasure it should start is not designed |

#### `s06_content_prep.operation`

| | |
|---|---|
| Purpose | Remembers the answer to each modifying request, so that sending it again changes nothing twice (D200). No route of S06 changes anything yet, so the table is empty. |
| Kind of purpose | operation, quality and audit (تشغيل وجودة وتدقيق) |
| Owner | s06_content_prep |
| Readers | Only the code that repeats an answer to the same actor with the same operation id. No screen shows it. |
| Writers | The module's own code, in the transaction that makes the change. A row is never changed after its request ends. |
| Source | The request itself: a keyed digest of what was asked, and the answer given. |
| Relations | `s06_content_prep.generated_question` |
| Original or copy | original (أصلية) |
| Version | none: one row for one operation id, written once |
| When corrected | Nothing is corrected. A repeated request gets the first answer, also when the record behind it changed since. |
| Sensitivity | restricted by a right of access (مقيّد بحق وصول) |
| If lost | may not be lost once confirmed (لا يجوز فقده بعد التأكيد) |
| If it is down | blocks the task (يمنع المهمة) |
| Kept | **Open** (D210): no period is decided, and rows stay for ever today |
| Deleted | **Open** (D210): no erasure step is designed, and nothing deletes a row today |
| Withdrawn | Nothing to withdraw: it holds nothing about a student. |

#### `s06_content_prep.outbox_event`

| | |
|---|---|
| Purpose | Events the module has to tell others about, written with the change they report (D200). It names the version of a question that waits for S07. |
| Kind of purpose | operation, quality and audit (تشغيل وجودة وتدقيق) |
| Owner | s06_content_prep |
| Readers | The scheduled delivery job. The receiving module gets the seven fields of the event and asks the owner for the rest. |
| Writers | The module's own code adds a row. The delivery job marks it sent, failed or set aside. |
| Source | The change made in the same transaction. |
| Relations | `s06_content_prep.generated_question` |
| Original or copy | original (أصلية) |
| Version | `contract_version` is the version of the event's form, `record_version` that of the record it names |
| When corrected | An event is not corrected: another change is another event. |
| Sensitivity | private to its owner and to those authorised for a named purpose (خاص بصاحبه وبالمخوّلين لغرض محدد) |
| If lost | may not be lost once confirmed (لا يجوز فقده بعد التأكيد) |
| If it is down | can wait (يقبل الانتظار) |
| Kept | **Open** (D210): no period is decided, and sent events stay for ever today |
| Deleted | **Open** (D210): no erasure step is designed, and nothing deletes a row today |
| Withdrawn | Nothing to withdraw: it holds nothing about a student. |

#### `s06_content_prep.processed_event`

| | |
|---|---|
| Purpose | Marks which events this module has handled, so that a repeated delivery has no second effect (D200). |
| Kind of purpose | operation, quality and audit (تشغيل وجودة وتدقيق) |
| Owner | s06_content_prep |
| Readers | The module's own event handlers. |
| Writers | The module's own event handlers, in the transaction of the effect. |
| Source | Events of other modules. |
| Relations | none |
| Original or copy | original (أصلية) |
| Version | none: one row for one event, written once |
| When corrected | Nothing to correct. |
| Sensitivity | private to its owner and to those authorised for a named purpose (خاص بصاحبه وبالمخوّلين لغرض محدد) |
| If lost | may not be lost once confirmed (لا يجوز فقده بعد التأكيد) |
| If it is down | can wait (يقبل الانتظار) |
| Kept | **Open** (D210): no period is decided, and marks stay for ever today |
| Deleted | **Open** (D210): no erasure step is designed, and nothing deletes a row today |
| Withdrawn | **Open** (D246, D210): withdrawing consent locks the student's work, and the erasure it should start is not designed |

#### `s07_quality.question_load`

| | |
|---|---|
| Purpose | Each run of the loader: the digests of its files, what the checker measured on the whole set, and what became of every question. |
| Kind of purpose | operation, quality and audit (تشغيل وجودة وتدقيق) |
| Owner | s07_quality |
| Readers | Staff with question_bank.read. |
| Writers | The loader, run by hand. |
| Source | The generator's and the checker's files given to the loader. |
| Relations | `s06_content_prep.generation_run` |
| Original or copy | original (أصلية) |
| Version | none: one row for one run, written once |
| When corrected | Another run is another row. |
| Sensitivity | restricted by a right of access (مقيّد بحق وصول) |
| If lost | may not be lost once confirmed (لا يجوز فقده بعد التأكيد) |
| If it is down | can wait (يقبل الانتظار) |
| Kept | **Open** (D210): no period is decided |
| Deleted | **Open** (D210): no erasure step is designed, and nothing deletes a row today |
| Withdrawn | Nothing to withdraw: it is the record of what was done. |

#### `s07_quality.question_check`

| | |
|---|---|
| Purpose | The evidence behind a decision: what one run found against one version of a question (D171, D258). The checker's own proofs quote the book, and stay outside. |
| Kind of purpose | operation, quality and audit (تشغيل وجودة وتدقيق) |
| Owner | s07_quality |
| Readers | S07's own code. Nobody is shown this table yet. |
| Writers | The loader adds a row. None is changed. |
| Source | The independent checker's file, and the rules of the loader. |
| Relations | `s07_quality.question_load`, `s06_content_prep.generated_question_version` |
| Original or copy | original (أصلية) |
| Version | `version` is the question's |
| When corrected | A later finding is another row. |
| Sensitivity | restricted by a right of access (مقيّد بحق وصول) |
| If lost | may not be lost once confirmed (لا يجوز فقده بعد التأكيد) |
| If it is down | can wait (يقبل الانتظار) |
| Kept | **Open** (D210): no period is decided |
| Deleted | **Open** (D210): no erasure step is designed, and nothing deletes a row today |
| Withdrawn | Nothing to withdraw: evidence stays. |

#### `s07_quality.operation`

| | |
|---|---|
| Purpose | Remembers the answer to each modifying request, so that sending it again changes nothing twice (D200). The answer to withdrawing a question names it, and the staff account that asked is the actor. |
| Kind of purpose | operation, quality and audit (تشغيل وجودة وتدقيق) |
| Owner | s07_quality |
| Readers | Only the code that repeats an answer to the same actor with the same operation id. No screen shows it. |
| Writers | The module's own code, in the transaction that makes the change. A row is never changed after its request ends. |
| Source | The request itself: a keyed digest of what was asked, and the answer given. |
| Relations | `s07_quality.question_release`, `s01_identity.user` |
| Original or copy | original (أصلية) |
| Version | none: one row for one operation id, written once |
| When corrected | Nothing is corrected. A repeated request gets the first answer, also when the record behind it changed since. |
| Sensitivity | restricted by a right of access (مقيّد بحق وصول) |
| If lost | may not be lost once confirmed (لا يجوز فقده بعد التأكيد) |
| If it is down | blocks the task (يمنع المهمة) |
| Kept | **Open** (D210): no period is decided, and rows stay for ever today |
| Deleted | **Open** (D210): no erasure step is designed, and nothing deletes a row today |
| Withdrawn | Nothing to withdraw: it holds nothing about a student. |

#### `s07_quality.outbox_event`

| | |
|---|---|
| Purpose | Events the module has to tell others about, written with the change they report (D200). It names the question that may be given to students, or no longer may. |
| Kind of purpose | operation, quality and audit (تشغيل وجودة وتدقيق) |
| Owner | s07_quality |
| Readers | The scheduled delivery job. The receiving module gets the seven fields of the event and asks the owner for the rest. |
| Writers | The module's own code adds a row. The delivery job marks it sent, failed or set aside. |
| Source | The change made in the same transaction. |
| Relations | `s07_quality.question_release` |
| Original or copy | original (أصلية) |
| Version | `contract_version` is the version of the event's form, `record_version` that of the record it names |
| When corrected | An event is not corrected: another change is another event. |
| Sensitivity | private to its owner and to those authorised for a named purpose (خاص بصاحبه وبالمخوّلين لغرض محدد) |
| If lost | may not be lost once confirmed (لا يجوز فقده بعد التأكيد) |
| If it is down | can wait (يقبل الانتظار) |
| Kept | **Open** (D210): no period is decided, and sent events stay for ever today |
| Deleted | **Open** (D210): no erasure step is designed, and nothing deletes a row today |
| Withdrawn | Nothing to withdraw: it holds nothing about a student. |

#### `s07_quality.processed_event`

| | |
|---|---|
| Purpose | Marks which events this module has handled, so that a repeated delivery has no second effect (D200). |
| Kind of purpose | operation, quality and audit (تشغيل وجودة وتدقيق) |
| Owner | s07_quality |
| Readers | The module's own event handlers. |
| Writers | The module's own event handlers, in the transaction of the effect. |
| Source | Events of other modules. |
| Relations | none |
| Original or copy | original (أصلية) |
| Version | none: one row for one event, written once |
| When corrected | Nothing to correct. |
| Sensitivity | private to its owner and to those authorised for a named purpose (خاص بصاحبه وبالمخوّلين لغرض محدد) |
| If lost | may not be lost once confirmed (لا يجوز فقده بعد التأكيد) |
| If it is down | can wait (يقبل الانتظار) |
| Kept | **Open** (D210): no period is decided, and marks stay for ever today |
| Deleted | **Open** (D210): no erasure step is designed, and nothing deletes a row today |
| Withdrawn | **Open** (D246, D210): withdrawing consent locks the student's work, and the erasure it should start is not designed |

#### `s08_practice.operation`

| | |
|---|---|
| Purpose | Remembers the answer to each modifying request, so that sending it again changes nothing twice (D200). The answer to opening a hint holds the hint's text. The answer to saving a sheet holds no work, and the answer to anything on a question of the bank names the attempt alone. |
| Kind of purpose | operation, quality and audit (تشغيل وجودة وتدقيق) |
| Owner | s08_practice |
| Readers | Only the code that repeats an answer to the same actor with the same operation id. No screen shows it. |
| Writers | The module's own code, in the transaction that makes the change. A row is never changed after its request ends. |
| Source | The request itself: a keyed digest of what was asked, and the answer given. |
| Relations | `s01_identity.student` |
| Original or copy | original (أصلية) |
| Version | none: one row for one operation id, written once |
| When corrected | Nothing is corrected. A repeated request gets the first answer, also when the record behind it changed since. |
| Sensitivity | private to its owner and to those authorised for a named purpose (خاص بصاحبه وبالمخوّلين لغرض محدد) |
| If lost | may not be lost once confirmed (لا يجوز فقده بعد التأكيد) |
| If it is down | blocks the task (يمنع المهمة) |
| Kept | **Open** (D210): no period is decided, and rows stay for ever today |
| Deleted | **Open** (D210): no erasure step is designed, and nothing deletes a row today |
| Withdrawn | **Open** (D246, D210): withdrawing consent locks the student's work, and the erasure it should start is not designed |

#### `s08_practice.outbox_event`

| | |
|---|---|
| Purpose | Events the module has to tell others about, written with the change they report (D200). It names the sheet, the hints, the opening or the attempt, by id. |
| Kind of purpose | operation, quality and audit (تشغيل وجودة وتدقيق) |
| Owner | s08_practice |
| Readers | The scheduled delivery job. The receiving module gets the seven fields of the event and asks the owner for the rest. |
| Writers | The module's own code adds a row. The delivery job marks it sent, failed or set aside. |
| Source | The change made in the same transaction. |
| Relations | `s01_identity.student` |
| Original or copy | original (أصلية) |
| Version | `contract_version` is the version of the event's form, `record_version` that of the record it names |
| When corrected | An event is not corrected: another change is another event. |
| Sensitivity | private to its owner and to those authorised for a named purpose (خاص بصاحبه وبالمخوّلين لغرض محدد) |
| If lost | may not be lost once confirmed (لا يجوز فقده بعد التأكيد) |
| If it is down | can wait (يقبل الانتظار) |
| Kept | **Open** (D210): no period is decided, and sent events stay for ever today |
| Deleted | **Open** (D210): no erasure step is designed, and nothing deletes a row today |
| Withdrawn | **Open** (D246, D210): withdrawing consent locks the student's work, and the erasure it should start is not designed |

#### `s08_practice.processed_event`

| | |
|---|---|
| Purpose | Marks which events this module has handled, so that a repeated delivery has no second effect (D200). |
| Kind of purpose | operation, quality and audit (تشغيل وجودة وتدقيق) |
| Owner | s08_practice |
| Readers | The module's own event handlers. |
| Writers | The module's own event handlers, in the transaction of the effect. |
| Source | Events of other modules. |
| Relations | none |
| Original or copy | original (أصلية) |
| Version | none: one row for one event, written once |
| When corrected | Nothing to correct. |
| Sensitivity | private to its owner and to those authorised for a named purpose (خاص بصاحبه وبالمخوّلين لغرض محدد) |
| If lost | may not be lost once confirmed (لا يجوز فقده بعد التأكيد) |
| If it is down | can wait (يقبل الانتظار) |
| Kept | **Open** (D210): no period is decided, and marks stay for ever today |
| Deleted | **Open** (D210): no erasure step is designed, and nothing deletes a row today |
| Withdrawn | **Open** (D246, D210): withdrawing consent locks the student's work, and the erasure it should start is not designed |

#### `s09_exams.platform_fault`

| | |
|---|---|
| Purpose | Proven faults of the platform, which stop every running exam clock (D130). |
| Kind of purpose | operation, quality and audit (تشغيل وجودة وتدقيق) |
| Owner | s09_exams |
| Readers | S09's clock. Whoever runs scripts/exam_fault.py. |
| Writers | Whoever proves the fault, through scripts/exam_fault.py. No agent decides it alone (D216). |
| Source | A person who proved it. |
| Relations | none |
| Original or copy | original (أصلية) |
| Version | none, though `ended_at` changes when a fault is closed |
| When corrected | **Open** (D130): how to take back a fault recorded by mistake is not decided |
| Sensitivity | private to its owner and to those authorised for a named purpose (خاص بصاحبه وبالمخوّلين لغرض محدد) |
| If lost | may not be lost once confirmed (لا يجوز فقده بعد التأكيد) |
| If it is down | blocks the task (يمنع المهمة) |
| Kept | **Open** (D210): no period is decided |
| Deleted | **Open** (D210): no erasure step is designed, and nothing deletes a row today |
| Withdrawn | Not tied to consent. |

#### `s09_exams.operation`

| | |
|---|---|
| Purpose | Remembers the answer to each modifying request, so that sending it again changes nothing twice (D200). The answer to a saved choice holds that choice. |
| Kind of purpose | operation, quality and audit (تشغيل وجودة وتدقيق) |
| Owner | s09_exams |
| Readers | Only the code that repeats an answer to the same actor with the same operation id. No screen shows it. |
| Writers | The module's own code, in the transaction that makes the change. A row is never changed after its request ends. |
| Source | The request itself: a keyed digest of what was asked, and the answer given. |
| Relations | `s01_identity.student` |
| Original or copy | original (أصلية) |
| Version | none: one row for one operation id, written once |
| When corrected | Nothing is corrected. A repeated request gets the first answer, also when the record behind it changed since. |
| Sensitivity | private to its owner and to those authorised for a named purpose (خاص بصاحبه وبالمخوّلين لغرض محدد) |
| If lost | may not be lost once confirmed (لا يجوز فقده بعد التأكيد) |
| If it is down | blocks the task (يمنع المهمة) |
| Kept | **Open** (D210): no period is decided, and rows stay for ever today |
| Deleted | **Open** (D210): no erasure step is designed, and nothing deletes a row today |
| Withdrawn | **Open** (D246, D210): withdrawing consent locks the student's work, and the erasure it should start is not designed |

#### `s09_exams.outbox_event`

| | |
|---|---|
| Purpose | Events the module has to tell others about, written with the change they report (D200). It names the attempt or the exam, and never an answer. |
| Kind of purpose | operation, quality and audit (تشغيل وجودة وتدقيق) |
| Owner | s09_exams |
| Readers | The scheduled delivery job. The receiving module gets the seven fields of the event and asks the owner for the rest. |
| Writers | The module's own code adds a row. The delivery job marks it sent, failed or set aside. |
| Source | The change made in the same transaction. |
| Relations | `s01_identity.student` |
| Original or copy | original (أصلية) |
| Version | `contract_version` is the version of the event's form, `record_version` that of the record it names |
| When corrected | An event is not corrected: another change is another event. |
| Sensitivity | private to its owner and to those authorised for a named purpose (خاص بصاحبه وبالمخوّلين لغرض محدد) |
| If lost | may not be lost once confirmed (لا يجوز فقده بعد التأكيد) |
| If it is down | can wait (يقبل الانتظار) |
| Kept | **Open** (D210): no period is decided, and sent events stay for ever today |
| Deleted | **Open** (D210): no erasure step is designed, and nothing deletes a row today |
| Withdrawn | **Open** (D246, D210): withdrawing consent locks the student's work, and the erasure it should start is not designed |

#### `s09_exams.processed_event`

| | |
|---|---|
| Purpose | Marks which events this module has handled, so that a repeated delivery has no second effect (D200). |
| Kind of purpose | operation, quality and audit (تشغيل وجودة وتدقيق) |
| Owner | s09_exams |
| Readers | The module's own event handlers. |
| Writers | The module's own event handlers, in the transaction of the effect. |
| Source | Events of other modules. |
| Relations | none |
| Original or copy | original (أصلية) |
| Version | none: one row for one event, written once |
| When corrected | Nothing to correct. |
| Sensitivity | private to its owner and to those authorised for a named purpose (خاص بصاحبه وبالمخوّلين لغرض محدد) |
| If lost | may not be lost once confirmed (لا يجوز فقده بعد التأكيد) |
| If it is down | can wait (يقبل الانتظار) |
| Kept | **Open** (D210): no period is decided, and marks stay for ever today |
| Deleted | **Open** (D210): no erasure step is designed, and nothing deletes a row today |
| Withdrawn | **Open** (D246, D210): withdrawing consent locks the student's work, and the erasure it should start is not designed |

#### `s11_progress.operation`

| | |
|---|---|
| Purpose | Remembers the answer to each modifying request, so that sending it again changes nothing twice (D200). The answer to saving a note holds the note and the card, and the answer to a change of the plan holds the task or the times. |
| Kind of purpose | operation, quality and audit (تشغيل وجودة وتدقيق) |
| Owner | s11_progress |
| Readers | Only the code that repeats an answer to the same actor with the same operation id. No screen shows it. |
| Writers | The module's own code, in the transaction that makes the change. A row is never changed after its request ends. |
| Source | The request itself: a keyed digest of what was asked, and the answer given. |
| Relations | `s01_identity.student` |
| Original or copy | original (أصلية) |
| Version | none: one row for one operation id, written once |
| When corrected | Nothing is corrected. A repeated request gets the first answer, also when the record behind it changed since. |
| Sensitivity | private to its owner and to those authorised for a named purpose (خاص بصاحبه وبالمخوّلين لغرض محدد) |
| If lost | may not be lost once confirmed (لا يجوز فقده بعد التأكيد) |
| If it is down | blocks the task (يمنع المهمة) |
| Kept | **Open** (D210): no period is decided, and rows stay for ever today |
| Deleted | **Open** (D210): no erasure step is designed, and nothing deletes a row today |
| Withdrawn | **Open** (D246, D210): withdrawing consent locks the student's work, and the erasure it should start is not designed |

#### `s11_progress.outbox_event`

| | |
|---|---|
| Purpose | Events the module has to tell others about, written with the change they report (D200). It names the attempt, the card, the task, the plan or, for saved times, the student, by id. |
| Kind of purpose | operation, quality and audit (تشغيل وجودة وتدقيق) |
| Owner | s11_progress |
| Readers | The scheduled delivery job. The receiving module gets the seven fields of the event and asks the owner for the rest. |
| Writers | The module's own code adds a row. The delivery job marks it sent, failed or set aside. |
| Source | The change made in the same transaction. |
| Relations | `s01_identity.student` |
| Original or copy | original (أصلية) |
| Version | `contract_version` is the version of the event's form, `record_version` that of the record it names |
| When corrected | An event is not corrected: another change is another event. |
| Sensitivity | private to its owner and to those authorised for a named purpose (خاص بصاحبه وبالمخوّلين لغرض محدد) |
| If lost | may not be lost once confirmed (لا يجوز فقده بعد التأكيد) |
| If it is down | can wait (يقبل الانتظار) |
| Kept | **Open** (D210): no period is decided, and sent events stay for ever today |
| Deleted | **Open** (D210): no erasure step is designed, and nothing deletes a row today |
| Withdrawn | **Open** (D246, D210): withdrawing consent locks the student's work, and the erasure it should start is not designed |

#### `s11_progress.processed_event`

| | |
|---|---|
| Purpose | Marks which events this module has handled, so that a repeated delivery has no second effect (D200). |
| Kind of purpose | operation, quality and audit (تشغيل وجودة وتدقيق) |
| Owner | s11_progress |
| Readers | The module's own event handlers. |
| Writers | The module's own event handlers, in the transaction of the effect. |
| Source | Events of other modules. |
| Relations | none |
| Original or copy | original (أصلية) |
| Version | none: one row for one event, written once |
| When corrected | Nothing to correct. |
| Sensitivity | private to its owner and to those authorised for a named purpose (خاص بصاحبه وبالمخوّلين لغرض محدد) |
| If lost | may not be lost once confirmed (لا يجوز فقده بعد التأكيد) |
| If it is down | can wait (يقبل الانتظار) |
| Kept | **Open** (D210): no period is decided, and marks stay for ever today |
| Deleted | **Open** (D210): no erasure step is designed, and nothing deletes a row today |
| Withdrawn | **Open** (D246, D210): withdrawing consent locks the student's work, and the erasure it should start is not designed |

#### `s10_assistant.operation`

| | |
|---|---|
| Purpose | Remembers the answer to each modifying request, so that sending it again changes nothing twice (D200). Its answers hold ids and yes or no, and never a word of the student's or the assistant's. |
| Kind of purpose | operation, quality and audit (تشغيل وجودة وتدقيق) |
| Owner | s10_assistant |
| Readers | Only the code that repeats an answer to the same actor with the same operation id. No screen shows it. |
| Writers | The module's own code, in the transaction that makes the change. A row is never changed after its request ends. |
| Source | The request itself: a keyed digest of what was asked, and the answer given. |
| Relations | `s01_identity.student` |
| Original or copy | original (أصلية) |
| Version | none: one row for one operation id, written once |
| When corrected | Nothing is corrected. A repeated request gets the first answer, also when the record behind it changed since. |
| Sensitivity | private to its owner and to those authorised for a named purpose (خاص بصاحبه وبالمخوّلين لغرض محدد) |
| If lost | may not be lost once confirmed (لا يجوز فقده بعد التأكيد) |
| If it is down | blocks the task (يمنع المهمة) |
| Kept | **Open** (D210): no period is decided, and rows stay for ever today |
| Deleted | **Open** (D210): no erasure step is designed, and nothing deletes a row today |
| Withdrawn | **Open** (D246, D210): withdrawing consent closes the assistant, and the erasure it should start is not designed. The student can still delete |

#### `s10_assistant.outbox_event`

| | |
|---|---|
| Purpose | Events the module has to tell others about, written with the change they report (D200). It names the conversation, the message, the kept question or the student, by id. |
| Kind of purpose | operation, quality and audit (تشغيل وجودة وتدقيق) |
| Owner | s10_assistant |
| Readers | The scheduled delivery job. The receiving module gets the seven fields of the event and asks the owner for the rest. |
| Writers | The module's own code adds a row. The delivery job marks it sent, failed or set aside. |
| Source | The change made in the same transaction. |
| Relations | `s01_identity.student` |
| Original or copy | original (أصلية) |
| Version | `contract_version` is the version of the event's form, `record_version` that of the record it names |
| When corrected | An event is not corrected: another change is another event. |
| Sensitivity | private to its owner and to those authorised for a named purpose (خاص بصاحبه وبالمخوّلين لغرض محدد) |
| If lost | may not be lost once confirmed (لا يجوز فقده بعد التأكيد) |
| If it is down | can wait (يقبل الانتظار) |
| Kept | **Open** (D210): no period is decided, and sent events stay for ever today |
| Deleted | **Open** (D210): no erasure step is designed, and nothing deletes a row today |
| Withdrawn | **Open** (D246, D210): withdrawing consent closes the assistant, and the erasure it should start is not designed. The student can still delete |

#### `s10_assistant.processed_event`

| | |
|---|---|
| Purpose | Marks which events this module has handled, so that a repeated delivery has no second effect (D200). |
| Kind of purpose | operation, quality and audit (تشغيل وجودة وتدقيق) |
| Owner | s10_assistant |
| Readers | The module's own event handlers. |
| Writers | The module's own event handlers, in the transaction of the effect. |
| Source | Events of other modules. |
| Relations | none |
| Original or copy | original (أصلية) |
| Version | none: one row for one event, written once |
| When corrected | Nothing to correct. |
| Sensitivity | private to its owner and to those authorised for a named purpose (خاص بصاحبه وبالمخوّلين لغرض محدد) |
| If lost | may not be lost once confirmed (لا يجوز فقده بعد التأكيد) |
| If it is down | can wait (يقبل الانتظار) |
| Kept | **Open** (D210): no period is decided, and marks stay for ever today |
| Deleted | **Open** (D210): no erasure step is designed, and nothing deletes a row today |
| Withdrawn | **Open** (D246, D210): withdrawing consent closes the assistant, and the erasure it should start is not designed. The student can still delete |

#### `s12_agent_ops.model_call`

| | |
|---|---|
| Purpose | One call to a model: its task, model, time, tokens, cost and how it ended, for the ceilings of D245 and the tracking of D200. Never what was asked or answered. Other uses: Measuring the cost of a student's month (D195). |
| Kind of purpose | operation, quality and audit (تشغيل وجودة وتدقيق) |
| Owner | s12_agent_ops |
| Readers | S12's own limits. No screen shows it yet. |
| Writers | S12, before the call and once after it. |
| Source | The program, and the token counts the provider gives. |
| Relations | `s01_identity.student`, `s10_assistant.message` |
| Original or copy | original (أصلية) |
| Version | none: written when it starts and when it ends |
| When corrected | Nothing to correct. A cost the provider never told stays the estimate. |
| Sensitivity | private to its owner and to those authorised for a named purpose (خاص بصاحبه وبالمخوّلين لغرض محدد) |
| If lost | may not be lost once confirmed (لا يجوز فقده بعد التأكيد) |
| If it is down | blocks the task (يمنع المهمة) |
| Kept | **Open** (D210): no period is decided |
| Deleted | **Open** (D210): no erasure step is designed. Deleting a conversation leaves its calls, which hold no words |
| Withdrawn | **Open** (D246, D210): the calls stay, with the student's id |

#### `s12_agent_ops.task_control`

| | |
|---|---|
| Purpose | The owners' stop for a task, with who set it, when and why (D164). |
| Kind of purpose | operation, quality and audit (تشغيل وجودة وتدقيق) |
| Owner | s12_agent_ops |
| Readers | S12, before every call. |
| Writers | An owner, with scripts/assistant_switch.py. There is no screen yet. |
| Source | Typed by the owner. |
| Relations | `s01_identity.user` |
| Original or copy | original (أصلية) |
| Version | `version` |
| When corrected | Overwritten in place. The event of each change stays. |
| Sensitivity | private to its owner and to those authorised for a named purpose (خاص بصاحبه وبالمخوّلين لغرض محدد) |
| If lost | may not be lost once confirmed (لا يجوز فقده بعد التأكيد) |
| If it is down | blocks the task (يمنع المهمة) |
| Kept | As long as the task exists |
| Deleted | **Open** (D210): no step is designed |
| Withdrawn | not a student's data |

#### `s12_agent_ops.operation`

| | |
|---|---|
| Purpose | Remembers the answer to each modifying request, so that sending it again changes nothing twice (D200). Empty today: no request of a student or of staff changes S12. |
| Kind of purpose | operation, quality and audit (تشغيل وجودة وتدقيق) |
| Owner | s12_agent_ops |
| Readers | Only the code that repeats an answer to the same actor with the same operation id. No screen shows it. |
| Writers | The module's own code, in the transaction that makes the change. A row is never changed after its request ends. |
| Source | The request itself: a keyed digest of what was asked, and the answer given. |
| Relations | `s01_identity.student` |
| Original or copy | original (أصلية) |
| Version | none: one row for one operation id, written once |
| When corrected | Nothing is corrected. A repeated request gets the first answer, also when the record behind it changed since. |
| Sensitivity | private to its owner and to those authorised for a named purpose (خاص بصاحبه وبالمخوّلين لغرض محدد) |
| If lost | may not be lost once confirmed (لا يجوز فقده بعد التأكيد) |
| If it is down | blocks the task (يمنع المهمة) |
| Kept | **Open** (D210): no period is decided, and rows stay for ever today |
| Deleted | **Open** (D210): no erasure step is designed, and nothing deletes a row today |
| Withdrawn | **Open** (D246, D210): the events stay, and name no student |

#### `s12_agent_ops.outbox_event`

| | |
|---|---|
| Purpose | Events the module has to tell others about, written with the change they report (D200). It names the call or the task, by id. |
| Kind of purpose | operation, quality and audit (تشغيل وجودة وتدقيق) |
| Owner | s12_agent_ops |
| Readers | The scheduled delivery job. The receiving module gets the seven fields of the event and asks the owner for the rest. |
| Writers | The module's own code adds a row. The delivery job marks it sent, failed or set aside. |
| Source | The change made in the same transaction. |
| Relations | `s01_identity.student` |
| Original or copy | original (أصلية) |
| Version | `contract_version` is the version of the event's form, `record_version` that of the record it names |
| When corrected | An event is not corrected: another change is another event. |
| Sensitivity | private to its owner and to those authorised for a named purpose (خاص بصاحبه وبالمخوّلين لغرض محدد) |
| If lost | may not be lost once confirmed (لا يجوز فقده بعد التأكيد) |
| If it is down | can wait (يقبل الانتظار) |
| Kept | **Open** (D210): no period is decided, and sent events stay for ever today |
| Deleted | **Open** (D210): no erasure step is designed, and nothing deletes a row today |
| Withdrawn | **Open** (D246, D210): the events stay, and name no student |

#### `s12_agent_ops.processed_event`

| | |
|---|---|
| Purpose | Marks which events this module has handled, so that a repeated delivery has no second effect (D200). |
| Kind of purpose | operation, quality and audit (تشغيل وجودة وتدقيق) |
| Owner | s12_agent_ops |
| Readers | The module's own event handlers. |
| Writers | The module's own event handlers, in the transaction of the effect. |
| Source | Events of other modules. |
| Relations | none |
| Original or copy | original (أصلية) |
| Version | none: one row for one event, written once |
| When corrected | Nothing to correct. |
| Sensitivity | private to its owner and to those authorised for a named purpose (خاص بصاحبه وبالمخوّلين لغرض محدد) |
| If lost | may not be lost once confirmed (لا يجوز فقده بعد التأكيد) |
| If it is down | can wait (يقبل الانتظار) |
| Kept | **Open** (D210): no period is decided, and marks stay for ever today |
| Deleted | **Open** (D210): no erasure step is designed, and nothing deletes a row today |
| Withdrawn | **Open** (D246, D210): the events stay, and name no student |

#### `s16_admin.daily_figure`

| | |
|---|---|
| Purpose | One figure of one day, for everyone or for a grade: how many, out of how many, and how many different students are behind it (D178). |
| Kind of purpose | operation, quality and audit (تشغيل وجودة وتدقيق) |
| Owner | s16_admin |
| Readers | Nobody yet. The analytics pages of the administration are to read it. |
| Writers | The scheduled count. |
| Source | Counted from S01 and S08 by their own services, real students alone. It names no student. |
| Relations | none |
| Original or copy | original (أصلية) |
| Version | `definition_version` |
| When corrected | Counting a day again replaces its rows. |
| Sensitivity | restricted by a right of access (مقيّد بحق وصول) |
| If lost | may not be lost once confirmed (لا يجوز فقده بعد التأكيد) |
| If it is down | allows a substitute (يسمح ببديل) |
| Kept | **Open** (D210): no period is decided |
| Deleted | **Open** (D210): nothing deletes a row today |
| Withdrawn | none: no row leads to a student. A figure of very few students is for the page to hide |

#### `s16_admin.admin_action`

| | |
|---|---|
| Purpose | What was done through the administration, and what was tried without the permission: who, what, on what, why, when and from which browser (D150, D165, D208). |
| Kind of purpose | operation, quality and audit (تشغيل وجودة وتدقيق) |
| Owner | s16_admin |
| Readers | Staff with admin_action.read. |
| Writers | Each module, through this one's own function, in the transaction of the change it reports. |
| Source | The action itself, and the reason its author typed. |
| Relations | `s01_identity.user`, `s01_identity.student`, `s01_identity.recovery_request`, `s03_finance.code_batch`, `s06_content_prep.generated_question` |
| Original or copy | original (أصلية) |
| Version | none: a row is written once |
| When corrected | Nothing is corrected: the database refuses to change or delete a row. Another action is another row. |
| Sensitivity | private to its owner and to those authorised for a named purpose (خاص بصاحبه وبالمخوّلين لغرض محدد) |
| If lost | may not be lost once confirmed (لا يجوز فقده بعد التأكيد) |
| If it is down | blocks the task (يمنع المهمة) |
| Kept | **Open** (D210): no period is decided, and rows stay for ever today |
| Deleted | **Open** (D210): the rows hold ids and a typed reason, no names. What an erasure leaves of them is not decided |
| Withdrawn | **Open** (D246, D210): withdrawing consent leaves the record of what staff did |

### Operation: stores outside the module tables

#### `redis.sessions`

| | |
|---|---|
| Purpose | Who is signed in and from which browser, with the page protection tokens (D160). |
| Kind of purpose | account, school and permissions (حساب ومدرسة وصلاحيات) |
| Where | Redis, database SESSION_REDIS_DB |
| Owner | s01_identity |
| Readers | The sign-in library. The student sees a list of their own sessions. |
| Writers | The sign-in library. |
| Source | A sign-in: the network address, the browser's own description and the times. |
| Relations | `s01_identity.user`, `s01_identity.student_device` |
| Original or copy | original (أصلية) |
| Version | none. A session carries the login row's token_version |
| When corrected | Signing in again. |
| Sensitivity | highly restricted, by special authorisation (شديد التقييد بتفويض خاص) |
| If lost | can be rebuilt (يمكن إعادة بنائه). From: The person signing in again |
| If it is down | blocks the task (يمنع المهمة) |
| Kept | **Open** (D202): what Redis holds and for how long is not decided. Today a session ends after SESSION_TIMEOUT_MINUTES without use, 30 by default |
| Deleted | Expires by itself. A person ends their own sessions (D160). |
| Withdrawn | Changing the password or the address ends the account's sessions. |

#### `redis.counters`

| | |
|---|---|
| Purpose | Counts of failed sign-ins and of requests, by network address and by account, to slow down guessing and copying. |
| Kind of purpose | operation, quality and audit (تشغيل وجودة وتدقيق) |
| Where | Redis, database RATE_LIMITER_REDIS_DB |
| Owner | s01_identity |
| Readers | The sign-in library and the request limiter. |
| Writers | The sign-in library and the request limiter. |
| Source | Requests as they arrive. |
| Relations | none |
| Original or copy | original (أصلية) |
| Version | none: a count that starts again |
| When corrected | scripts/unlock_account.py clears an account's count. |
| Sensitivity | private to its owner and to those authorised for a named purpose (خاص بصاحبه وبالمخوّلين لغرض محدد) |
| If lost | **Open** (D209): it cannot be rebuilt, and 28.2 does not say whether losing it is allowed |
| If it is down | blocks the task (يمنع المهمة) |
| Kept | **Open** (D202): what Redis holds and for how long is not decided. Today a count ends with its window |
| Deleted | Expires by itself. |
| Withdrawn | Not tied to consent. |

#### `redis.queue`

| | |
|---|---|
| Purpose | Work waiting for the worker: emails to send and the scheduled jobs. Results and retries wait here too. |
| Kind of purpose | operation, quality and audit (تشغيل وجودة وتدقيق) |
| Where | Redis, database TASKIQ_REDIS_DB |
| Owner | **Open** (D208): it belongs to the shared code, and no module is named as its owner |
| Readers | The worker. An email waits sealed, so the queue alone does not show it. |
| Writers | The API and the scheduler. |
| Source | The request that needs an email, or the clock. |
| Relations | none |
| Original or copy | original (أصلية) |
| Version | none |
| When corrected | Nothing to correct. |
| Sensitivity | highly restricted, by special authorisation (شديد التقييد بتفويض خاص) |
| If lost | can be rebuilt (يمكن إعادة بنائه). From: Scheduled jobs come again from the clock and events from the outbox tables. A lost email has to be asked for again |
| If it is down | can wait (يقبل الانتظار) |
| Kept | **Open** (D202): what Redis holds and for how long is not decided. Today a result stays one hour |
| Deleted | Deleted by hand or by its own expiry. Nothing follows it. |
| Withdrawn | Not tied to consent. |

#### `redis.cache`

| | |
|---|---|
| Purpose | A place for copies of answers. No route of any module uses it today, so it is empty. |
| Kind of purpose | operation, quality and audit (تشغيل وجودة وتدقيق) |
| Where | Redis, database CACHE_REDIS_DB |
| Owner | **Open** (D208): it belongs to the shared code, and no module is named as its owner |
| Readers | Nobody today. |
| Writers | Nobody today. |
| Source | Whatever a route will copy into it. |
| Relations | none |
| Original or copy | a copy that can be rebuilt (قابلة لإعادة البناء) |
| Version | none |
| When corrected | Copies have to be dropped when their original changes (D208). |
| Sensitivity | private to its owner and to those authorised for a named purpose (خاص بصاحبه وبالمخوّلين لغرض محدد) |
| If lost | can be rebuilt (يمكن إعادة بنائه). From: The table the copy was made from |
| If it is down | allows a substitute (يسمح ببديل) |
| Kept | **Open** (D202): what Redis holds and for how long is not decided |
| Deleted | Deleted by hand or by its own expiry. Nothing follows it. |
| Withdrawn | **Open** (D202): how a withdrawn record leaves the copies is not decided |

#### `logs`

| | |
|---|---|
| Purpose | What the program did and what failed, with refused sign-ins. |
| Kind of purpose | operation, quality and audit (تشغيل وجودة وتدقيق) |
| Where | The console of each process, and LOG_FILE_PATH when LOG_FILE_ENABLED is on, which is off by default |
| Owner | **Open** (D208): it belongs to the shared code, and no module is named as its owner |
| Readers | Whoever runs the server. |
| Writers | The program. |
| Source | The program as it runs. A refused sign-in is written with its network address, its browser and the username, when an account has it. |
| Relations | none |
| Original or copy | original (أصلية) |
| Version | none |
| When corrected | Never corrected. |
| Sensitivity | private to its owner and to those authorised for a named purpose (خاص بصاحبه وبالمخوّلين لغرض محدد) |
| If lost | **Open** (D209): it cannot be rebuilt, and 28.2 does not say whether losing it is allowed |
| If it is down | can wait (يقبل الانتظار) |
| Kept | **Open** (D210): a log file turns over after LOG_FILE_BACKUP_COUNT files. How long the console's output is kept depends on the server |
| Deleted | **Open** (D210): no step takes one person's lines out |
| Withdrawn | **Open** (D210): no step takes one person's lines out |

#### `browser.cookies`

| | |
|---|---|
| Purpose | Recognises the browser as a registered device and keeps the person signed in (D160), and tells that it signed in to an account before, so that nobody else's wrong passwords lock it (D282). |
| Kind of purpose | account, school and permissions (حساب ومدرسة وصلاحيات) |
| Where | The student's browser: browser_id, known_here, the session cookie and the page protection cookie |
| Owner | s01_identity |
| Readers | The API. Scripts of the page read only the protection cookie. |
| Writers | The API, at sign-in. |
| Source | Random values made by the API. |
| Relations | `redis.sessions`, `s01_identity.student_device` |
| Original or copy | original (أصلية) |
| Version | none |
| When corrected | Signing in again. |
| Sensitivity | private to its owner and to those authorised for a named purpose (خاص بصاحبه وبالمخوّلين لغرض محدد) |
| If lost | can be rebuilt (يمكن إعادة بنائه). From: The person signing in again, and registering the device again |
| If it is down | blocks the task (يمنع المهمة) |
| Kept | **Open** (D210): browser_id and known_here stay 400 days from the last sign-in, a value of the code that no document gives |
| Deleted | The person clears their browser. Signing out ends the session. |
| Withdrawn | Not tied to consent. |

#### `server.secrets`

| | |
|---|---|
| Purpose | The keys the program signs and seals with, and the passwords of its own services. |
| Kind of purpose | operation, quality and audit (تشغيل وجودة وتدقيق) |
| Where | .env on the server, SECRET_KEY above all |
| Owner | **Open** (D208): it belongs to the shared code, and no module is named as its owner |
| Readers | The program, and whoever runs the server. |
| Writers | Whoever runs the server. |
| Source | Made at random by whoever sets up the server. |
| Relations | none |
| Original or copy | original (أصلية) |
| Version | none |
| When corrected | A new key. Consent links, recovery codes, sessions and stored operation ids made with the old one stop working. |
| Sensitivity | highly restricted, by special authorisation (شديد التقييد بتفويض خاص) |
| If lost | may not be lost once confirmed (لا يجوز فقده بعد التأكيد) |
| If it is down | blocks the task (يمنع المهمة) |
| Kept | For as long as the server uses them. Restoring keys is left to authorised people (D217). |
| Deleted | **Open** (D217): how an old key is retired is not designed |
| Withdrawn | A key that leaked is replaced. |

#### `public.alembic_version`

| | |
|---|---|
| Purpose | Which migration the database is at. |
| Kind of purpose | operation, quality and audit (تشغيل وجودة وتدقيق) |
| Where | PostgreSQL, the one table outside the module schemas |
| Owner | **Open** (D208): it belongs to the shared code, and no module is named as its owner |
| Readers | The migrations and the readiness check. |
| Writers | The migrations. |
| Source | backend/migrations. |
| Relations | none |
| Original or copy | original (أصلية) |
| Version | none: it is itself the version of the tables |
| When corrected | Another migration. |
| Sensitivity | private to its owner and to those authorised for a named purpose (خاص بصاحبه وبالمخوّلين لغرض محدد) |
| If lost | can be rebuilt (يمكن إعادة بنائه). From: backend/migrations and the tables as they are |
| If it is down | blocks the task (يمنع المهمة) |
| Kept | For as long as the database exists. |
| Deleted | Goes with the database. |
| Withdrawn | Not tied to consent. |

## Named in the documents, with no table yet

| Kind of information | Module that will own it | Decisions |
|---|---|---|
| Schools, sections, invitations and seats | `s02_schools` | D153, D154, D155, D156 |
| Offers, prices and coupons | `s03_finance` | D197, D245 |
| Orders, payments and receipts | `s03_finance` | D175, D197, D207 |
| Invoices, refunds and the monthly closing | `s03_finance` | D198, D199, D247 |
| Costs of each task and each student | `s03_finance` | D195, D245 |
| Extra credit a student buys | `s04_entitlements` | D196 |
| The student's notes and highlights in the book | `s05_library` | D51 |
| The knowledge graph of the curriculum | `s06_content_prep` | D86, D183 |
| The tracking card of every question and activity | `s06_content_prep` | D170 |
| The bank of common misconceptions | `s06_content_prep` | D83 |
| Teachers' banks and their contracts | `s06_content_prep` | D06, D243 |
| Subject characters, their voices and their versions | `s06_content_prep` | D182 |
| Drawing and motion templates, and the timing of explanations | `s06_content_prep` | D184, D185 |
| Approved recorded answers and explanations | `s06_content_prep` | D186 |
| A teacher's or a specialist's review, and corrected keys | `s07_quality` | D43, D171, D244 |
| Photos of a student's solution, and its correction | `s08_practice` | D26, D111, D235 |
| Conversations with the assistant | `s10_assistant` | D136, D213, D246 |
| The plan's periodic reviews, and the permission to move flexible tasks without asking | `s11_progress` | D141, D143, D145 |
| The learning summary kept when a student stops | `s11_progress` | D211 |
| Progress at school and outside it, as the student reports it | `s11_progress` | D87 |
| Agents' tasks, attempts, limits and spending | `s12_agent_ops` | D165, D167 |
| Tickets and the evidence of a dispute | `s13_support` | D38, D173 |
| Messages, their delivery, and each student's choices | `s14_messaging` | D147, D174 |
| Campaigns, posts and their results | `s15_marketing` | D168, D191 |
| Approval requests, and who approved what | `s16_admin` | D164, D165 |
| Leak reports and warnings | `s16_admin` | D161, D162 |
| The record of changes: before, after, when, why, and by whose authority | `s16_admin` | D208 |
| Erasure requests and what became of each copy | `s16_admin` | D210 |
| Backups, and what each one holds | `s16_admin` | D217 |
