# Quran and hadith text: where it comes from, how it is found, how it is shown

Measured 29 Dec 2026. The owner has not picked yet; nothing here is built. The trial is outside the repository, in `/home/claude/work/quran-lab/` (`scripts/run_all.sh` reruns it; its steps were each run, the whole script was not run in one go). It covers the pages read so far: `AR11_SE1` 1–27 and `IS11_SE1` 1–42. The plan documents have no rule for showing or reviewing Quran or hadith text; only `31-Validation.md` lists it as open.

No web page could be opened for this work, and the web search returned titles and links without text. "Opened" below means the file itself was read from npm, PyPI or GitHub. Everything else is marked.

## Result in short

- The books print verses with the King Fahd Complex's page fonts (QCF2): one font for each Mushaf page, one code for each word. All 1,197 embedded glyphs have exactly the outline of the Complex's font files. So the code gives the surah, verse and word. Nothing is read by eye or guessed.
- 123 of the 126 printed Quran items on the 69 pages are placed with certainty. Three need a person.
- The text to show is the Complex's own Hafs text 3.0 (2026) **with its own font 3.0**. Text and font must be a pair: mixing sources draws wrong signs.
- The font's licence allows use and distribution but forbids modifying or selling the font. The Complex should confirm use in a paid platform in writing.
- Hadith cannot be treated the same way. A machine finds the hadith but cannot approve its vowel marks or its grade.

## Decisions for the owner

1. Which of the three approaches below.
2. Who writes to the King Fahd Complex, and whether we wait for the reply before showing verses in our own content.
3. Who is the qualified reviewer for Quran and hadith.
4. Whether Jordan's rules on checking the Mushaf apply to verses in a study platform. A set of instructions called «تعليمات تدقيق المصحف الشريف» and a Ministry of Awqaf directorate for the Mushaf exist (**titles in search results only, not opened**). A lawyer or the ministry should answer.

## The best three

| | 1. Reference + Complex text and font | 2. Page picture only | 3. Reference + Tanzil text and Amiri Quran font |
|---|---|---|---|
| What the student sees | The book page as it is. In our own content, the verse from the source file | The book page, or a crop of it, everywhere | The book page as it is. In our own content, another edition's text |
| Same signs as the book | Yes, in all 138 stop signs that could be compared in both books | Yes, it is the book | No: 8 stop signs in 7 of 324 quotations differ, and 378 of 3,534 words lose the open-tanwin shape |
| Copy, search, screen reader | Yes | No | Yes |
| Verses outside the book | Yes | No | Yes |
| Size | Font 294 KB (145 KB compressed in transfer), text 260 KB compressed on the server | 12.5 KB for a typical crop, 61 KB the largest | Font 45 KB |
| Licence | Font: free, not to be modified or sold. Paid use to be confirmed | Covered by the book approval (D243, not signed yet) | Clearest in writing: text CC BY 3.0, unchanged, with source and link; font OFL |
| Main risk | The Complex's answer on paid use | The draft watermark on these files appears in the crops; explanations cannot quote a verse | A student sees two different Mushaf styles side by side |

**Recommendation: 1.** In the interactive book the page picture already shows the verse (D253), so nothing is drawn again there. Approach 1 matters only where the platform writes: explanations, questions, hints, the assistant. Approach 2 can run from the first day and is the fallback for anything not placed or not reviewed. Approach 3 is the fallback if the Complex refuses.

Left out: **QCF2 page fonts on screen**. They look exactly like the book, but need 6.6 MB of fonts for the Arabic book and 13.1 MB for the Islamic book, and a copied or spoken verse is meaningless codes. **Calling an API while the student reads**: it adds an outside dependency and a second edition. **Verses typed by a model**: ruled out by the coordinator.

## 1. Sources

| Source | Maintainer | Licence | What was seen |
|---|---|---|---|
| Hafs text and font 3.0 (2026), 2.0 (2022) | King Fahd Glorious Quran Printing Complex | Font licence: free to use, copy and distribute; not to be sold, modified, translated or reverse engineered. The usage-rights statement allows websites, software and private institutions | Font licence: **opened, inside the font file**. Statement: only as reproduced in `quran-ws/quran-text`; the Complex's own page **not opened** |
| `quran-ws/quran-text`, npm `@quran.ws/text` 0.1.1 | Quran.ws | CC BY 4.0 on its own work, no credit needed inside a product; the Complex's files stay under the Complex's terms | **Opened** |
| Tanzil Uthmani 1.1 | Tanzil Project | CC BY 3.0. Copies must be unchanged, name Tanzil, link to tanzil.net and carry the notice | Notice **opened**, inside copies on GitHub and npm; tanzil.net **not opened** |
| Quran.com data | Quran Foundation | The JavaScript client is MIT and needs credentials. Terms for the data are on `api-docs.quran.foundation/legal/developer-terms/` | Client **opened**; terms **title only** |
| QCF2 page fonts (copies: `nuqayah/qpc-fonts`, `zonetecde/mushaf-layout`) | King Fahd Complex | The files hold no licence text and call themselves "Test Font, KFGQPC" | **Opened** |
| Amiri Quran | Amiri Project | SIL Open Font License 1.1 | **Opened** |

Two cautions. The Complex's 3.0 package has no recorded download address: Quran.ws says it came from the Complex's site, which serves Saudi Arabia only. We can prove which file we have (SHA-256 `cdec7341…f013`), not fetch it again from the publisher. And converting the font to WOFF2 or trimming it may count as modifying it, so the trial used the untouched TTF.

The books print the Hafs reading in Uthmani script. This follows from the fonts and was seen on the page images.

### The texts compared letter by letter

| Check | Result |
|---|---|
| Quran.ws package against the Complex's Word file | 114 of 114 surahs the same, apart from spaces and stretching lines |
| Complex 3.0 against 2.0 | After joining encodings: 2 verses differ in one sign each (11:41, 52:37) |
| Tanzil copies from three places (GitHub, PyPI, npm) | The same; one leaves out the 199 hizb stars |
| Quran.com against Tanzil | The same, except that Quran.com adds a marker for the 6,643 open tanwins |
| Complex 3.0 against Tanzil, raw | 79 of 6,236 verses the same |
| …after joining eight encoding differences | **6,231 of 6,236** |
| …the other five | 2:72, 11:41, 12:11, 17:7, 56:23: the same word coded another way |
| Stop signs, Complex against Tanzil | 354 differ, in 327 verses: a real difference between editions |

| Sign | Complex | Tanzil |
|---|---|---|
| Sukun | U+06E1 | U+0652 |
| Circle on a silent letter | U+0652 | U+06DF |
| Open tanwin | own codes (3.0: U+08F0–08F2; 2.0: U+0657, 065E, 0656) | not marked |
| Tanwin before a small meem | one vowel + meem | tanwin + meem |
| Final yeh | U+064A | U+0649 |
| Hamza with a long alef | U+0623 U+0653 | vowel, U+0654, alef |
| Hamza under yeh | U+064A U+0655 | U+0626 |
| Order of marks on a letter | differs | differs |

The same code means sukun in one text and "silent letter" in the other. That is why text and font cannot be mixed.

**The Complex's own files also differ.** In 8 places the page fonts draw another stop sign than text 3.0: 2:61 (twice), 3:80, 3:144, 3:176, 4:141, 6:128, 19:38. None is quoted in these two books. The loader must compare the printed sign with the source for every new book.

## 2. Finding the verse

| Printed on the 69 pages | Count | Placed |
|---|---:|---|
| In Mushaf glyphs | 115 | 115 by code |
| Drawn as shapes, without text | 6 | 6 by outline. Every contour of 40 points or more that matched, matched one word only in all 604 fonts |
| Decorated basmala (IS 3, 7) | 2 | 2, by the drawing in the Complex's title font (IS 7 rests on one contour) |
| Calligraphy panel (IS 26) | 1 | a person |
| Ordinary type, no reference (AR 9, inside a hadith; AR 24, verbs taken from two verses) | 2 | a person |

Of the 115 (45 Arabic, 70 Islamic): 42 whole verses or runs of verses, 73 parts, 16 single words, 49 over several lines, 9 covering more than one verse, 10 with coloured words. No unknown code and no missing word inside any quotation.

- Printed references agree with the glyphs in all 56 Arabic elements that have one. In the Islamic book the reader's text and the printed reference give one place in 40 of 40.
- The book leaves out signs at the edges of a quotation: 26 last stop signs, 36 verse signs, 7 hizb stars. The record must say so, or we would add a sign the book does not print.
- **Both books whole** (115 and 153 pages, PDF only): 324 quotations, 255 different ranges, 171 verses, no unknown code.
- The code table was checked against a second list: the same in 6,215 of 6,236 verses. 20 of the rest are chapter openings counted as separate letters; the last is 70:15. Word numbers differ between Quran.com and the Complex in five verses (2:181, 8:6, 13:37, 15:7, 37:130), none quoted.

**Text matching alone**, for a future book that is only a scan: letters without marks give one place for 101 of 115. The other 14 are 11 single words and three phrases of 4 or 5 words. The printed reference is then needed.

### What the eye-read text got wrong

The Islamic-book reader typed 79 quotations, 840 words. Against the source:

| | |
|---|---|
| Wrong letter or vowel mark | **0 of 840 words** |
| Mushaf sukun typed as an ordinary sukun | 455 times |
| Open tanwin typed as a plain tanwin | 65 words |
| Last stop sign missing | 19, and all 19 are missing in the book too |

The reader made no letter mistake. This does not prove eye reading is safe: the reader knew these verses and said the marks may have come from memory. The rule still holds, because without a source nobody could have known the text was right. The loss of the open tanwin is real.

## 3. Showing it

Real verses were rendered in Chromium 159 and looked at (`shots/`), including the hard ones: 2:72, 7:206, 11:41, 12:11, 17:7.

| Text + font | Result |
|---|---|
| Complex 3.0 + Complex font 3.0 | Correct in every sample and the same signs as the page font: small letters, open tanwin, sajda line, verse circle |
| Tanzil + Amiri Quran | Readable, stop signs stand far above the line, no open tanwin |
| Complex 3.0 + Amiri Quran | **Wrong at 17:7**: the small waw and its madda disappear |
| Tanzil + Complex font | **Wrong**: black circles after silent letters |
| Complex 3.0 + the platform's own font | Wrong style, open tanwin lost |

With the matched pair, at 390 px: no overflow, one word can be coloured, and a copied verse is the source text. Unicode normalisation (NFC, NFD) changes the codes of thousands of words but not one pixel in 21,121 different words. Store the source bytes all the same.

## 4. Hadith

| Source | Holds | Licence | Seen |
|---|---|---|---|
| HadeethEnc.com 1.8.0 | 3,582 Arabic hadiths with grade and takhrij | Republishing allowed: unchanged, named source and version, updates followed, no unsuitable adverts | Data and terms **opened in a GitHub mirror**; the site itself not opened |
| Open-Hadith-Data | nine books, 62,169 rows, with vowels, no grades | Open Database License: a changed database must be shared under the same licence | **Opened** |
| Sunnah.com | many collections | API key requested through GitHub; data terms not found | API description **opened**; terms not |
| `AhmedBaset/hadith-json` | 50,884, says it was scraped from Sunnah.com | none stated | **Opened**; do not use |
| `fawazahmed0/hadith-api` | with grades, gathered from many sites | Unlicense, though the sources are not its own | **Opened**; risky |
| Dorar (dorar.net) | search with scholars' grades | API terms page exists | **Title only** |

Trial on 43 hadith elements, letters only: 31 found whole (17 in both sources, 2 only in HadeethEnc, 12 only in the nine books), 11 in neither, 1 too short. Only **3** had every vowel mark equal to a source, mostly because editions vowel differently. So a machine can suggest the hadith. It cannot decide the marks, choose between wordings, confirm the attribution, or give a grade.

Proposed rule: hadith words shown outside the page picture come from one store. A qualified person approves each entry once, with collection, number, grade and who gave it. Until then only the page picture is shown.

## 5. The record

One optional list, `scripture`, on any element. The element text holds a placeholder `⟦s1⟧` and never the words. Each entry holds: kind, `protected: true`, source with edition and file hash, first and last word (surah, verse, word), signs the book leaves out, coloured words, printed reference, one box per line, how it was located, review state, and a hash of the resolved words.

Shown on three real elements in `proposal/`: AR 13 (4:58, coloured word), IS 17 (6:68, no verse sign), IS 14 (21:7 words 8–14, drawn as shapes). They pass the extended schema and resolve. Nine attempts to break one were all caught, including one mark removed from the source file.

Rules for everything downstream:

- The generator, hints, assistant and voice receive the reference, never a text they may rewrite. They answer with `⟦s1⟧` and the application puts the verse in.
- They never write a verse from memory, complete it, change its order, blank out or swap a word, or build a wrong option from it.
- Output is scanned. Four Quran words in a row outside a placeholder stop it. In the trial this caught 69 of 69 typed verses and rang falsely three times, all on one phrase of praise in the introductions of other subjects. **It misses quotations of three words or fewer**, so those need the first rule and the reviewer.
- An element whose review is `needed` shows only the page picture.

## 6. What a person still checks

1. Once: that the source file and font are accepted for the platform.
2. Once for each different range, on a sheet with the book's crop beside our verse: 255 for both whole books, not 324.
3. Everything the matcher could not place: 3 items on these 69 pages.
4. Every hadith, and any explanation or question about a verse. Matching the words does not check the meaning. Lessons 3 and 6 of the Islamic unit were already marked sensitive.

## Not tested

- iPhone, Safari, Firefox, Android phones, and a real screen reader.
- A person's comparison of the resolved verses with a printed Mushaf. Letters inside a word glyph were compared by eye on ten samples; the machine check covers word position, word count and stop signs.
- Shapes, basmalas, panels and plain-type quotations in pages 28–115 and 43–153.
- Grade 12 books and any book that is only a scan.
- Every licence page marked as not opened.
