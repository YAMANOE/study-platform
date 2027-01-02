"""Records made of a few lines of JSON, for the checks that need no PDF."""

from typing import Any

from src.modules.s06_content_prep.page_record import PageRecord

BOX = (0.1, 0.1, 0.4, 0.2)


def element(page: int, key: str, kind: str, order: int, **fields: Any) -> dict[str, Any]:
    data = {"id": f"BOOK/p{page:03d}/{key}", "type": kind, "reading_order": order, "bbox": BOX, "position_source": "text_layer"}
    if "." in key:
        data["parent_id"] = f"BOOK/p{page:03d}/{key.rpartition('.')[0]}"
    return data | fields


def record(
    page: int,
    elements: list[dict[str, Any]],
    *,
    sections: list[dict[str, Any]] | None = None,
    printed: str | None = "same",
    continues: tuple[str, ...] = (),
) -> PageRecord:
    relations = [
        {"type": "continues_on_next_page", "source": f"BOOK/p{page:03d}/{k}", "target": f"BOOK/p{page + 1:03d}/{k}"}
        for k in continues
    ]
    relations += [
        {"type": "part_of_figure", "source": e["id"], "target": e["parent_id"]} for e in elements if e["type"] == "figure_part"
    ]
    return PageRecord.model_validate(
        {
            "reader": "test",
            "page": {
                "source_name": "BOOK",
                "file_version": "0" * 64,
                "pdf_page_index": page,
                "printed_page_number": str(page) if printed == "same" else printed,
                "orientation": "portrait",
            },
            "sections": sections or [],
            "elements": elements,
            "relations": relations,
        }
    )
