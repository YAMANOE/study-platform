import type {
  Box,
  LayoutRow,
  LayoutRows,
  LayoutSplit,
  PageLayout,
} from "@/lib/api"
import type { Activity } from "@/lib/library"

/**
 * Where the buttons stand in the openings of a page. The openings come from the
 * server (docs/api-library.md); this only shares out their width. Every number
 * is a part of the page's width or height.
 */

/** A page, or the column of it that opens on its own. */
export type Side = { left: number; right: number }
export const WHOLE: Side = { left: 0, right: 1 }

export type Cell = {
  from: number
  to: number
  /** Which line of the opening, from 0. */
  line: number
}

/** Room for one question's two buttons, or its line, on a computer. */
const ROOM = 0.24
/** They still fit in this, where a column is narrow. */
const LEAST = 0.2
/** And for the two icons on a phone, with the number before them. */
const ICONS = 0.25
/** The edge of the printed text at the left. */
const MARGIN = 0.071
/** Half of that text's width: two questions one under the other share a line. */
const HALF = 0.417

export const isSplit = (row: LayoutRow | LayoutSplit): row is LayoutSplit =>
  "columns" in row

/** Every row of the page, those inside columns too. */
export const flatRows = (rows: LayoutRows): LayoutRow[] =>
  rows.flatMap((row) =>
    isSplit(row) ? row.columns.flatMap((one) => flatRows(one.rows)) : [row],
  )

/** The left edge of the printed text in a column. */
const marginOf = ({ left }: Side) => left + (left === 0 ? MARGIN : 0.01)

/** As many in a line as have room. Their place no longer says whose they are. */
function grid(count: number, side: Side, room: number, rightFirst: boolean) {
  const start = marginOf(side)
  const end = side.right - (side.right === 1 ? 0.095 : 0.01)
  const each = Math.max(1, Math.min(count, Math.floor((end - start) / room)))
  const width = (end - start) / each
  return Array.from({ length: count }, (_, index): Cell => {
    const at = rightFirst ? each - 1 - (index % each) : index % each
    return {
      from: start + at * width,
      to: start + (at + 1) * width,
      line: Math.floor(index / each),
    }
  })
}

/**
 * A place for each thing of a row: from its printed left edge, about a quarter
 * of the page wide, and inside the side of the frame when one crosses.
 * `numbered` when the place alone does not say which question it belongs to.
 */
export function cellsOf(
  row: LayoutRow,
  units: Activity[],
  side: Side,
): { cells: Cell[]; numbered: boolean } {
  // Beside another column there is a hair of white.
  const end = side.right === 1 ? 1 : side.right - 0.005
  const edge = Math.min(row.frame ? row.frame - 0.006 : 1, end)
  const wide = side.right - side.left
  if (units.length === 1) {
    const [{ box, rtl }] = units
    let from = rtl ? marginOf(side) : box[0]
    const to = rtl
      ? Math.min(box[2], edge)
      : Math.min(Math.max(box[2], side.left + 0.65 * wide), side.right)
    from = Math.max(side.left, Math.min(from, to - ROOM))
    return { cells: [{ from, to, line: 0 }], numbered: false }
  }
  if (row.stacked) {
    if (units.length === 2 && wide > 0.8)
      return {
        cells: [1, 0].map((at) => ({
          from: side.left + MARGIN + HALF * at,
          to: side.left + MARGIN + HALF * (at + 1),
          line: 0,
        })),
        numbered: true,
      }
    return { cells: grid(units.length, side, 0.4, true), numbered: true }
  }
  const room = Math.min(ROOM, wide / units.length)
  if (room < LEAST)
    return { cells: grid(units.length, side, 0.33, false), numbered: true }

  const cells: Cell[] = []
  units.forEach(({ box }, index) => {
    const before = cells[index - 1]
    const from = Math.max(
      before ? before.from + room : side.left,
      box[0] - 0.03,
    )
    if (before) before.to = from
    const to = Math.min(side.right, Math.max(box[2] + 0.03, from + room))
    cells.push({ from, to, line: 0 })
  })
  const last = cells[cells.length - 1]
  const over = Math.max(0, last.from + LEAST - edge)
  const free = cells[0].from - side.left
  const margin = Math.min(0.015, Math.max(0, wide - units.length * room))
  const shift = Math.min(Math.max(0, free - margin), over)
  if (shift > 0)
    for (const cell of cells) {
      cell.from -= shift
      cell.to -= shift
    }
  last.to = Math.min(last.to, Math.max(edge, last.from + LEAST))
  return { cells, numbered: false }
}

/** On a phone's whole page there are icons, which fit over their own question. */
export function iconCellsOf(row: LayoutRow, units: Activity[], side: Side) {
  const starts = units.map(({ box }) => box[0])
  const close = starts.some(
    (from, index) => index > 0 && from - starts[index - 1] < 0.17,
  )
  if (units.length > 1 && (row.stacked || close)) {
    const { cells, numbered } = cellsOf(row, units, side)
    if (numbered && units.length === 2) return { cells, numbered }
    return {
      cells: grid(units.length, side, ICONS, row.stacked),
      numbered: true,
    }
  }
  const { cells } = cellsOf(row, units, side)
  return {
    cells: units.map(({ box, rtl }, index): Cell => {
      if (rtl)
        return {
          from: side.left,
          to: units.length > 1 ? box[2] : cells[index].to,
          line: 0,
        }
      return {
        from: Math.max(side.left, Math.min(box[0], side.right - 0.18)),
        to: side.right,
        line: 0,
      }
    }),
    numbered: false,
  }
}

export const linesOf = (cells: Cell[]) =>
  1 + Math.max(0, ...cells.map(({ line }) => line))

const percent = (share: number) => `${+(100 * share).toFixed(2)}%`

/** `from` to `to` across a column, as a style. */
export const across = (
  { left, right }: Side,
  { from, to }: { from: number; to: number },
) => ({
  left: percent((from - left) / (right - left)),
  width: percent((to - from) / (right - left)),
})

/**
 * Where a question is pressed on the page: its whole row up to the middle of
 * the paper between it and its neighbour, or its own print when they are stacked.
 */
export function pressOf(
  row: LayoutRow,
  units: Activity[],
  index: number,
  side: Side,
  [over, under]: [string, string],
) {
  const { box } = units[index]
  if (units.length === 1)
    return {
      ...across(side, { from: side.left, to: side.right }),
      top: over,
      bottom: under,
    }
  if (row.stacked) {
    // Each up to the middle of the paper between it and the ones around it.
    const start = row.above[1]
    const height = row.below[0] - start
    const others = units.flatMap((unit) =>
      unit === units[index] ? [] : [unit.box],
    )
    const meet = (from: number, to: number, a: number, b: number) =>
      Math.min(to, b) - Math.max(from, a) > 0.002
    const inColumn = others.filter((one) =>
      meet(one[0], one[2], box[0] - 0.02, box[2] + 0.02),
    )
    const inLine = others.filter((one) => meet(one[1], one[3], box[1], box[3]))
    const upper = inColumn.filter((one) => one[1] < box[1]).map((one) => one[3])
    const lower = inColumn.filter((one) => one[1] > box[1]).map((one) => one[1])
    const before = inLine.filter((one) => one[0] < box[0]).map((one) => one[2])
    const after = inLine.filter((one) => one[0] > box[0]).map((one) => one[0])
    const between = (y: number, other: number) => {
      const at = (y + other) / 2
      return percent(Math.min(Math.max((at - start) / height, 0), 1))
    }
    return {
      ...across(side, {
        from: Math.max(
          side.left,
          box[0] - 0.02,
          ...before.map((one) => (one + box[0]) / 2),
        ),
        to: Math.min(
          side.right,
          box[2] + 0.02,
          ...after.map((one) => (one + box[2]) / 2),
        ),
      }),
      top: upper.length
        ? `calc(${between(box[1], Math.max(...upper))} + 1px)`
        : over,
      bottom: lower.length
        ? `calc(100% - ${between(box[3], Math.min(...lower))} + 1px)`
        : under,
    }
  }
  const before = units[index - 1]?.box
  const after = units[index + 1]?.box
  const from = before
    ? (before[2] + box[0]) / 2
    : Math.max(side.left, box[0] - 0.03)
  const to = after
    ? (box[2] + after[0]) / 2
    : Math.min(side.right, box[2] + 0.03)
  const { left, width } = across(side, { from, to })
  return {
    left: `calc(${left} + 2px)`,
    width: `calc(${width} - 4px)`,
    top: over,
    bottom: under,
  }
}

/** The piece of the page nearest to a point of it. */
export function nearestPart(parts: PageLayout["parts"], x: number, y: number) {
  const away = ([left, top, right, bottom]: Box) =>
    Math.hypot(
      Math.max(left - x, 0, x - right),
      1.33 * Math.max(top - y, 0, y - bottom),
    )
  return parts.reduce(
    (best, { box }, index) =>
      away(box) < away(parts[best].box) ? index : best,
    0,
  )
}
