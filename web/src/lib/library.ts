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

  /** Where the activity starts, when this is its part on a later page. */
  start(id: string) {
    return this.parts(id)[0]?.element.id ?? id
  }

  /** The numbered questions of an example, wherever they are printed. */
  questions(id: string) {
    return this.parts(id).flatMap(({ element }) =>
      this.childrenOf(element.id, "question"),
    )
  }

  /** What to read before solving: the shared text first, then the question. */
  statement(id: string): Placed[] {
    return this.chain(id).flatMap(({ element }) => {
      const written = this.parts(element.id).find((one) => one.element.text)
      return written ? [written] : []
    })
  }

  /** The whole question as text: shared part, questions, and any options. */
  questionText(id: string) {
    const lines = this.statement(id).map(({ element }) => element.text)
    for (const { element } of this.questions(id))
      lines.push(
        element.number
          ? `السؤال ${element.number}: ${element.text}`
          : element.text,
      )
    for (const { element } of this.childrenOf(id, "option"))
      lines.push(
        element.label ? `${element.label}: ${element.text}` : element.text,
      )
    return [...new Set(lines.filter(Boolean))].join("\n")
  }

  figures(id: string): Placed[] {
    const ids = new Set(
      [...this.chain(id), ...this.questions(id)].flatMap(({ element }) =>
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

/** Something to work on: it has its own video and its own MathLab (D253). */
export type Activity = {
  id: string
  kind: "example" | "practice"
  /** The accessible name, from the printed label where there is one. */
  name: string
  /** The printed number, to tell the buttons of neighbours apart. */
  number: string | null
  box: Box
  /** Whether its line starts from the right, as Arabic does. */
  rtl: boolean
}

/** Every example and every unsolved question on the page, in reading order. */
export function activitiesOf(reading: Reading): Activity[] {
  const found: Activity[] = []
  let heading = ""
  for (const { element } of reading.elements) {
    const { id, type, bbox: box, number = null } = element
    // The lesson's own title names no question in particular.
    if (type === "heading")
      heading = element.level === 1 ? "" : (element.text ?? "")
    if (type === "example") {
      const name = reading.label(id) ?? "مثال"
      found.push({ id, kind: "example", name, number: null, box, rtl: true })
    } else if (type === "question" && !reading.isExample(id)) {
      const name =
        [reading.label(id) ?? heading, number && `السؤال ${number}`]
          .filter(Boolean)
          .join("، ") || "سؤال"
      const rtl = /\p{Script=Arabic}/u.test(element.text ?? "")
      found.push({ id, kind: "practice", name, number, box, rtl })
    }
  }
  return found
}

/** Blank paper across the whole page, as fractions of its height. */
export type Band = { top: number; bottom: number }

/** Boxes hug the ink, so two lines may touch by this much. */
const TOUCH = 0.004
/** Past the last box there may be decoration that no element records. */
const EDGE = { top: 0.02, bottom: 0.004 }

/** The bands where the page can open without cutting print or a figure. */
export function bandsOf(reading: Reading): Band[] {
  const inside = new Map<string, number>()
  for (const { element } of reading.elements) {
    if (!element.parent_id) continue
    const top = inside.get(element.parent_id) ?? 1
    inside.set(element.parent_id, Math.min(top, element.bbox[1]))
  }
  const printed = reading.elements
    .filter(({ element }) => element.type !== "figure_part")
    .map(({ element: { id, type, bbox } }) => ({
      top: bbox[1],
      // Of an example or a group of questions, only its first lines: the rest
      // is what stands inside it, which is counted on its own.
      bottom:
        type === "example" || type === "practice"
          ? (inside.get(id) ?? bbox[3])
          : bbox[3],
    }))
    .sort((a, b) => a.top - b.top)
  if (printed.length === 0) return [{ top: 0, bottom: 1 }]

  const bands = [
    { top: Math.max(printed[0].top - EDGE.top, 0), bottom: printed[0].top },
  ]
  let end = printed[0].bottom
  for (const { top, bottom } of printed) {
    if (top > end) bands.push({ top: end, bottom: top })
    end = Math.max(end, bottom)
  }
  return [...bands, { top: end, bottom: Math.min(end + EDGE.bottom, 1) }]
}

export const bandAbove = (bands: Band[], y: number) =>
  bands.filter(({ bottom }) => bottom <= y + TOUCH).at(-1) ?? bands[0]

export const bandBelow = (bands: Band[], y: number) =>
  bands.find(({ top }) => top >= y - TOUCH) ?? bands[bands.length - 1]

export const middle = ({ top, bottom }: Band) => (top + bottom) / 2

/** What answers a tap on the page itself: a question, or a figure's part. */
export type Spot = {
  id: string
  kind: "practice" | "part"
  /** What the tint covers and the finger aims at. */
  box: Box
  name: string
  /** Where the page opens, as a fraction of its height. */
  cut: number
  /** Where beside the box its marker covers no print. */
  marker: "right" | "left" | "low"
}

export function spotsOf(
  reading: Reading,
  activities: Activity[],
  bands: Band[],
): Spot[] {
  const questions = new Map(activities.map((one) => [one.id, one]))
  return reading.elements.flatMap(({ element }): Spot[] => {
    const { id, type, bbox: box, parent_id } = element
    const question = questions.get(id)
    if (question?.kind === "practice") {
      const cut = middle(bandBelow(bands, box[3]))
      const marker = markerSide(reading, id, box)
      return [{ id, kind: "practice", box, name: question.name, cut, marker }]
    }
    if (type !== "figure_part") return []
    // The page opens under the whole figure, which stays in one piece.
    const figure = parent_id ? reading.get(parent_id)?.element : undefined
    const cut = middle(bandBelow(bands, (figure ?? element).bbox[3]))
    const name = partName(element).replaceAll("$", "")
    return [{ id, kind: "part", box, name, cut, marker: "right" }]
  })
}

/** The marker is 22px wide with its gap, on a page 390px wide or more. */
const MARKER = 0.056

function markerSide(reading: Reading, id: string, box: Box) {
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
