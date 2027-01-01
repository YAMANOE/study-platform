import type { BookElement, Box } from "@/lib/api"
import { type Activity, activitiesOf, type Reading } from "@/lib/library"
import { flatRows } from "@/lib/page-layout"

/**
 * What the open book knows of one page (board J96): the things to work on with
 * their places, the examples they belong to, and what comes after an example.
 * All of it is in the page the reader gets anyway.
 */

/** An example part or a question, where it is printed on this page. */
export type Unit = Activity & {
  /** Its turn on the page, from 1: some books print no number. */
  turn: number
  /** The example it belongs to, by its id on this page. */
  example?: string
  /** The rest of what began on the page before: its keys are there. */
  tail: boolean
  solved: boolean
  /** The printed steps, as bands of the page. */
  steps: Box[]
}

/** Something to go on with: a page, and what to look at on it. */
export type Onward = { id: string; page: number; label?: string }

export type Example = {
  id: string
  /** Where it starts: one id for it on all of its pages. */
  root: string
  /** «مثال 3». */
  label: string
  units: Unit[]
  top: number
  /** The page it began on, when that is an earlier one. */
  from?: Onward
  /** The page it goes on to. */
  to?: Onward
  /** How many steps of it stand on the page before. */
  before: number
  /** The book's own question right after it, «أتحقَّق من فهمي». */
  check?: Onward
  /** What comes next in the lesson. Left out: turn the page. */
  after?: Onward
}

export type ReaderPage = {
  units: Unit[]
  examples: Example[]
  /** The questions, in the rows the page prints them in. */
  rows: Unit[][]
  /** Branches of one question that each have a solution (D18). */
  groups: Unit[][]
  /** The left and right edge of its words, without the notes beside them. */
  text: [number, number]
}

/** A part of an example stands for the whole of it too. */
export const isWithin = (id: string, whole: string) =>
  id === whole || id.startsWith(`${whole}.`)

/** `BOOK/p009/ex1` is on sheet 9. */
export const sheetOf = (id: string) =>
  Number(id.match(/\/p(\d+)\//)?.[1] ?? Number.NaN)

const plain = (text = "") => text.replace(/[\u064b-\u0652\u0670]/g, "")
/** «أتحقَّق من فهمي», «أتحقّق», «أتحقّق من تعلّمي». */
const isCheck = (label?: string) => plain(label).startsWith("أتحقق")

export function readerPage(
  reading: Reading,
  previous?: Reading,
  next?: Reading,
): ReaderPage {
  const rows = flatRows(reading.page.layout?.rows ?? [])
  const units = unitsOf(reading)
  const byId = new Map(units.map((unit) => [unit.id, unit]))
  const later = next ? unitsOf(next).filter(({ tail }) => !tail) : []
  const place = (reading: Reading, unit?: Unit): Onward | undefined =>
    unit && {
      id: unit.id,
      page: reading.page.page,
      label: reading.label(unit.id),
    }

  const found = new Map<string, Unit[]>()
  for (const unit of units)
    if (unit.example)
      found.set(unit.example, [...(found.get(unit.example) ?? []), unit])

  const examples = [...found].map(([id, own]): Example => {
    const element = reading.get(id)?.element as BookElement
    const root = reading.start(id)
    const to = reading.page.relations.find(
      ({ type, source }) => type === "continues_on_next_page" && source === id,
    )?.target
    const last = units.lastIndexOf(own[own.length - 1])
    const order = [
      ...units.slice(last + 1).map((unit) => place(reading, unit)),
      ...later.map((unit) => next && place(next, unit)),
    ].filter((one) => one !== undefined)
    const first = order[0]
    const check =
      !to && first && isCheck(first.label) && !isExampleId(first.id, reading)
        ? first
        : undefined
    return {
      id,
      root,
      label: shortLabel(reading.label(id)) ?? "مثال",
      units: own,
      top: element.bbox[1],
      from: root === id ? undefined : { id: root, page: sheetOf(root) },
      to: to ? { id: to, page: sheetOf(to) } : undefined,
      before:
        root === id || !previous
          ? 0
          : unitsOf(previous)
              .filter(({ example }) => example === root)
              .reduce((sum, { steps }) => sum + steps.length, 0),
      check,
      after: check
        ? order.find((one) => !sameBox(one.id, check.id))
        : first && !to
          ? first
          : undefined,
    }
  })

  const listed = new Set<string>()
  const printed = rows
    .map(({ units: ids }) => ids.flatMap((id) => byId.get(id) ?? []))
    .map((row) => {
      for (const { id } of row) listed.add(id)
      return row
    })
    .filter((row) => row.length > 0)
  for (const unit of units) if (!listed.has(unit.id)) printed.push([unit])

  return {
    units,
    examples,
    rows: printed,
    groups: groupsOf(reading, units),
    text: textOf(reading, units),
  }
}

function textOf(reading: Reading, units: Unit[]): [number, number] {
  const boxes = units.length
    ? units.map(({ box }) => box)
    : reading.elements
        .filter(({ element: { type, bbox } }) =>
          type === "figure_part" || type === "heading"
            ? false
            : bbox[3] - bbox[1] > 0.008,
        )
        .map(({ element }) => element.bbox)
  if (boxes.length === 0) return [0, 1]
  // Beside the parts of an example are its keys and its line.
  const air = units.length === 0 ? 0.02 : units[0].example ? 0.09 : 0.03
  return [
    Math.max(0, Math.min(...boxes.map(([left]) => left)) - air),
    Math.min(1, Math.max(...boxes.map(([, , right]) => right)) + 0.02),
  ]
}

const shortLabel = (label?: string) => label?.replace(/\s*:.*/s, "")
/** Two questions of one box. */
const sameBox = (a: string, b: string) =>
  a.replace(/\.[^./]+$/, "") === b.replace(/\.[^./]+$/, "")
const isExampleId = (id: string, reading: Reading) =>
  !!reading.get(id) && reading.isExample(id)

/** In the order the page is read: a row from the left, as its numbers go. */
function unitsOf(reading: Reading): Unit[] {
  const all = activitiesOf(reading)
  const byId = new Map(all.map((one) => [one.id, one]))
  const ids = reading.page.layout
    ? flatRows(reading.page.layout.rows).flatMap(({ units }) => units)
    : all
        .filter(({ id }) => reading.childrenOf(id, "question").length === 0)
        .map(({ id }) => id)
  return ids.flatMap((id, index) => {
    const one = byId.get(id)
    if (!one) return []
    const example = reading
      .chain(id)
      .find(({ element }) => element.type === "example")?.element.id
    return [
      {
        ...one,
        turn: index + 1,
        example,
        tail: reading.start(id) !== id,
        solved: !!reading.get(id)?.element.solution,
        steps: example ? stepsOf(reading, id, one.box) : [],
      },
    ]
  })
}

/** A line of a step ends where the next begins. */
function stepsOf(reading: Reading, id: string, box: Box): Box[] {
  const tops: number[] = []
  const starts = reading
    .childrenOf(id, "solution_step")
    .filter(({ page }) => page === reading.page)
    .map(({ element }) => element.bbox[1])
    .sort((a, b) => a - b)
  for (const top of starts)
    if (tops.length === 0 || top - tops[tops.length - 1] > 0.016) tops.push(top)
  return tops.map((top, index) => [
    Math.max(0, box[0] - 0.008),
    top - 0.004,
    Math.min(1, box[2] + 0.004),
    (tops[index + 1] ?? box[3] + 0.008) - 0.004,
  ])
}

function groupsOf(reading: Reading, units: Unit[]) {
  const byParent = new Map<string, Unit[]>()
  for (const unit of units) {
    const parent = reading.get(unit.id)?.element.parent_id
    if (!unit.solved || !parent || !/^\p{L}$/u.test(unit.number ?? "")) continue
    byParent.set(parent, [...(byParent.get(parent) ?? []), unit])
  }
  return [...byParent.values()].filter((group) => group.length > 1)
}
