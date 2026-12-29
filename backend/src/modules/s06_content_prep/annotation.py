"""Turn a reader's short notes into a page record, with positions taken from the raw extraction.

A reader (a model, or a person) names elements and says WHICH text lines and drawings each one covers. It does not
give coordinates: they come from the PDF. One element per line, fields separated by ``¦``::

    @unit=3 ¦ name
    @lesson=1 ¦ name ¦ first sheet ¦ last sheet
    ex1 ¦ example ¦ 28 29 ¦ statement ¦ label=مثال 1
    ex1.q1 ¦ question ¦ 30 31 D4 ¦ $f(x)=\\cos 2x$ ¦ number=1 ;; result=$-2\\sin 2x$
    ex1.q1.s1 ¦ step ¦ 32 + 33 ¦ $f(x)=\\cos 2x$ ¦ reason=الاقتران المعطى
    @continues ex1

Anchors: ``5`` a text line, ``5-8`` lines, ``5x300-600`` the words of line 5 whose centre lies between 300 and 600
thousandths of the page width, ``W10,20,300,40`` all words whose centre lies in that box,
``D2`` a drawing region, ``D2.4`` one object of it, ``I0`` an embedded image,
``~x0,y0,x1,y1`` a box judged by eye (thousandths of the page).
After ``+`` come the anchors of a step's printed reason. A dot in the key makes a child of the key before it.
``{=key}`` inside a text is replaced by that child equation, so it is not typed twice.
``;;`` separates the options of the last field. ``wrong=yes`` marks an answer that the book itself prints as a wrong one
(crossed out, or under «خطأ»), together with all of its children.

How strokes, bold vectors and half-arrows are written in the maths is at the top of ``page_record.py``.
"""

import re
from typing import Any

from .extraction import Box, RawPage, union_boxes
from .page_record import PageRecord, PositionSource, RelationType, split_segments

_TYPES = {
    "heading": "heading",
    "paragraph": "paragraph",
    "note": "paragraph",
    "caption": "paragraph",
    "running": "paragraph",
    "law": "definition_law",
    "eq": "equation",
    "table": "table",
    "figure": "figure",
    "part": "figure_part",
    "example": "example",
    "step": "solution_step",
    "practice": "practice",
    "question": "question",
    "option": "option",
}
_LISTS = {
    "conditions",
    "domain",
    "symbols",
    "exceptions",
    "givens",
    "required",
    "axes",
    "visible_relations",
    "units",
    "footnotes",
}
_RENAME = {"label": "printed_label", "kind": "figure_kind"}


class AnnotationError(ValueError):
    pass


def _anchors(spec: str, raw: RawPage) -> tuple[list[int], list[int], list[int], list[Box], list[int], list[Box]]:
    """Return (words, drawings, text lines, estimated boxes, images, boxes of the drawings)."""
    images: list[int] = []
    drawing_boxes: list[Box] = []
    words: list[int] = []
    drawings: list[int] = []
    lines: list[int] = []
    estimated: list[Box] = []
    for token in spec.split():
        if token.startswith("~"):
            values = [int(v) / 1000 for v in token[1:].split(",")]
            estimated.append((values[0], values[1], values[2], values[3]))
        elif token.startswith("W"):
            x0, y0, x1, y1 = (int(v) / 1000 for v in token[1:].split(","))
            chosen = [
                w.index
                for w in raw.words
                if x0 <= (w.bbox[0] + w.bbox[2]) / 2 <= x1 and y0 <= (w.bbox[1] + w.bbox[3]) / 2 <= y1
            ]
            if not chosen:
                raise AnnotationError(f"no words in {token}")
            words.extend(chosen)
            lines.extend(s.index for s in raw.segments if set(s.word_indices) & set(chosen))
        elif token.startswith("I"):
            images.append(int(token[1:]))
        elif token.startswith("D"):
            region, _, part = token[1:].partition(".")
            drawings.append(int(region))
            box = raw.drawings[int(region)].objects[int(part)].bbox if part else raw.drawings[int(region)].bbox
            drawing_boxes.append(box)
        elif "x" in token:
            line, _, span = token.partition("x")
            low, high = (int(v) / 1000 for v in span.split("-"))
            chosen = [
                w
                for w in raw.segments[int(line)].word_indices
                if low <= (raw.words[w].bbox[0] + raw.words[w].bbox[2]) / 2 <= high
            ]
            if not chosen:
                raise AnnotationError(f"no words at {token}")
            words.extend(chosen)
            lines.append(int(line))
        else:
            first, _, last = token.partition("-")
            for index in range(int(first), int(last or first) + 1):
                words.extend(raw.segments[index].word_indices)
                lines.append(index)
    return words, drawings, lines, estimated, images, drawing_boxes


def _extras(field: str) -> dict[str, str]:
    result: dict[str, str] = {}
    for item in field.split(";;"):
        if item.strip():
            key, separator, value = item.partition("=")
            if not separator:
                raise AnnotationError(f"expected name=value, got {item!r}")
            result[key.strip()] = value.strip()
    return result


def _table_cells(value: str) -> list[dict[str, Any]]:
    """``a & b // c & d``. ``#`` marks a column header, ``!`` a row header, ``<2>`` a column span, ``<v2>`` a row span."""
    cells: list[dict[str, Any]] = []
    taken: set[tuple[int, int]] = set()
    for row, line in enumerate(value.split("//")):
        column = 0
        for part in line.split("&"):
            text = part.strip()
            span = {"row_span": 1, "column_span": 1}
            while match := re.match(r"<(v?)(\d+)>\s*", text):
                span["row_span" if match[1] else "column_span"] = int(match[2])
                text = text[match.end() :]
            while (row, column) in taken:
                column += 1
            header = {"#": "column", "!": "row"}.get(text[:1])
            cells.append({"row": row, "column": column, **span, "header": header, "text": text.lstrip("#!").strip()})
            for r in range(row, row + span["row_span"]):
                for c in range(column, column + span["column_span"]):
                    taken.add((r, c))
            column += span["column_span"]
    return cells


def _inside_page(box: Box) -> Box:
    return tuple(min(1.0, max(0.0, round(v, 5))) for v in box)  # type: ignore[return-value]


def compile_annotation(notes: str, raw: RawPage, *, reader: str) -> PageRecord:
    prefix = f"{raw.source_name}/p{raw.pdf_page_index:03d}/"
    sections: list[dict[str, Any]] = []
    relations: list[dict[str, str]] = []
    rows: list[tuple[str, str, str, str, dict[str, str]]] = []
    for number, line in enumerate(notes.splitlines(), start=1):
        line = line.strip()
        if not line:
            continue
        if line.startswith(("@unit=", "@lesson=")):
            kind, _, rest = line[1:].partition("=")
            parts = [p.strip() for p in rest.split("¦")] + [""] * 4
            unit = next((s["number"] for s in sections if s["kind"] == "unit"), None)
            sections.append(
                {
                    "kind": kind,
                    "number": parts[0] or None,
                    "name": parts[1] or None,
                    "parent": unit if kind == "lesson" else None,
                    "starts_on_page": int(parts[2]) if parts[2] else None,
                    "ends_on_page": int(parts[3]) if parts[3] else None,
                }
            )
            continue
        if line.startswith("@continues "):
            for key in line.split()[1:]:
                relations.append(
                    {
                        "type": RelationType.CONTINUES_ON_NEXT_PAGE,
                        "source": prefix + key,
                        "target": f"{raw.source_name}/p{raw.pdf_page_index + 1:03d}/{key}",
                    }
                )
            continue
        if line.startswith("@relation "):
            _, name, source, target = line.split()
            relations.append({"type": name, "source": prefix + source, "target": target if "/" in target else prefix + target})
            continue
        fields = [f.strip() for f in line.split("¦")]
        if len(fields) < 3 or fields[1] not in _TYPES:
            raise AnnotationError(f"line {number}: cannot read {line[:60]!r}")
        fields += [""] * (5 - len(fields))
        rows.append((fields[0], fields[1], fields[2], fields[3], _extras(fields[4])))

    keys = {r[0] for r in rows}
    texts = {r[0]: r[3] for r in rows}
    kinds = {r[0]: r[1] for r in rows}
    wrong = {key for key, _, _, _, extras in rows if extras.pop("wrong", "") == "yes"}
    elements: list[dict[str, Any]] = []
    own_boxes: dict[str, list[Box]] = {}
    for order, (key, kind, spec, text, extras) in enumerate(rows):
        main, _, reason_spec = spec.partition("+")
        words, drawings, lines, estimated, images, drawing_boxes = _anchors(main, raw)
        for name in re.findall(r"\{=([a-z0-9.]+)\}", text):
            child = f"{key}.{name}"
            child_row = next((r for r in rows if r[0] == child), None)
            if child_row is None:
                raise AnnotationError(f"{key}: no child {name}")
            text = text.replace("{=" + name + "}", texts[child])
            extra_words, _, extra_lines, *_ = _anchors(child_row[2], raw)
            words += [w for w in extra_words if w not in words]
            lines += [i for i in extra_lines if i not in lines]
        boxes = [raw.words[w].bbox for w in words] + drawing_boxes + estimated
        boxes += [raw.images[i].bbox for i in images]
        element: dict[str, Any] = {
            "id": prefix + key,
            "type": _TYPES[kind],
            "reading_order": order,
            "anchor_words": sorted(set(words)),
            "anchor_drawings": sorted(set(drawings)),
            "anchor_images": images,
            "text": text,
            "segments": [s.model_dump() for s in split_segments(text)],
            "text_layer": "\n".join(raw.segments[i].text for i in lines) or None,
        }
        if any(key == k or key.startswith(k + ".") for k in wrong):
            element["shown_as_wrong"] = True
        if estimated:
            source = PositionSource.ESTIMATED
        elif words and (drawings or images):
            source = PositionSource.TEXT_LAYER_AND_DRAWING
        elif words:
            source = PositionSource.TEXT_LAYER
        else:
            source = PositionSource.DRAWING if drawings or images else PositionSource.PARTS
        element["position_source"] = source
        parent = key.rpartition(".")[0]
        if parent:
            if parent not in keys:
                raise AnnotationError(f"{key}: parent {parent} is missing")
            element["parent_id"] = prefix + parent

        if kind == "step":
            element["step_number"] = 1 + sum(1 for r in rows[:order] if r[1] == "step" and r[0].rpartition(".")[0] == parent)
            if "step_number" in extras:
                element["step_number"] = int(extras.pop("step_number"))
            reason = extras.pop("reason", None)
            element["reason"] = reason
            if reason:
                element["reason_segments"] = [s.model_dump() for s in split_segments(reason)]
            if reason_spec.strip():
                reason_words, _, reason_lines, reason_estimated, _, reason_drawn = _anchors(reason_spec, raw)
                reason_boxes = [raw.words[w].bbox for w in reason_words] + reason_estimated
                element["reason_bbox"] = _inside_page(union_boxes(reason_boxes))
                boxes += reason_boxes + reason_drawn
                element["anchor_words"] = sorted(set(words) | set(reason_words))
                element["text_layer"] = "\n".join(
                    [element["text_layer"] or "", *(raw.segments[i].text for i in reason_lines)]
                ).strip()
            relations.append({"type": RelationType.SOLUTION_STEP_OF, "source": prefix + key, "target": prefix + parent})
        elif kind in ("note", "caption", "running"):
            element["role"] = {"note": "side_note", "caption": "caption", "running": "running_header"}[kind]
        elif kind == "eq":
            element["latex"] = text.strip().strip("$").strip()
            element["source_lines"] = lines
        elif kind == "part":
            relations.append({"type": RelationType.PART_OF_FIGURE, "source": prefix + key, "target": prefix + parent})
            element["part_kind"] = extras.pop("kind")
        elif kind == "question" and parent and kinds[parent] in ("question", "example"):
            relations.append({"type": RelationType.SUB_QUESTION_OF, "source": prefix + key, "target": prefix + parent})
        elif kind == "option":
            relations.append({"type": RelationType.OPTION_OF, "source": prefix + key, "target": prefix + parent})
        elif kind == "table":
            element["cells"] = _table_cells(extras.pop("cells"))
        for name in ("fig", "tab"):
            for target in extras.pop(name, "").split():
                relation = RelationType.USES_FIGURE if name == "fig" else RelationType.USES_TABLE
                relations.append({"type": relation, "source": prefix + key, "target": prefix + target})
        if "shared" in extras:
            element["shared_content"] = [prefix + k for k in extras.pop("shared").split()]
        for name, value in extras.items():
            field = _RENAME.get(name, name)
            if kind == "option" and name == "label":
                field = "label"
            element[field] = [v.strip() for v in value.split("||")] if field in _LISTS else value
        elements.append(element)
        own_boxes[key] = boxes

    for key, *_ in rows:
        inside = [b for k, boxes in own_boxes.items() if k == key or k.startswith(key + ".") for b in boxes]
        if not inside:
            raise AnnotationError(f"{key}: no position")
        elements[[r[0] for r in rows].index(key)]["bbox"] = _inside_page(union_boxes(inside))

    _fill_headings(elements)
    return PageRecord.model_validate(
        {
            "reader": reader,
            "page": {
                "source_name": raw.source_name,
                "file_version": raw.source_sha256,
                "pdf_page_index": raw.pdf_page_index,
                "printed_page_number": raw.printed_page_number,
                "orientation": "portrait" if raw.height_pt >= raw.width_pt else "landscape",
            },
            "sections": sections,
            "elements": elements,
            "relations": relations,
        }
    )


def _fill_headings(elements: list[dict[str, Any]]) -> None:
    for position, element in enumerate(elements):
        if element["type"] != "heading":
            continue
        element["level"] = int(element["level"])
        governed: list[str] = []
        for later in elements[position + 1 :]:
            if later["type"] == "heading" and int(later["level"]) <= element["level"]:
                break
            if "parent_id" not in later:
                governed.append(later["id"])
        element["governs"] = governed
