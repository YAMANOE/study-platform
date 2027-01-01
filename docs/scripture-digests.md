# Recognising a verse or a hadith by digests

Status: built, 2027-01-01. The wording of a verse, a hadith or an athar is never typed (D258): page records hold a placeholder, and a generated question that quotes one is held without its text. `s07_quality/protected_wording.py` recognises the quotation from one-way digests.

| What | Where | Covers | Words in a row |
|---|---|---|---|
| The whole Quran | `s10_assistant/quran_windows.bin`, in the repository | made from a public text by `backend/scripts/scripture_digests.py` | 4 |
| `quran_runs3.bin`, `hadith_runs3.bin`, `athar_runs3.bin` | outside the repository | the passages the books quote, from page records of before the placeholders | 3 |
| `hadith_layer_windows4.bin` | outside the repository | hadiths of pages read since, from the PDF's own text layer, which loses letters | 4 |
| `page_words.bin` | outside the repository | the verses and hadiths printed on each page of a book | 1 and 2, of that page only |

A digest is BLAKE2b, 5 bytes, over the words joined by one space. A file is its digests sorted and joined, nothing else. Runs of 3 use `protected_wording._words` (no marks, no alif, no joined «و» or «ف»); runs of 4 use `s10_assistant/arabic.letters`. Changing either function means making its files again.

**Why the books' digests are not committed.** They come from licensed pages, and short overlapping runs are not a secret: whoever guesses three words can try the next one, word by word. They hide the text from view and no more. The Quran's text is public, so its file gives nothing away.

**One or two words.** They are also everyday language, so they count only against the pages the question cites. `page_words.bin` holds digests of stemmed words salted with the page (`AR11_SE1/p012`): two in a row anywhere, or one word alone when it stands in quotation marks or is a whole option. This is a suspicion, not a finding: the question waits without its text until a checker who saw this version writes `"text_contains_verse_or_hadith_wording": false`. The longer runs cannot be cleared.

Making them: the tools that read the books write them (`verse_rule.py finish` after each page, `scripture_digests_from_records.py` for the old records), beside the books.

Using them:

```
uv run python -m src.modules.s07_quality.load_questions --generated DIR --checked DIR --scripture-digests DIR
```

A missing or damaged file stops the load. Without the option only the Quran is compared with, and the report says 0 digests. `--page-records` also compares with records that still hold marked wording: `[QURAN]`, `[HADITH]`, `[ATHAR]`, and the first Arabic records' `قرآن:`, `حديث:`, `أثر:`. `[CONTAINS]` marks prose and is not compared.

**What it does not find.** One or two words on a page `page_words.bin` does not cover; one word inside a plain sentence; three words of a verse no book of ours quotes; a hadith no book of ours quotes; a quotation with a word changed inside every run. The checker reads for these. Three common words can also match by chance: the question is then held, not lost.
