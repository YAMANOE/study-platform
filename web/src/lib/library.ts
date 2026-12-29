import { type QueryClient, queryOptions } from "@tanstack/react-query"

import {
  ApiError,
  type Book,
  type BookElement,
  type BookPage,
  type Box,
  getBookIndex,
  getBookPage,
  getBooks,
  getPreparedPages,
  type Lesson,
  type OtherPart,
  type PreparedPage,
} from "@/lib/api"

export const booksQuery = queryOptions({
  queryKey: ["books"],
  queryFn: getBooks,
})

const indexQuery = (bookId: string) =>
  queryOptions({
    queryKey: ["books", bookId, "lessons"],
    queryFn: () => getBookIndex(bookId),
  })

export const lessonsQuery = (bookId: string) =>
  queryOptions({ ...indexQuery(bookId), select: ({ lessons }) => lessons })

/** The rest of the same index: what stands between the lessons. */
export const otherPartsQuery = (bookId: string) =>
  queryOptions({
    ...indexQuery(bookId),
    select: ({ other_parts }) => other_parts,
  })

export const bookPageQuery = (bookId: string, page: number) =>
  queryOptions({
    queryKey: ["books", bookId, "pages", page],
    queryFn: () => getBookPage(bookId, page),
    // Refused for asking too often: asked again when the server says.
    retry: (count, error) =>
      count < 3 && error instanceof ApiError
        ? error.status === 429 || (count < 1 && error.status === 0)
        : false,
    retryDelay: (_, error) =>
      ((error instanceof ApiError && error.retryAfterSeconds) || 1) * 1000,
    // One read during an exam has no solutions, and is asked for again.
    staleTime: ({ state }) => (state.data?.help_closed ? 0 : 10 * 60_000),
  })

/** An exam began or ended: what was read of hints and solutions is dropped. */
export const forgetHelp = (queryClient: QueryClient) =>
  queryClient.removeQueries({
    predicate: ({ queryKey: [area, , kind, page] }) =>
      area === "hints" ||
      area === "exam-result" ||
      (area === "books" && kind === "pages" && page !== undefined),
  })

export const pagesQuery = (bookId: string) =>
  queryOptions({
    queryKey: ["books", bookId, "pages"],
    queryFn: () => getPreparedPages(bookId),
  })

/** One subject with its books: the student's first, each with its own index. */
export type Subject = { title: string; grade: number; books: Book[] }

/** The subjects of one grade (D09, D14), in the order the books come. */
export function subjectsOf(books: Book[], grade: number): Subject[] {
  const found = new Map<string, Book[]>()
  for (const book of books)
    if (book.grade === grade)
      found.set(book.title, [...(found.get(book.title) ?? []), book])
  return [...found].map(([title, own]) => ({
    title,
    grade,
    books: own.sort(
      (a, b) =>
        a.semester - b.semester ||
        Number(b.kind === "student_book") - Number(a.kind === "student_book"),
    ),
  }))
}

export const GRADES: Record<number, string> = {
  11: "الصف الحادي عشر",
  12: "الصف الثاني عشر",
}
export const SEMESTERS: Record<number, string> = {
  1: "الفصل الأول",
  2: "الفصل الثاني",
}

export const lessonTitle = ({
  lesson_name,
  lesson_number,
}: Pick<Lesson, "lesson_name" | "lesson_number">) =>
  lesson_name ?? `الدرس ${lesson_number ?? ""}`.trim()

/** A part of the book as a whole. A unit's opening is called by the unit. */
export const partTitle = ({ title, unit_number, unit_name }: OtherPart) =>
  title ??
  [unit_number && `الوحدة ${unit_number}`, unit_name]
    .filter(Boolean)
    .join(" · ")

/** The lesson a page is in. Where two share it, the one that starts first. */
export const lessonAt = <T extends { first_page: number; last_page: number }>(
  lessons: T[],
  page: number,
) =>
  lessons.find(
    ({ first_page, last_page }) => first_page <= page && page <= last_page,
  )

/** The pages of a lesson that can be opened. */
export const pagesOf = (
  { first_page, last_page }: Pick<Lesson, "first_page" | "last_page">,
  pages: PreparedPage[],
) => pages.filter(({ page }) => first_page <= page && page <= last_page)

/** What the student knows a page by: the number printed on it. */
export const printedNumber = ({ page, printed_page_number }: PreparedPage) =>
  printed_page_number ?? String(page)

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
    // An option that is a drawing comes with the question's figures.
    for (const { element } of this.childrenOf(id, "option"))
      if (element.text)
        lines.push(
          element.label
            ? `${element.label}: ${optionText(element)}`
            : element.text,
        )
    return [...new Set(lines.filter(Boolean))].join("\n")
  }

  /** The figures of a question, or of the example with all its questions. */
  figures(id: string): Placed[] {
    return this.used("uses_figure", [...this.chain(id), ...this.questions(id)])
  }

  tables(id: string): Placed[] {
    return this.used("uses_table", [...this.chain(id), ...this.questions(id)])
  }

  /** What the printed line itself points at: «كما في الجدول الآتي». */
  shownWith(id: string): Placed[] {
    const own = this.get(id)
    if (!own) return []
    return [
      ...this.used("uses_table", [own]),
      ...this.used("uses_figure", [own]),
    ]
  }

  private used(relation: string, by: Placed[]) {
    const ids = new Set(
      by.flatMap(({ element }) =>
        this.parts(element.id).map((one) => one.element.id),
      ),
    )
    const found = [this.previous, this.page, this.next]
      .flatMap((page) => page?.relations ?? [])
      .filter(({ type, source }) => type === relation && ids.has(source))
      .map(({ target }) => this.get(target))
    return [...new Set(found)].filter((one) => one !== undefined)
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

  /** Only the words over its branches, each of which is a question itself. */
  isStem(id: string) {
    return this.childrenOf(id, "question").length > 0
  }

  isExample(id: string) {
    return this.chain(id).some(({ element }) => element.type === "example")
  }
}

/** An option's own words. Some books print its letter among them: «أ- نعم». */
export function optionText({ label, text }: BookElement) {
  const words = text ?? ""
  if (!label || !words.startsWith(label)) return words
  return words.slice(label.length).match(/^\s*[-–).:]\s*(.+)$/s)?.[1] ?? words
}

/** A name said aloud: headings can have maths in them. */
export const spoken = (name: string) => name.replaceAll("$", "")

/** Something to work on: it has its own video and its own MathLab (D253). */
export type Activity = {
  id: string
  /** A `figure` has one button instead of the two: its parts by name. */
  kind: "example" | "practice" | "figure"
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
    } else if (
      type === "question" &&
      !reading.isExample(id) &&
      !reading.isStem(id)
    ) {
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

/** From so many parts on, a finger cannot be sure of the one it wants. */
const CROWDED = 12
export const FIGURE_PARTS = "أجزاء الرسمة"

/** The maps and drawings whose parts need another way in: a list by name. */
export function crowdedFigures(reading: Reading): Activity[] {
  return reading.elements
    .filter(
      ({ element }) =>
        element.type === "figure" &&
        reading.childrenOf(element.id, "figure_part").length >= CROWDED,
    )
    .map(({ element: { id, title, bbox: box } }) => ({
      id,
      kind: "figure",
      name: [FIGURE_PARTS, title].filter(Boolean).join("، "),
      number: null,
      box,
      rtl: true,
    }))
}

/** Blank paper across the page or a column of it, as fractions of its height. */
export type Band = { top: number; bottom: number }

/** Something printed, as fractions of the page. */
type Print = Band & { left: number; right: number }

/** Boxes hug the ink, so two lines may touch by this much. */
const TOUCH = 0.004
/** Past the last box there may be decoration that no element records. */
const EDGE = { top: 0.02, bottom: 0.004 }

/** The least height of a line of words. */
const LINE = 0.012

/** All that the page prints, from the top. */
export function printsOf(reading: Reading): Print[] {
  const inside = new Map<string, Box[]>()
  for (const { element } of reading.elements)
    if (element.parent_id)
      inside.set(element.parent_id, [
        ...(inside.get(element.parent_id) ?? []),
        element.bbox,
      ])
  return reading.elements
    .filter(({ element }) => element.type !== "figure_part")
    .flatMap(({ element: { id, type, bbox } }): Print[] => {
      const [left, top, right, bottom] = bbox
      // Of an example or a group of questions, only its first lines: the rest
      // is what stands inside it, which is counted on its own.
      const within =
        type === "example" ||
        type === "practice" ||
        (type === "question" && reading.isStem(id))
      return within
        ? firstLines(bbox, inside.get(id) ?? [])
        : [{ left, top, right, bottom }]
    })
    .sort((a, b) => a.top - b.top)
}

/** What a box prints above the things inside it. */
function firstLines([left, top, right, bottom]: Box, inside: Box[]): Print[] {
  const columns: Print[] = []
  for (const [x0, y0, x1] of [...inside].sort((a, b) => a[0] - b[0])) {
    const last = columns.at(-1)
    if (last && x0 <= last.right) {
      last.right = Math.max(last.right, x1)
      last.bottom = Math.min(last.bottom, y0)
    } else columns.push({ left: x0, top, right: x1, bottom: y0 })
  }
  // Where the things inside start level with the box in one column, the words
  // stand in the other alone, and do not close the page to both.
  const under = columns.filter((one) => one.bottom - top >= LINE)
  if (under.length > 0 && under.length < columns.length)
    return under.map((one) => ({
      ...one,
      left: one === columns[0] ? left : one.left,
      right: one === columns.at(-1) ? right : one.right,
    }))
  const first = Math.min(bottom, ...columns.map((one) => one.bottom))
  return [{ left, top, right, bottom: first }]
}

/** The bands where the page can open without cutting print or a figure. */
export function bandsOf(
  prints: Print[],
  { top, bottom }: Partial<Band> = {},
): Band[] {
  if (prints.length === 0) return [{ top: top ?? 0, bottom: bottom ?? 1 }]
  const [first] = prints
  const bands = [
    { top: top ?? Math.max(first.top - EDGE.top, 0), bottom: first.top },
  ]
  let end = first.bottom
  for (const one of prints) {
    if (one.top > end) bands.push({ top: end, bottom: one.top })
    end = Math.max(end, one.bottom)
  }
  const last = bottom ?? Math.min(end + EDGE.bottom, 1)
  return [...bands, { top: end, bottom: Math.max(last, end) }]
}

const bandAbove = (bands: Band[], y: number) =>
  bands.filter(({ bottom }) => bottom <= y + TOUCH).at(-1) ?? bands[0]

const bandBelow = (bands: Band[], y: number) =>
  bands.find(({ top }) => top >= y - TOUCH) ?? bands[bands.length - 1]

/**
 * The page opens this close to the print the buttons belong to: past the ink
 * its box leaves out, and before the frame of a box or the next label. No
 * element records those, so they must not end up under the buttons. Above an
 * example there can be the top of an icon. Measured on the 66 loaded pages.
 */
const CLOSE = { under: 0.005, over: 0.008 }

const half = ({ top, bottom }: Band) => (bottom - top) / 2
const under = (band: Band) => band.top + Math.min(CLOSE.under, half(band))
const over = (band: Band) => band.bottom - Math.min(CLOSE.over, half(band))

const cutBelow = (bands: Band[], y: number) => under(bandBelow(bands, y))

/** Where an activity's buttons go: above an example, under a question. */
export function placeOf({ kind, box }: Activity, bands: Band[]) {
  const example = kind === "example"
  const band = example ? bandAbove(bands, box[1]) : bandBelow(bands, box[3])
  return {
    band,
    cut: example ? over(band) : under(band),
    /** How much other print is between them. */
    away: example ? box[1] - band.bottom : band.top - box[3],
  }
}

/** A part of the page, `from` its top `to` its bottom, that opens in columns. */
export type Split = Band & {
  /** From the right, as the page is read. */
  columns: { left: number; right: number; bands: Band[]; ids: Set<string> }[]
}

/**
 * Buttons further than this from their print, two or three lines, seem to
 * belong to another. Nearer than that the page is left in one piece.
 */
const FAR = 0.06
/**
 * White between two columns. Where the buttons would stand further than this
 * from their print, a frame that touches the side note is reason enough.
 */
const BETWEEN_COLUMNS = { white: 0.008, touching: -0.002, far: 0.15 }
/** Room for a pair of buttons in one. */
const LEAST_COLUMN = 0.32

/**
 * Where a side note, or a second column, leaves no blank band across the page
 * beside an activity, only its own column opens, and the other one stays whole.
 */
export function splitsOf(
  activities: Activity[],
  prints: Print[],
  bands: Band[],
): Split[] {
  return bands.slice(1).flatMap((below, index): Split[] => {
    const above = bands[index]
    // Each belongs to one part only, also where two parts nearly touch.
    const here = activities.filter(({ kind, box }) =>
      kind === "example"
        ? box[1] >= above.bottom && box[1] < below.top
        : box[3] > above.bottom && box[3] <= below.top,
    )
    const distances = (among: Activity[], blank: Band[]) =>
      among.map((one) => Math.max(placeOf(one, blank).away, 0))
    const total = (all: number[]) => all.reduce((sum, one) => sum + one, 0)
    const now = distances(here, bands)
    const worst = Math.max(0, ...now)
    if (worst <= FAR) return []
    const least =
      worst > BETWEEN_COLUMNS.far
        ? BETWEEN_COLUMNS.touching
        : BETWEEN_COLUMNS.white

    const printed = prints
      .filter(
        ({ top, bottom }) =>
          top >= above.bottom && bottom <= below.top && bottom > top,
      )
      .sort((a, b) => a.left - b.left)
    const whole = { top: over(above), bottom: under(below) }
    let best: { away: number; split: Split } | undefined
    let edge = printed[0]?.right ?? 1
    for (const { left, right } of printed) {
      const at = (edge + left) / 2
      if (left - edge >= least) {
        const columns = [
          { left: at, right: 1 },
          { left: 0, right: at },
        ].map((column) => {
          const inside = (x: number) => x >= column.left && x < column.right
          const own = printed
            .filter((one) => inside(one.left))
            .sort((a, b) => a.top - b.top)
          const mine = here.filter(({ box }) => inside(box[0]))
          return { ...column, mine, bands: bandsOf(own, whole) }
        })
        // Of all of them together: beside a drawing one can stay far.
        const away = total(
          columns.flatMap(({ mine, bands: blank }) => distances(mine, blank)),
        )
        const wide = columns.every(
          (one) =>
            one.mine.length === 0 || one.right - one.left >= LEAST_COLUMN,
        )
        if (wide && away < Math.min(best?.away ?? Infinity, total(now) / 2))
          best = {
            away,
            split: {
              ...whole,
              columns: columns.map(({ mine, ...column }) => ({
                ...column,
                ids: new Set(mine.map(({ id }) => id)),
              })),
            },
          }
      }
      edge = Math.max(edge, right)
    }
    return best ? [best.split] : []
  })
}

/** What answers a tap on the page itself: a question, or a figure's part. */
export type Spot = {
  id: string
  /** `figure` has no place of its own to tap: a button under it opens it. */
  kind: "practice" | "part" | "figure"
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
  splits: Split[] = [],
): Spot[] {
  const questions = new Map(activities.map((one) => [one.id, one]))
  const names = new Map(
    reading.elements
      .filter(({ element }) => element.type === "figure")
      .flatMap(({ element }) => partsOf(reading, element.id))
      .map(({ element, name }) => [element.id, name]),
  )
  return reading.elements.flatMap(({ element }): Spot[] => {
    const { id, type, bbox: box, parent_id } = element
    const question = questions.get(id)
    if (question?.kind === "practice") {
      const cut = cutBelow(bands, box[3])
      // Where the page opens in columns, each one is cut off at its edge.
      const column = splits
        .flatMap(({ columns }) => columns)
        .find(({ ids }) => ids.has(id))
      const marker = markerSide(reading, id, box, column)
      return [{ id, kind: "practice", box, name: question.name, cut, marker }]
    }
    if (question?.kind === "figure") {
      const cut = cutBelow(bands, box[3])
      return [
        { id, kind: "figure", box, name: question.name, cut, marker: "low" },
      ]
    }
    if (type !== "figure_part") return []
    // The page opens under the whole figure, which stays in one piece.
    const figure = parent_id ? reading.get(parent_id)?.element : undefined
    const cut = cutBelow(bands, (figure ?? element).bbox[3])
    const name = names.get(id) ?? "جزء من الرسمة"
    return [{ id, kind: "part", box, name, cut, marker: "right" }]
  })
}

/** The marker is 22px wide with its gap, on a page 390px wide or more. */
const MARKER = 0.056

function markerSide(
  reading: Reading,
  id: string,
  box: Box,
  edges = { left: 0, right: 1 },
) {
  const around = new Set(reading.chain(id).map(({ element }) => element.id))
  const covers = (from: number, to: number, top: number) =>
    (edges.left > 0 && from < edges.left) ||
    (edges.right < 1 && to > edges.right) ||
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
export function partName({ label, text, part_kind }: BookElement, map = false) {
  const printed = label || text
  // The way of an army is no straight line.
  const kind = map && part_kind === "line" ? "الخط" : PART_KIND[part_kind ?? ""]
  if (!kind) return printed || "جزء من الرسمة"
  // An axis lists its tick numbers too; its own name has a letter in it.
  const formula =
    part_kind === "axis"
      ? printed?.match(/\$[^$]+\$/g)?.find(hasLetter)
      : printed?.match(/\$[^$]+\$/)?.[0]
  const words = formula ? undefined : printed
  return [kind, formula ?? (/\p{Script=Arabic}/u.test(words ?? "") && words)]
    .filter(Boolean)
    .join(" ")
}

const hasLetter = (formula: string) =>
  /[a-z]/i.test(formula.replace(/\\(?!(?:theta|alpha|beta|phi)\b)[a-z]+/gi, ""))

/** The parts of a figure by name. Those of one name are numbered. */
export function partsOf(reading: Reading, figureId: string) {
  const map = reading.get(figureId)?.element.figure_kind === "map"
  const parts = reading.childrenOf(figureId, "figure_part")
  const names = parts.map(({ element }) => partName(element, map))
  const seen = new Map<string, number>()
  return parts.map(({ element }, index) => {
    const name = names[index]
    const turn = (seen.get(name) ?? 0) + 1
    seen.set(name, turn)
    const several = names.indexOf(name) !== names.lastIndexOf(name)
    return { element, name: several ? `${name} (${turn})` : name }
  })
}
