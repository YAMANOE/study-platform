import type {
  BookPage,
  Box,
  LayoutRows,
  LessonParts,
  PageLayout,
} from "@/lib/api"
import { isSplit } from "@/lib/page-layout"

type Check = LessonParts["checks"][number]

const middleIn = ([x0, y0, x1, y1]: Box, [a0, b0, a1, b1]: Box) => {
  const x = (x0 + x1) / 2
  const y = (y0 + y1) / 2
  return x >= a0 && x <= a1 && y >= b0 && y <= b1
}

/** The rows that hold one of these questions, and of them only these. */
const rowsOf = (rows: LayoutRows, wanted: Set<string>): LayoutRows =>
  rows.flatMap((row): LayoutRows => {
    if (isSplit(row)) {
      const columns = row.columns.map((column) => ({
        ...column,
        rows: rowsOf(column.rows, wanted),
      }))
      return columns.some(({ rows: own }) => own.length > 0)
        ? [{ ...row, columns }]
        : []
    }
    const units = row.units.filter((id) => wanted.has(id))
    return units.length > 0 ? [{ ...row, units }] : []
  })

/**
 * A page of the book that opens only at the questions of its «أتحقَّق من فهمي»
 * boxes. The picture stays whole; read larger, it is those boxes, with a figure
 * their questions are about.
 */
export function onlyBoxes(page: BookPage, checks: Check[]): BookPage {
  const { layout } = page
  if (!layout) return page
  const wanted = new Set(checks.flatMap(({ questions }) => questions))
  const inside = (id: string) =>
    wanted.has(id) || checks.some((check) => id === check.id)
  const figures = page.relations
    .filter(({ type, source }) => type === "uses_figure" && inside(source))
    .flatMap(({ target }) => {
      const figure = page.elements.find(({ id }) => id === target)
      return figure ? [figure.bbox] : []
    })
  const kept = (part: PageLayout["parts"][number]) =>
    part.unit
      ? wanted.has(part.unit)
      : checks.some(({ box }) => middleIn(part.box, box)) ||
        figures.some((box) => middleIn(part.box, box))
  return {
    ...page,
    layout: {
      rows: rowsOf(layout.rows, wanted),
      parts: layout.parts.filter(kept),
      figures: [],
    },
  }
}
