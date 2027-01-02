"""Write the one-way digests the assistant recognises a verse by, from a Quran text kept outside the repository.

Run it from ``backend/``:

    uv run python scripts/scripture_digests.py <verses.json>

The file is a list of ``{"surah": 1, "ayah": 1, "text": "...", "textSimple": "..."}``: the mushaf's
spelling and the everyday one. What is written holds no verse: a digest of
every four words in a row in each surah. Nothing here shows or edits the text.
"""

import json
import sys
from collections import defaultdict
from pathlib import Path

sys.path.append(str(Path(__file__).resolve().parent.parent))

from src.modules.s10_assistant.arabic import letters  # noqa: E402
from src.modules.s10_assistant.scripture import ARABIC_WORD, DIGESTS, WINDOW, digest  # noqa: E402


def main(source: str) -> None:
    surahs: dict[tuple[str, int], list[str]] = defaultdict(list)
    for verse in sorted(json.loads(Path(source).read_text()), key=lambda one: (one["surah"], one["ayah"])):
        for spelling in ("textSimple", "text"):
            surahs[spelling, verse["surah"]] += [word for word in letters(verse[spelling]).split() if ARABIC_WORD.search(word)]
    windows = {digest(words[at : at + WINDOW]) for words in surahs.values() for at in range(len(words) - WINDOW + 1)}
    DIGESTS.write_bytes(b"".join(sorted(windows)))
    print(f"{len(surahs) // 2} surahs, {len(windows)} digests, {DIGESTS.stat().st_size} bytes")


if __name__ == "__main__":
    main(sys.argv[1])
