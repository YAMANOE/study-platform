# Recognising a verse or a hadith by digests

Status: built, 2027-01-01. The wording of a verse, a hadith or an athar is never typed (D258): page records hold a placeholder, and a generated question that quotes one is held without its text. `s07_quality/protected_wording.py` recognises the quotation from one-way digests. **It is the one check of every loader:** book pages, solutions, hints, generated questions and exams. Another loader calls `typed_in(value, wording, of)` of `s05_library/typed_scripture.py`, which looks at every string of any value.

**A pass is not proof.** No program sees two words of a verse in a row, or a hadith told again in other words or without its quotation marks. Pages of religious and Arabic books need a reading by eye. Every loader prints this.

| What | Where | Covers | Words in a row |
|---|---|---|---|
| The whole Quran | `s10_assistant/quran_windows.bin`, in the repository | made from a public text by `backend/scripts/scripture_digests.py` | 4 |
| `quran_runs3.bin`, `hadith_runs3.bin`, `athar_runs3.bin` | outside the repository | the passages the books quote, from page records of before the placeholders | 3 |
| `quran_all_runs3.bin` | outside the repository | the whole Quran | 3 |
| `hadith_layer_runs3.bin`, `hadith_layer_windows4.bin` | outside the repository | hadiths and athars of pages read since, from the PDF's own text layer, which loses letters | 3 and 4 |
| `page_words.bin` | outside the repository | the verses and hadiths printed on each page of a book | 1 and 2, of that page only |
| `glossary_words.bin` | outside the repository | the words of a page's verses that its glossary prints again in ordinary type | the whole entry: two words, or one whatever is joined to it, of that page only |
| `verse_only_words.bin` | outside the repository | content words of a page's verses and hadiths that the book's own prose of that lesson never uses | 1, with any ending, of that page only |

A digest is BLAKE2b, 5 bytes, over the words joined by one space. A file is its digests sorted and joined, nothing else. Runs of 3 use `protected_wording._words` (no marks, no alif, no joined «و» or «ف»); runs of 4 use `s10_assistant/arabic.letters`. Changing either function means making its files again.

**How a text is read first.** `s10_assistant/arabic.readings` turns presentation forms, Persian and other look-alike letters into the plain ones, and reads a text with invisible characters twice: without them, and with a space for each. Words are what stands between spaces, punctuation or digits. An honorific in words («صلى الله عليه وسلم» and its like) is taken out and the text is read once more without it.

**A run but for a letter or a word.** One letter joined to the front of a word (ب ك ل و ف س), or one other word between two words of the run, is a *near* hit. It is asked for where scripture is printed: the pages of `LIBRARY_SCRIPTURE_BOOKS` and the questions of Islamic education, Arabic and the history of Jordan. In other books ordinary prose makes more than a hundred of them by chance. On a page a near hit stops the load until it is cleared; a question is held until its checker clears it. The loader refuses a question with such characters (`shape`): no honest file needs them.

**Why the books' digests are not committed.** They come from licensed pages, and short overlapping runs are not a secret: whoever guesses three words can try the next one, word by word. They hide the text from view and no more. The Quran's text is public, so its file gives nothing away.

**What only the page tells.** `page_words.bin` holds digests of stemmed words salted with the page (`AR11_SE1/p012`). For hadiths nobody ever typed they come from the PDF's text layer, which loses letters. A question is compared with every page it cites and every page of its lesson, all its fields together. A piece is two words or more in a row, or one word that is a whole option or stands in quotation marks.

| The question shares | Then |
|---|---|
| one piece or two, each of one or two words; or one word of `verse_only_words.bin`, anywhere in a sentence, whatever is joined to it | it is held, until a checker who saw this version writes `"text_contains_verse_or_hadith_wording": false` |
| one run of three words of the other files, from the end of one field to the start of another | the same, and the checker also names both fields: `"wording_cleared_in": ["stem", "hint 1"]` |
| four words in a row, or two different runs, across fields | it is the passage cut up. No file clears it |
| three words in a row; or two pieces that meet again, the end of one with the start of the other; or three different pieces | it is the passage. It is held without its text, and no file clears it |
| one word of `glossary_words.bin`, anywhere in a sentence | the same: a glossary's word is the verse's word, and is shown by its picture |

A run from the other files inside one field is the wording too, and a checker's file does not clear it.

**A run that is ordinary after all.** Three common words, or a name, can match by chance. Somebody who did not write the text looks at it on the page, and adds one line of JSON to `cleared.jsonl` beside the digests:

```
{"id": "TEST_SE1/p010/p2", "runs": ["b1c1e512e2"], "reason": "a place name in the writer's own sentence", "by": "reader lead", "judged_on": "page picture"}
```

`id` is the element, the question of a solution or hints, or the generated question; `runs` are the digests the loader named. The run then passes in that one place and nowhere else, and another run there is found as before. Four words of the Quran in a row and the script of the Quran are never cleared. A line without a reason or a name, or that does not say it was judged on the page picture, stops every load: the words of the record alone do not tell what the page quotes.

The fields are `stem`, `passage`, `figure` (everything written in the drawing's file), `solution 1`…, `hint 1`, `hint 2`, `option a`…, `reason a`…, `skill` and `difficulty`. The generator's and the checker's own sentences (`repair`, `status`, `verdict`) are compared too: one that quotes is dropped, and the question is not held for it.

**A question students already have** is compared again by every load that names it, with the digests of that load. What is found takes it from them at once, with or without a checker's file. Found for certain, its text goes too; only suspected (`wording_suspected`), the text stays until a checker answers. What a checker cleared in a version is kept as digests, and is not asked again.

Making them: the tools that read the books write them (`verse_rule.py finish` after each page, `scripture_digests_from_records.py` for the old records), beside the books.

Using them:

```
uv run python -m src.modules.s07_quality.load_questions --generated DIR --checked DIR --ledger FILE --scripture-digests DIR
```

A missing or damaged file stops the load, and a set of Arabic or Islamic education is refused without the option. Other subjects are then compared with the Quran only, and the report says 0 digests. `--page-records` also compares with records that still hold marked wording: `[QURAN]`, `[HADITH]`, `[ATHAR]`, and the first Arabic records' `قرآن:`, `حديث:`, `أثر:`. `[CONTAINS]` marks prose and is not compared.

**Page records, solutions and hints.** `s05_library.load` refuses the whole load when one of them holds typed wording, names the ids and never the words, and has no switch for it. It looks at the titles of a page as well, at what an element says from one field or segment to the next and from cell to cell along a table and down it, at words between ﴿ ﴾, after the name of the Prophet, and beside a reader's mark. «التربية الإسلامية», «اللغة العربية» and «تاريخ الأردن» are refused without `--scripture-digests`. The same check alone:

```
uv run python -m src.modules.s05_library.typed_scripture --records DIR [--solutions FILE] [--hints FILE] --scripture-digests DIR --out scripture-check.json
```

**Read again by another.** The books of `LIBRARY_SCRIPTURE_BOOKS` (a setting: `IS11_SE1,AR11_SE1,JH11_SE1`) load only when `reread.json` lies beside the folder of records:

```
{"read_by": "…", "reread_by": "…", "looked_at": "page picture", "files": {"IS11_SE1-p010.json": "sha256…"}}
```

It names every record of theirs in the set, with its hash as it is now, and two different readers. A record mended after that is read again. `--out` of the command above writes the hashes.

A machine without the digests, such as the owner's Mac, loads with `--scripture-check scripture-check.json`: the hashes of the files that passed. A file that changed since, or was not there, stops the load. Whoever can write that file can write a false one: it travels in the package with its checksums.

**What it does not find.** A run that goes from one element of a page to the next; a run without a letter that the source joins to a word, or with two other words inside it. One or two words on a page `page_words.bin` does not cover; one word inside a plain sentence, unless a glossary entry gives it in ordinary type; a hadith of the text layer whose letters are lost; three words of a verse no book of ours quotes; a word cut in two across fields or written letter by letter; a passage laid out one word a field; a hadith no book of ours quotes; a quotation with a word changed inside every run. The checker reads for these. Three common words can also match by chance: the question is then held, not lost.
