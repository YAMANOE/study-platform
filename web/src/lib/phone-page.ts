import type { BlankRows, LayoutRow, LayoutRows } from "@/lib/api"
import { isSplit, type Side, WHOLE } from "@/lib/page-layout"
import type { Example, ReaderPage, Unit } from "@/lib/reader-page"

/**
 * The open book on a phone. A key of 44 pixels finds no room on a page as wide
 * as a hand, so the page opens at its own blank rows by what is missing, and
 * the keys stand in the opening. Everything here is in pixels of the screen.
 */

/** One line of keys in an opening. */
export type Line =
  | { kind: "goneOn" | "goesOn"; example: Example }
  | { kind: "start"; example: Example; icons: boolean }
  | { kind: "end"; example: Example; lines: number }
  /** All the keys of one, with its number where the place does not say whose. */
  | { kind: "all"; unit: Unit; named: boolean; short: boolean }
  /** Two of its keys, where a column is too narrow for four. */
  | { kind: "doors" | "help"; unit: Unit; named: boolean }
  /** Those of a row, each over or under its own question. */
  | {
      kind: "row"
      what: "doors" | "help"
      cells: { unit: Unit; left: number; width: number }[]
    }

export type Piece = { left: number; top: number; width: number; height: number }
export type Slice = Piece & { side: Side; from: number; to: number }
export type Opening = Piece & {
  side: Side
  /** The blank row that is stretched. */
  row: number
  lines: { line: Line; top: number; height: number }[]
  /** Where its lines begin and end, in pixels from its left. */
  from: number
  to: number
}
export type PhonePage = {
  height: number
  slices: Slice[]
  openings: Opening[]
}

/** A line of keys, with a little air. */
export const LINE = 46

type Cut = {
  y: number
  /** How much of the page is blank there. */
  blank: number
  count: number
  order: number
  line: Line
  right?: number
}

export function phonePage(
  page: ReaderPage,
  rows: LayoutRows,
  /** The blank rows over the title of an example, where they are known. */
  over: Record<string, BlankRows | undefined>,
  width: number,
  ratio: number,
): PhonePage {
  const tall = width * ratio
  const slices: Slice[] = []
  const openings: Opening[] = []
  const byId = new Map(page.units.map((unit) => [unit.id, unit]))
  /** What no column has room for: it stands under them, across the page. */
  let late: Cut[] = []

  const flow = (
    rows: LayoutRows,
    side: Side,
    from: number,
    to: number,
    start: number,
  ): number => {
    const left = side.left * width
    const across = (side.right - side.left) * width
    let at = from
    let top = start
    const slice = (until: number) => {
      if (until - at <= 0.0003) return
      const height = (until - at) * tall
      slices.push({
        side,
        from: at,
        to: until,
        left,
        top,
        width: across,
        height,
      })
      at = until
      top += height
    }
    const single = rows.filter((row) => !isSplit(row)) as LayoutRow[]
    const cuts = single
      .flatMap((row) => cutsOf(row, side, across))
      .sort((a, b) =>
        Math.abs(a.y - b.y) < 0.004 ? a.order - b.order : a.y - b.y,
      )
    // What falls in one stretch of blank paper opens it once.
    const groups: { y: number; blank: number; cuts: Cut[] }[] = []
    for (const cut of cuts) {
      const last = groups[groups.length - 1]
      if (last && Math.abs(last.y - cut.y) < 0.004) {
        last.cuts.push(cut)
        last.blank = Math.max(last.blank, cut.blank)
      } else groups.push({ y: cut.y, blank: cut.blank, cuts: [cut] })
    }
    const splits = rows.filter(isSplit)
    const open = ({ y, blank, cuts }: (typeof groups)[number]) => {
      slice(Math.max(at, Math.min(y, to)))
      const count = cuts.reduce((sum, one) => sum + one.count, 0)
      const need = count * LINE + 4
      const height = Math.max(6, need - blank * tall * 0.85)
      let next = top + height / 2 - (count * LINE) / 2
      openings.push({
        side,
        row: y,
        left,
        top,
        width: across,
        height,
        from: side === WHOLE ? 0.06 * width : 8,
        to:
          side === WHOLE
            ? Math.min(0.94, ...cuts.flatMap(({ right }) => right ?? [])) *
              width
            : across - 4,
        lines: cuts.map(({ line, count }) => {
          const own = { line, top: next, height: count * LINE }
          next += own.height
          return own
        }),
      })
      top += height
    }
    const all = [
      ...groups.map((group) => ({ y: group.y, run: () => open(group) })),
      ...splits.map((split) => ({
        y: split.top,
        run: () => {
          slice(split.top)
          const ends = split.columns.map((column) =>
            flow(column.rows, column, split.top, split.bottom, top),
          )
          top = Math.max(...ends)
          // The shorter column ends in blank paper of its own.
          split.columns.forEach((column, index) => {
            if (top - ends[index] < 1) return
            openings.push({
              side: column,
              row: split.bottom - 0.0006,
              left: column.left * width,
              top: ends[index],
              width: (column.right - column.left) * width,
              height: top - ends[index],
              from: 0,
              to: 0,
              lines: [],
            })
          })
          at = split.bottom
          if (side !== WHOLE || late.length === 0) return
          open({ y: split.bottom, blank: 0, cuts: late })
          late = []
        },
      })),
    ].sort((a, b) => a.y - b.y)
    for (const { run } of all) run()
    slice(to)
    return top
  }

  const cutsOf = (row: LayoutRow, side: Side, across: number): Cut[] => {
    const units = row.units.flatMap((id) => byId.get(id) ?? [])
    const cuts: Cut[] = []
    const blank = ([from, to]: BlankRows) => to - from
    const middle = ([from, to]: BlankRows) => (from + to) / 2
    const above = { y: middle(row.above), blank: blank(row.above), order: 1 }
    const below = { y: middle(row.below), blank: blank(row.below), order: 0 }
    /** A column too narrow for two words. */
    const slim = across < 200
    // The side of a frame goes on through the opening, and no key lies on it.
    const frame = row.frame ? row.frame - 0.014 : undefined
    const room = frame ? (frame - 0.06) * width : across

    for (const example of page.examples) {
      const own = units.filter((unit) => unit.example === example.id)
      if (own.length === 0) continue
      const right = Math.min(
        frame ?? 1,
        Math.max(0.68, ...example.units.map(({ box }) => box[2])),
      )
      const first = own.includes(example.units[0])
      const last = own.includes(example.units[example.units.length - 1])
      const line = (line: Line, place: typeof above, count = 1) =>
        cuts.push({ ...place, line, count, right })
      if (first && example.from) line({ kind: "goneOn", example }, above)
      else if (first) {
        const paper = over[example.id]
        line(
          { kind: "start", example, icons: slim },
          paper ? { y: middle(paper), blank: blank(paper), order: 1 } : above,
        )
      }
      const others = own.filter(
        (unit) => !unit.tail && (unit !== example.units[0] || !!example.from),
      )
      if (others.length === 1 && row.units.length === 1 && !slim)
        line(
          { kind: "all", unit: others[0], named: false, short: false },
          above,
        )
      else if (others.length > 0)
        line(
          {
            kind: "row",
            what: "doors",
            cells: cellsOf(units, side, across, frame).filter(({ unit }) =>
              others.includes(unit),
            ),
          },
          above,
        )
      if (last && example.to) line({ kind: "goesOn", example }, below)
      else if (last) {
        const lines = !slim && Math.min(across, room) < 275 ? 3 : 2
        if (slim)
          late.push({
            ...below,
            line: { kind: "end", example, lines },
            count: lines,
          })
        else line({ kind: "end", example, lines }, below, lines)
      }
    }

    const questions = units.filter(({ example, tail }) => !example && !tail)
    if (questions.length === 0) return cuts
    const several = questions.length > 1
    const far = questions[0].box[1] - row.above[1] > 0.045
    const place = far ? below : above
    const each =
      (frame ? (frame - side.left) * width : across) / questions.length
    if (far || row.stacked || !several || each < 91) {
      questions.forEach((unit) => {
        // In words as far as they fit in a line, and else on two.
        if (!slim && (!unit.solved || room >= (several ? 325 : 248)))
          cuts.push({
            ...place,
            count: 1,
            right: frame,
            line: {
              kind: "all",
              unit,
              named: several,
              short: unit.solved && (several || room < 335),
            },
          })
        else
          for (const kind of unit.solved
            ? (["doors", "help"] as const)
            : (["doors"] as const))
            cuts.push({
              ...place,
              count: 1,
              right: frame,
              line: { kind, unit, named: several && kind === "doors" },
            })
      })
      return cuts
    }
    const cells = cellsOf(questions, side, across, frame)
    cuts.push({
      ...above,
      count: 1,
      line: { kind: "row", what: "doors", cells },
    })
    const solved = cells.filter(({ unit }) => unit.solved)
    if (solved.length > 0)
      cuts.push({
        ...below,
        count: 1,
        line: { kind: "row", what: "help", cells: solved },
      })
    return cuts
  }

  return { height: flow(rows, WHOLE, 0, 1, 0), slices, openings }
}

/** Two keys of 44 want their room: neighbours move aside for each other. */
function cellsOf(
  units: Unit[],
  side: Side,
  across: number,
  frame = side.right,
) {
  const wide = side.right - side.left
  const edge = (x: number) => ((x - side.left) / wide) * across
  const starts = units.map(({ box }, index) =>
    index
      ? edge((units[index - 1].box[2] + box[0]) / 2)
      : Math.max(4, edge(box[0] - 0.03)),
  )
  const last = Math.min(across - 3, edge(frame))
  const room = Math.min(94, last / units.length - 1)
  for (let index = 1; index < starts.length; index += 1)
    starts[index] = Math.max(starts[index], starts[index - 1] + room)
  let end = last
  for (let index = starts.length - 1; index >= 0; index -= 1) {
    starts[index] = Math.max(2, Math.min(starts[index], end - room))
    end = starts[index]
  }
  return units.map((unit, index) => ({
    unit,
    left: starts[index],
    width: (starts[index + 1] ?? last) - starts[index],
  }))
}

/** Where a point of the page is on the screen. The lower one, where it opens. */
export function onScreen(
  { slices }: PhonePage,
  x: number,
  y: number,
  /** At an opening: above it, and not under it. */
  over = false,
) {
  const own = slices.filter(({ side }) => x >= side.left && x <= side.right)
  const found = over
    ? own.find(({ from, to }) => y >= from && y <= to)
    : own.filter(({ from, to }) => y >= from && y <= to).at(-1)
  const slice = found ?? own[own.length - 1]
  if (!slice) return 0
  return (
    slice.top +
    ((Math.min(Math.max(y, slice.from), slice.to) - slice.from) /
      (slice.to - slice.from)) *
      slice.height
  )
}
