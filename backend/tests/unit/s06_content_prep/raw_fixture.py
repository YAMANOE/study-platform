"""A raw page written by hand, so that the tests below need no PDF library."""

from src.modules.s06_content_prep.extraction import RawDrawing, RawObject, RawPage, RawSegment, RawWord

LINES = [
    ("مثال", (0.7, 0.1, 0.8, 0.12)),
    ("y=2x", (0.1, 0.2, 0.3, 0.22)),
    ("السبب", (0.7, 0.2, 0.8, 0.22)),
    ("y=4", (0.1, 0.3, 0.3, 0.32)),
]


def raw_page() -> RawPage:
    words = [
        RawWord(index=i, text=t, bbox=b, font="F", size=12, color="0", arabic=not t.isascii(), script="base", fraction=None)
        for i, (t, b) in enumerate(LINES)
    ]
    segments = [
        RawSegment(index=w.index, bbox=w.bbox, word_indices=[w.index], text=w.text, arabic=w.arabic, color="0", bold=False)
        for w in words
    ]
    box = (0.4, 0.5, 0.6, 0.7)
    drawing = RawDrawing(index=0, bbox=box, kinds={"rect": 1}, objects=[RawObject(kind="rect", bbox=box)])  # type: ignore[call-arg]
    return RawPage(
        source_name="BOOK",
        source_sha256="0" * 64,
        pdf_page_index=7,
        printed_page_number="7",
        printed_page_number_word=None,
        width_pt=600,
        height_pt=800,
        rotation=0,
        image_file=None,
        image_dpi=None,
        words=words,
        segments=segments,
        drawings=[drawing],
        images=[],
    )  # type: ignore[call-arg]
