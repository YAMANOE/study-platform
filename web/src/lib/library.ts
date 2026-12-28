import { type QueryClient, queryOptions } from "@tanstack/react-query"

import {
  type Book,
  type BookElement,
  type BookPage,
  type Box,
  getBookPage,
  getBooks,
  getLessons,
} from "@/lib/api"

export const booksQuery = queryOptions({
  queryKey: ["books"],
  queryFn: getBooks,
})

export const lessonsQuery = (bookId: string) =>
  queryOptions({
    queryKey: ["books", bookId, "lessons"],
    queryFn: () => getLessons(bookId),
  })

export const bookPageQuery = (bookId: string, page: number) =>
  queryOptions({
    queryKey: ["books", bookId, "pages", page],
    queryFn: () => getBookPage(bookId, page),
    staleTime: 10 * 60_000,
  })

export async function loadLibrary(queryClient: QueryClient) {
  const books = await queryClient.ensureQueryData(booksQuery)
  await Promise.all(
    books.map(({ id }) => queryClient.ensureQueryData(lessonsQuery(id))),
  )
}

export const BOOK_KIND: Record<Book["kind"], string> = {
  student_book: "كتاب الطالب",
  workbook: "كتاب التمارين",
}

/** DESIGN.md: a subject's colour always comes with the subject's name. */
export function subjectColours(title: string) {
  const found = SUBJECTS.find(([name]) => title.includes(name))
  return found?.[1] ?? "bg-brand-tint text-brand-link"
}

const SUBJECTS: [string, string][] = [
  ["العربية", "bg-arabic-tint text-arabic-text"],
  ["الرياضيات", "bg-math-tint text-math-text"],
  ["الإسلامية", "bg-islamic-tint text-islamic-text"],
  ["تاريخ", "bg-history-tint text-history-text"],
  ["الفيزياء", "bg-physics-tint text-physics-text"],
  ["الكيمياء", "bg-chemistry-tint text-chemistry-text"],
  ["الإنجليزي", "bg-english-tint text-english-text"],
  ["الأحياء", "bg-biology-tint text-biology-text"],
  ["المهارات الرقمية", "bg-digital-tint text-digital-text"],
]

/** The part of an element's id that its address needs: `BOOK/p104/ex1` → `ex1`. */
export const elementKey = (id: string) => id.slice(id.lastIndexOf("/") + 1)

/** An element together with the page it is printed on. */
export type Placed = { element: BookElement; page: BookPage }

/**
 * One page with the pages beside it. A solved example often starts on one page
 * and ends on the next, and its steps are read as one solution.
 */
export class Reading {
  private readonly byId = new Map<string, Placed>()
  private readonly children = new Map<string, Placed[]>()

  constructor(
    readonly page: BookPage,
    private readonly previous?: BookPage,
    private readonly next?: BookPage,
  ) {
    for (const each of [previous, page, next]) {
      const ordered = [...(each?.elements ?? [])].sort(
        (a, b) => a.reading_order - b.reading_order,
      )
      for (const element of ordered) {
        const placed = { element, page: each as BookPage }
        this.byId.set(element.id, placed)
        if (!element.parent_id) continue
        const siblings = this.children.get(element.parent_id)
        if (siblings) siblings.push(placed)
        else this.children.set(element.parent_id, [placed])
      }
    }
  }

  get(id: string) {
    return this.byId.get(id)
  }

  /** The elements printed on the open page, in reading order. */
  get elements() {
    return [...this.byId.values()].filter(({ page }) => page === this.page)
  }

  childrenOf(id: string, type: string) {
    return (this.children.get(id) ?? []).filter(
      ({ element }) => element.type === type,
    )
  }

  /** The element and the ones around it, outermost first. */
  chain(id: string): Placed[] {
    const chain: Placed[] = []
    for (let at = this.get(id); at; ) {
      chain.unshift(at)
      const parent = at.element.parent_id
      at = parent ? this.get(parent) : undefined
    }
    return chain
  }

  /** The same example or question on the page before, itself, the page after. */
  parts(id: string): Placed[] {
    const continues = (page?: BookPage) =>
      (page?.relations ?? []).filter(
        ({ type }) => type === "continues_on_next_page",
      )
    const before = continues(this.previous).find(({ target }) => target === id)
    const after = continues(this.page).find(({ source }) => source === id)
    return [before?.source, id, after?.target]
      .map((one) => (one ? this.get(one) : undefined))
      .filter((one) => one !== undefined)
  }

  steps(id: string) {
    return this.parts(id).flatMap(({ element }) =>
      this.childrenOf(element.id, "solution_step"),
    )
  }

  /** The numbered questions of an example, wherever they are printed. */
  questions(id: string) {
    return this.parts(id).flatMap(({ element }) =>
      this.childrenOf(element.id, "question"),
    )
  }

  result(id: string) {
    return this.parts(id)
      .filter(({ element }) => element.result)
      .at(-1)
  }

  /** What to read before solving: the shared text first, then the question. */
  statement(id: string): Placed[] {
    return this.chain(id).flatMap(({ element }) => {
      const written = this.parts(element.id).find((one) => one.element.text)
      return written ? [written] : []
    })
  }

  figures(id: string): Placed[] {
    const ids = new Set(
      this.chain(id).flatMap(({ element }) =>
        this.parts(element.id).map((one) => one.element.id),
      ),
    )
    const used = [this.previous, this.page, this.next]
      .flatMap((page) => page?.relations ?? [])
      .filter(({ type, source }) => type === "uses_figure" && ids.has(source))
      .map(({ target }) => this.get(target))
    return [...new Set(used)].filter((one) => one !== undefined)
  }

  /** The printed words that name the element: «مثال 1», «أتحقَّق من فهمي». */
  label(id: string): string | undefined {
    for (const { element } of this.chain(id).reverse()) {
      // What this very page prints comes before the page it continues.
      if (element.printed_label) return element.printed_label
      for (const part of this.parts(element.id)) {
        if (part.element.printed_label) return part.element.printed_label
      }
    }
    return undefined
  }

  isExample(id: string) {
    return this.chain(id).some(({ element }) => element.type === "example")
  }
}

export type Spot = {
  id: string
  kind: "example" | "practice" | "part"
  /** What the tint covers and the finger aims at. */
  box: Box
  /** The accessible name, from the printed label where there is one. */
  name: string
  /** Where the page opens, as a fraction of its height. */
  cut: number
  /** Where beside the box its marker covers no print. */
  marker: "right" | "left" | "low"
}

type FoundSpot = Omit<Spot, "marker">

/** Below this share of the page height nothing useful is left to tap. */
const LEAST_STRIP = 0.012

/** Everything on the page that answers a tap, in reading order. */
export function spotsOf(reading: Reading): Spot[] {
  const cut = cutter(reading)
  const spots: FoundSpot[] = []
  let heading = ""
  for (const { element } of reading.elements) {
    const { id, type, bbox } = element
    // The lesson's own title names no question in particular.
    if (type === "heading")
      heading = element.level === 1 ? "" : (element.text ?? "")
    if (type === "example") {
      const [x0, y0, x1, y1] = bbox
      const first = reading
        .childrenOf(id, "question")
        .reduce((top, one) => Math.min(top, one.element.bbox[1]), 1)
      const bottom = Math.min(y1, first)
      if (bottom - y0 < LEAST_STRIP) continue
      const box: Box = [x0, y0, x1, bottom]
      const name = reading.label(id) ?? "مثال"
      spots.push({ id, kind: "example", box, name, cut: cut(bottom) })
    } else if (
      type === "question" ||
      (type === "practice" &&
        reading.childrenOf(id, "question").length === 0 &&
        reading.childrenOf(id, "practice").length === 0)
    ) {
      const example = reading.isExample(id)
      const label = reading.label(id) ?? (example ? "مثال" : heading)
      const number = element.number && `السؤال ${element.number}`
      spots.push({
        id,
        kind: example ? "example" : "practice",
        box: bbox,
        name: [label, number].filter(Boolean).join("، ") || "سؤال",
        cut: cut(bbox[3]),
      })
    } else if (type === "figure_part") {
      // The page opens under the whole figure, so the figure stays in one piece.
      const figure = element.parent_id && reading.get(element.parent_id)
      const bottom = figure ? figure.element.bbox[3] : bbox[3]
      const name = partName(element).replaceAll("$", "")
      spots.push({ id, kind: "part", box: bbox, name, cut: cut(bottom) })
    }
  }
  return spots.map((spot) => ({ ...spot, marker: markerSide(reading, spot) }))
}

/** The marker is 22px wide with its gap, on a page 390px wide or more. */
const MARKER = 0.056

function markerSide(reading: Reading, { id, box }: FoundSpot) {
  const around = new Set(reading.chain(id).map(({ element }) => element.id))
  const covers = (from: number, to: number, top: number) =>
    reading.elements.some(
      ({ element: { id: other, bbox } }) =>
        !around.has(other) &&
        bbox[0] < to &&
        bbox[2] > from &&
        bbox[1] < top + 0.03 &&
        bbox[3] > top,
    )
  const [left, top, right, bottom] = box
  if (!covers(right, right + MARKER, top)) return "right"
  if (!covers(left - MARKER, left, top)) return "left"
  return covers(right, right + MARKER, bottom - 0.03) ? "right" : "low"
}

/** Moving the cut by less than this is a few pixels, and not noticed. */
const NUDGE = 0.015
/** How much of a figure's empty frame may stay below the cut. */
const FRAME = 0.008

/**
 * Finds where to open the page under an element: at its bottom edge, moved a
 * few pixels when that avoids slicing a line of print beside it.
 */
function cutter(reading: Reading) {
  const parents = new Set(
    reading.elements.map(({ element }) => element.parent_id),
  )
  const leaves = reading.elements
    .map(({ element }) => element)
    .filter(
      ({ id, type }) =>
        type === "figure" || (type !== "figure_part" && !parents.has(id)),
    )
    .map(({ type, bbox: [, top, , bottom] }) => ({
      top,
      bottom: type === "figure" ? bottom - FRAME : bottom,
    }))
  const sliced = (y: number) =>
    leaves.filter(({ top, bottom }) => top < y && y < bottom).length

  return (bottom: number) => {
    const edges = leaves.flatMap(({ top, bottom: end }) => [
      ...(top < bottom && top >= bottom - FRAME ? [top] : []),
      ...(end > bottom && end <= bottom + NUDGE ? [end] : []),
    ])
    const best = [bottom, ...edges].reduce((a, b) =>
      sliced(b) < sliced(a) ? b : a,
    )
    // Halfway to the next line, because the boxes hug the ink.
    const next = leaves.reduce(
      (y, { top }) => (top >= best ? Math.min(y, top) : y),
      1,
    )
    return Math.min(best + Math.min((next - best) / 2, 0.006), 1)
  }
}

const PART_KIND: Record<string, string> = {
  axis: "المحور",
  curve: "المنحنى",
  line: "المستقيم",
  point: "النقطة",
}

/** What the page prints on a figure part, with the kind of thing it is. */
export function partName({ label, text, part_kind }: BookElement) {
  const kind = PART_KIND[part_kind ?? ""]
  const printed = label || text
  if (!kind) return printed || "جزء من الرسمة"
  // An axis lists its tick numbers after its name; the name is enough here.
  return [kind, printed?.match(/\$[^$]+\$/)?.[0]].filter(Boolean).join(" ")
}
