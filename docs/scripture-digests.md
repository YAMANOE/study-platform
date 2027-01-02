# Recognising a verse or a hadith by digests

Status: built, 2027-01-01. The wording of a verse, a hadith or an athar is never typed (D258): page records hold a placeholder, and a generated question that quotes one is held without its text. `s07_quality/protected_wording.py` recognises the quotation from one-way digests.

| What | Where | Covers | Words in a row |
|---|---|---|---|
| The whole Quran | `s10_assistant/quran_windows.bin`, in the repository | made from a public text by `backend/scripts/scripture_digests.py` | 4 |
| `quran_runs3.bin`, `hadith_runs3.bin`, `athar_runs3.bin` | outside the repository | the passages the books quote, from page records of before the placeholders | 3 |
| `hadith_layer_windows4.bin` | outside the repository | hadiths of pages read since, from the PDF's own text layer, which loses letters | 4 |
| `page_words.bin` | outside the repository | the verses and hadiths printed on each page of a book | 1 and 2, of that page only |
| `glossary_words.bin` | outside the repository | the words of a page's verses that its glossary prints again in ordinary type | the whole entry, one or two, of that page only |
| `verse_only_words.bin` | outside the repository | content words of a page's verses and hadiths that the book's own prose of that lesson never uses | 1, with any ending, of that page only |

A digest is BLAKE2b, 5 bytes, over the words joined by one space. A file is its digests sorted and joined, nothing else. Runs of 3 use `protected_wording._words` (no marks, no alif, no joined «و» or «ف»); runs of 4 use `s10_assistant/arabic.letters`. Changing either function means making its files again.

**Why the books' digests are not committed.** They come from licensed pages, and short overlapping runs are not a secret: whoever guesses three words can try the next one, word by word. They hide the text from view and no more. The Quran's text is public, so its file gives nothing away.

**What only the page tells.** `page_words.bin` holds digests of stemmed words salted with the page (`AR11_SE1/p012`). For hadiths nobody ever typed they come from the PDF's text layer, which loses letters. A question is compared with every page it cites and every page of its lesson, all its fields together. A piece is two words or more in a row, or one word that is a whole option or stands in quotation marks.

| The question shares | Then |
|---|---|
| one piece or two, each of one or two words; or one word of `verse_only_words.bin`, anywhere in a sentence | it is held, until a checker who saw this version writes `"text_contains_verse_or_hadith_wording": false` |
| three words in a row; or two pieces that meet again, the end of one with the start of the other; or three different pieces | it is the passage. It is held without its text, and no file clears it |
| one word of `glossary_words.bin`, anywhere in a sentence | the same: a glossary's word is the verse's word, and is shown by its picture |

A run from the other files inside one field is never cleared either. A run from the end of one field to the start of another may be a passage cut in two or chance, so it holds the question until the checker clears it, like one or two words.

Making them: the tools that read the books write them (`verse_rule.py finish` after each page, `scripture_digests_from_records.py` for the old records), beside the books.

Using them:

```
uv run python -m src.modules.s07_quality.load_questions --generated DIR --checked DIR --ledger FILE --scripture-digests DIR
```

A missing or damaged file stops the load, and a set of Arabic or Islamic education is refused without the option. Other subjects are then compared with the Quran only, and the report says 0 digests. `--page-records` also compares with records that still hold marked wording: `[QURAN]`, `[HADITH]`, `[ATHAR]`, and the first Arabic records' `قرآن:`, `حديث:`, `أثر:`. `[CONTAINS]` marks prose and is not compared.

**Page records, solutions and hints.** `s05_library.load` refuses the whole load when one of them holds typed scripture (`s05_library/typed_scripture.py`), and has no switch for it. Other code calls `s10_assistant.scripture.verse_spans(text)`: where the text holds four words of the Quran in a row.

**What it does not find.** One or two words on a page `page_words.bin` does not cover; one word inside a plain sentence, unless a glossary entry gives it in ordinary type; a hadith of the text layer whose letters are lost; three words of a verse no book of ours quotes; a hadith no book of ours quotes; a quotation with a word changed inside every run. The checker reads for these. Three common words can also match by chance: the question is then held, not lost.
