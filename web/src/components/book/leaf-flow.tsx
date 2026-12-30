import { Fragment } from "react"

import { Icon } from "@/components/app/icon"
import { FigurePanel } from "@/components/book/figure-panel"
import {
  type Shared,
  useLeaf,
  View,
  WIDTH,
} from "@/components/book/leaf-context"
import { Preview } from "@/components/book/preview"
import { QuestionPanel } from "@/components/book/question-panel"
import type { LayoutRow, LayoutRows } from "@/lib/api"
import { type Activity, type Reading, spoken } from "@/lib/library"
import {
  across,
  type Cell,
  cellsOf,
  iconCellsOf,
  isSplit,
  linesOf,
  nearestPart,
  pressOf,
  type Side,
  WHOLE,
} from "@/lib/page-layout"
import { revealed } from "@/lib/practice"
import { cn } from "@/lib/utils"

/** Room a strip takes, as a part of the page's height at the narrowest window. */
const NEED = { wide: [0.05, 0.05], whole: [0.076, 0.04] }
/** From one line of an opening to the next, in pixels. */
const STEP = { wide: 36, whole: 32, bars: 16 }

/** The row of blank paper that is stretched: away from the print on both sides. */
const middle = ([first, last]: [number, number]) => (first + last) / 2 - 0.0003
const half = ([first, last]: [number, number]) => (first + last) / 2

/** The figure a spot is, or is a part of. */
export const figureOf = (reading: Reading, id: string) => {
  const element = reading.get(id)?.element
  return element?.type === "figure_part" ? element.parent_id : id
}

/**
 * One column of the page from `from` to `to`, open where its rows say. An
 * opening uses the blank paper that is there first, and grows by what is missing.
 */
export function Flow({
  rows,
  side,
  from,
  to,
}: {
  rows: LayoutRows
  side: Side
  from: number
  to: number
}) {
  const leaf = useLeaf()
  const { small, layout, figures } = leaf
  const [over, under] = small ? NEED.whole : NEED.wide
  const pieces: React.ReactNode[] = []
  const add = (piece: React.ReactNode) =>
    pieces.push(<Fragment key={pieces.length}>{piece}</Fragment>)

  // The figures of this column, each with its list of parts still to come.
  let waiting = layout.figures.filter(({ id }) => {
    const box = figures.get(id)?.box
    if (small || !box) return false
    const at = (box[0] + box[2]) / 2
    const inside = box[3] > from && box[1] < to
    return inside && at >= side.left && at < side.right
  })
  const lists = (until: number) => {
    for (const { id, cut } of waiting)
      if (cut <= until) add(<FigureList id={id} />)
    waiting = waiting.filter(({ cut }) => cut > until)
  }
  const plain = (top: number, bottom: number) => {
    let at = top
    for (const { cut } of [...waiting].sort((a, b) => a.cut - b.cut)) {
      if (cut <= at || cut >= bottom) continue
      add(<Slice side={side} top={at} bottom={cut} />)
      lists(cut)
      at = cut
    }
    add(<Slice side={side} top={at} bottom={bottom} />)
  }

  let at = from
  rows.forEach((row, index) => {
    if (isSplit(row)) {
      plain(at, row.top)
      add(
        <div data-split className="bk-split">
          {row.columns.map((column) => {
            const place = { from: column.left, to: column.right }
            return (
              <div
                key={column.left}
                className="flex-none"
                style={{ width: across(side, place).width }}
              >
                <Flow
                  rows={column.rows}
                  side={column}
                  from={row.top}
                  to={row.bottom}
                />
              </div>
            )
          })}
        </div>,
      )
      at = row.bottom
      lists(at)
      return
    }
    const place = placed(leaf, row, side)
    const count = linesOf(place.cells)
    const before = rows[index - 1]
    const after = rows[index + 1]
    // Paper between two rows is shared between them.
    const follows =
      before && !isSplit(before) && before.below[0] === row.above[0]
    const shares = after && !isSplit(after) && after.above[0] === row.below[0]
    const start = Math.max(
      at,
      follows ? half(row.above) : row.above[0],
      row.above[1] - over * count,
    )
    const end = Math.max(
      row.below[0],
      Math.min(
        shares ? half(row.below) : row.below[1],
        row.below[0] + under * count,
        to,
      ),
    )
    plain(at, start)
    add(<Row {...place} row={row} side={side} start={start} end={end} />)
    at = end
    lists(at)
  })
  plain(at, to)
  lists(1)
  return pieces
}

type RowProps = {
  row: LayoutRow
  side: Side
  units: Activity[]
  /** Where each stands in the opening. */
  cells: Cell[]
  numbered: boolean
}

function placed({ units: all, small }: Shared, row: LayoutRow, side: Side) {
  const units = row.units.flatMap((id) => all.get(id) ?? [])
  return { units, ...(small ? iconCellsOf : cellsOf)(row, units, side) }
}

/** A piece of the page as it is printed. */
function Slice({
  side,
  top,
  bottom,
  children,
}: {
  side: Side
  top: number
  bottom: number
  children?: React.ReactNode
}) {
  if (bottom - top <= 0.0003) return null
  return (
    <div data-slice={`${top} ${bottom}`} className="bk-row">
      <View box={[side.left, top, side.right, bottom]} />
      {children}
      <FigureHits side={side} top={top} bottom={bottom} />
    </div>
  )
}

/** An opening above, the print, an opening below, and what is open under it. */
function Row({
  start,
  end,
  ...props
}: RowProps & { start: number; end: number }) {
  const { row, side, units, cells } = props
  const { small, open, groups, reading, exam } = useLeaf()
  const lines = { "--lines": linesOf(cells) } as React.CSSProperties
  const solved = units.filter(({ id }) => reading.get(id)?.element.solution)
  const paper = (at: number) => (
    <View
      box={[side.left, at, side.right, at]}
      className="bk-paper"
      stretched
    />
  )
  const branches = units.map(({ id }) => groups.get(id)).find((one) => one)
  const last = branches?.at(-1)
  return (
    <>
      <div className="bk-gap bk-over bk-gap-held" style={lines}>
        {paper(middle(row.above))}
        <Slice side={side} top={start} bottom={row.above[1]} />
        <div className="bk-line">
          <Doors {...props} />
        </div>
      </div>
      <Slice side={side} top={row.above[1]} bottom={row.below[0]}>
        {small ? <Zooms {...props} /> : <Hits {...props} />}
      </Slice>
      <div
        className={cn("bk-gap bk-under", solved.length > 0 && "bk-gap-held")}
        style={lines}
      >
        <Slice side={side} top={row.below[0]} bottom={end} />
        {solved.length > 0 && (
          <>
            {paper(middle(row.below))}
            <div className="bk-line">
              {small ? <Bars {...props} /> : <Rests {...props} />}
            </div>
          </>
        )}
      </div>
      {!small &&
        solved
          .filter(({ id }) => open.includes(id))
          .map((unit) => (
            <QuestionPanel key={unit.id} unit={unit} named={units.length > 1} />
          ))}
      {!small && !exam && branches && last && (
        <div className="bk-gap bk-under bk-gap-held">
          {paper(middle(row.below))}
          <div className="bk-line">
            <InCell
              cell={{
                from: last.rtl ? side.left : cells[0].from,
                to: last.rtl ? last.box[2] : side.right,
                line: 0,
              }}
              side={side}
              rtl={last.rtl}
              step={0}
            >
              <AllKey group={branches} className="bk-key" />
            </InCell>
          </div>
        </div>
      )}
    </>
  )
}

/** The place of one unit in its line of the opening. */
function InCell({
  cell,
  side,
  rtl,
  step,
  children,
}: {
  cell: Cell
  side: Side
  rtl: boolean
  step: number
  children: React.ReactNode
}) {
  return (
    <div
      className={cn("bk-cell", rtl && "bk-cell-rtl")}
      style={{ ...across(side, cell), top: cell.line * step }}
    >
      {children}
    </div>
  )
}

/** What to call one of several that share an opening. */
const numberOf = ({ number }: Activity, index: number) =>
  number
    ? `${/^\d/.test(number) ? "السؤال" : "الفرع"} ${number}`
    : `البند ${index + 1}`

/** The two buttons, always there above every example part and question (D253). */
function Doors({ side, units, cells, numbered }: RowProps) {
  const { small } = useLeaf()
  return units.map((unit, index) => (
    <InCell
      key={unit.id}
      cell={cells[index]}
      side={side}
      rtl={unit.rtl || numbered}
      step={small ? STEP.whole : STEP.wide}
    >
      {numbered && (
        <span aria-hidden="true" data-name className="bk-name">
          {small ? (unit.number ?? index + 1) : numberOf(unit, index)}
        </span>
      )}
      <Pair unit={unit} look={small ? "icon" : "thin"} />
    </InCell>
  ))
}

const DOORS = [
  { door: "video", label: "فيديو الشرح", icon: "play" },
  { door: "sheet", label: "MathLab", icon: "pen" },
] as const

export function Pair({
  unit,
  look,
}: {
  unit: Activity
  /** Words, icons, or both in the larger view. */
  look: "thin" | "icon" | "full"
}) {
  const { onVideo, onSheet, stay, open } = useLeaf()
  return (
    <>
      <span data-pair={unit.id} data-kind={unit.kind} className="contents">
        {DOORS.map(({ door, label, icon }) => (
          <button
            key={door}
            type="button"
            data-open={door}
            aria-label={`${label}، ${spoken(unit.name)}`}
            onClick={() => (door === "video" ? onVideo : onSheet)(unit.id)}
            className={cn(
              "app-key",
              look !== "full" && "bk-key",
              look === "icon" && "bk-key-icon",
            )}
          >
            {look !== "thin" && <Icon name={icon} />}
            {look !== "icon" && <bdi>{label}</bdi>}
          </button>
        ))}
      </span>
      {stay === unit.id && open.length === 0 && (
        <span data-stay className="bk-stay">
          توقفت هنا
        </span>
      )}
    </>
  )
}

/** A question is pressed on the page itself. Those the book solves are not. */
function Hits({ row, side, units }: RowProps) {
  const { reading } = useLeaf()
  return units.map(
    (unit, index) =>
      reading.get(unit.id)?.element.solution && (
        <Hit
          key={unit.id}
          unit={unit}
          style={pressOf(row, units, index, side, ["-2px", "-2px"])}
        />
      ),
  )
}

export function Hit({
  unit,
  style,
  children,
}: {
  unit: Activity
  style?: React.CSSProperties
  children?: React.ReactNode
}) {
  const { reading, open, press } = useLeaf()
  const words = reading.get(unit.id)?.element.text
  return (
    <button
      type="button"
      data-spot={unit.id}
      aria-expanded={open.includes(unit.id)}
      // LaTeX read aloud says nothing, so a formula is left to the picture.
      aria-label={
        words && !words.includes("$")
          ? `${spoken(unit.name)}. ${words}`
          : spoken(unit.name)
      }
      onClick={() => press(unit.id)}
      className="bk-hit"
      style={style}
    >
      {children}
    </button>
  )
}

/** Under each question at rest: its solution, blurred, and the hint beside it. */
function Rests({ side, units, cells, numbered }: RowProps) {
  const { reading, open, ask, exam } = useLeaf()
  return units.map((unit, index) => {
    const solution = reading.get(unit.id)?.element.solution
    // An exam began in another tab: what was read before it stays closed.
    if (!solution || exam) return null
    const name = spoken(unit.name)
    return (
      <InCell
        key={unit.id}
        cell={cells[index]}
        side={side}
        rtl={unit.rtl || numbered}
        step={STEP.wide}
      >
        {numbered && (
          <span aria-hidden="true" data-name className="bk-name">
            {unit.number ?? index + 1}
          </span>
        )}
        <div
          data-rest={unit.id}
          className={cn("bk-rest", open.includes(unit.id) && "invisible")}
        >
          <button
            type="button"
            data-show
            aria-label={`إظهار الحل، ${name}`}
            onClick={() => ask(unit.id, "solution")}
            className="bk-show"
          >
            إظهار الحل
            <Preview solution={solution} />
          </button>
          <button
            type="button"
            data-more
            aria-label={`تلميح، ${name}`}
            onClick={() => ask(unit.id, "hint")}
            className="app-key bk-key"
          >
            تلميح
          </button>
        </div>
      </InCell>
    )
  })
}

/** One key for the solutions of all the branches of a question (D18). */
export function AllKey({
  group,
  className,
}: {
  group: Activity[]
  className?: string
}) {
  const { open, showAll } = useLeaf()
  const shown = revealed.use()
  const all = group.every(({ id }) => open.includes(id) && shown.has(id))
  const branches =
    { 2: "الفرعين", 3: "الفروع الثلاثة" }[group.length] ?? "الفروع"
  return (
    <button
      type="button"
      data-all
      aria-pressed={all}
      onClick={() => showAll(group)}
      className={cn("app-key", className)}
    >
      {all ? "إغلاق حل الفروع" : `إظهار حل ${branches}`}
    </button>
  )
}

/** The figures whose parts are listed by name answer a press too. */
function FigureHits({
  side,
  top,
  bottom,
}: {
  side: Side
  top: number
  bottom: number
}) {
  const { small, figures, open, reading, press } = useLeaf()
  if (small) return null
  const height = bottom - top
  return [...figures.values()].map(({ id, name, box }) => {
    // Cut in two by an opening, it is pressed on the piece its middle is in.
    const x = (box[0] + box[2]) / 2
    const y = (box[1] + box[3]) / 2
    if (y < top || y >= bottom || x < side.left || x >= side.right) return null
    const from = Math.max(box[1], top)
    const to = Math.min(box[3], bottom)
    return (
      <button
        key={id}
        type="button"
        data-spot={id}
        aria-expanded={open.some((one) => figureOf(reading, one) === id)}
        aria-label={spoken(name)}
        onClick={() => press(id)}
        className="bk-hit"
        style={{
          ...across(side, { from: box[0], to: box[2] }),
          top: `${(100 * (from - top)) / height}%`,
          height: `${(100 * (to - from)) / height}%`,
        }}
      />
    )
  })
}

/** Under a figure, once it is pressed: its parts by name. */
export function FigureList({ id }: { id: string }) {
  const { open, reading } = useLeaf()
  const spot = open.find((one) => figureOf(reading, one) === id)
  return spot && <FigurePanel spot={spot} figureId={id} />
}

/** The whole page on a phone. A press anywhere opens the nearest piece larger. */
export function WholePage() {
  const { layout, height, goTo } = useLeaf()
  return (
    // biome-ignore lint/a11y/noStaticElementInteractions: every question has a button of its own, and «مكبّرة» opens the rest.
    // biome-ignore lint/a11y/useKeyWithClickEvents: the same.
    <div
      className="bk-whole"
      onClick={(event) => {
        const target = event.target as Element
        const slice = target.closest<SVGSVGElement>("svg.bk-slice")
        if (!slice || layout.parts.length === 0) return
        const box = slice.getBoundingClientRect()
        const view = slice.viewBox.baseVal
        const x = view.x + ((event.clientX - box.left) / box.width) * view.width
        const y =
          view.y + ((event.clientY - box.top) / box.height) * view.height
        goTo(nearestPart(layout.parts, x / WIDTH, y / height))
      }}
    >
      <Flow rows={layout.rows} side={WHOLE} from={0} to={1} />
    </div>
  )
}

/** On the whole page a question with its bar is one target: it opens larger. */
function Zooms({ row, side, units }: RowProps) {
  const { layout, goTo, reading } = useLeaf()
  // Down over the bars, where the row has any: else the next one begins there.
  const under = units.some(({ id }) => reading.get(id)?.element.solution)
    ? "-15px"
    : "0px"
  return units.map((unit, index) => (
    <button
      key={unit.id}
      type="button"
      data-zoom={unit.id}
      aria-label={`كبّر ${spoken(unit.name)}`}
      onClick={() =>
        goTo(layout.parts.findIndex((part) => part.unit === unit.id))
      }
      className="bk-zoom"
      style={pressOf(row, units, index, side, ["0px", under])}
    />
  ))
}

/** The solutions as thin bars, to be seen there. The question above opens them. */
function Bars({ row, side, units, cells, numbered }: RowProps) {
  const { reading } = useLeaf()
  return units.map((unit, index) => {
    const solution = reading.get(unit.id)?.element.solution
    if (!solution) return null
    const { from, to, line } = numbered
      ? cells[index]
      : { from: unit.box[0], to: unit.box[2], line: 0 }
    const width = Math.min(to - from - (row.stacked ? 0.03 : 0), 0.4)
    const left = unit.rtl || row.stacked ? to - width : from
    return (
      <Preview
        key={unit.id}
        solution={solution}
        style={{
          ...across(side, { from: left, to: left + width }),
          top: line * STEP.bars,
        }}
      />
    )
  })
}
