import { type QueryClient, queryOptions } from "@tanstack/react-query"

import {
  ApiError,
  type Book,
  type BookElement,
  type BookPage,
  type Box,
  getBookContents,
  getBookIndex,
  getBookPage,
  getBooks,
  getPreparedPages,
  type Lesson,
  type OtherPart,
  type PreparedPage,
} from "@/lib/api"
import { revealed } from "@/lib/practice"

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

/** The book's own contents pages, line by line. */
export const contentsQuery = (bookId: string) =>
  queryOptions({
    queryKey: ["books", bookId, "contents"],
    queryFn: () => getBookContents(bookId),
    staleTime: 10 * 60_000,
  })

/** An exam began or ended: what was read of hints and solutions is dropped. */
export function forgetHelp(queryClient: QueryClient) {
  revealed.clear()
  queryClient.removeQueries({
    predicate: ({ queryKey: [area, , kind, page] }) =>
      area === "hints" ||
      area === "exam-result" ||
      (area === "books" && kind === "pages" && page !== undefined),
  })
}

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

/** The same three colours as styles, for a mark on a picture. */
export function subjectStyle(title: string) {
  const name = subjectColours(title).match(/^bg-(\w+)-tint/)?.[1] ?? "brand"
  return name === "brand"
    ? {
        "--subject-tint": "var(--color-brand-tint)",
        "--subject-edge": "var(--color-brand)",
        "--subject-text": "var(--color-brand-link)",
      }
    : {
        "--subject-tint": `var(--color-${name}-tint)`,
        "--subject-edge": `var(--color-${name}-edge)`,
        "--subject-text": `var(--color-${name}-text)`,
      }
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
  ["الحياتية", "bg-biology-tint text-biology-text"],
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

  /** Whether the book itself prints how it is solved. */
  hasSteps(id: string) {
    return [...this.parts(id), ...this.questions(id)].some(
      ({ element }) => this.childrenOf(element.id, "solution_step").length > 0,
    )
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

/**
 * What a thing to work on is called: «مثال 3، الفرع 1», «أتحقَّق من فهمي، الفرع a»,
 * «السؤال 25». A number is a question of its own; a letter, or a numbered part
 * of an example, is a branch.
 */
export function nameOf(
  kind: "example" | "question",
  label: string | null | undefined,
  number: string | null | undefined,
) {
  const branch = kind === "example" || /^\p{L}$/u.test(number ?? "")
  const own = number && `${branch ? "الفرع" : "السؤال"}\u00a0${number}`
  const none = kind === "example" ? "مثال" : "سؤال"
  return [label, own].filter(Boolean).join("، ") || none
}

/** Something to work on: it has its own video and its own MathLab (D253). */
export type Activity = {
  id: string
  kind: "example" | "practice"
  /** The accessible name, from the printed label where there is one. */
  name: string
  /** The same without the words over it, where the number is enough. */
  short: string
  /** The printed number, to tell neighbours apart. */
  number: string | null
  box: Box
  /** Whether its line starts from the right, as Arabic does. */
  rtl: boolean
}

/**
 * Every example and every question on the page, in reading order. An example
 * comes whole and by its numbered parts: either can be opened by its address.
 */
export function activitiesOf(reading: Reading): Activity[] {
  const found: Activity[] = []
  let heading = ""
  for (const { element } of reading.elements) {
    const { id, type, bbox: box } = element
    // The lesson's own title names no question in particular.
    if (type === "heading")
      heading = element.level === 1 ? "" : (element.text ?? "")
    if (type !== "example" && (type !== "question" || reading.isStem(id)))
      continue
    const example = reading.isExample(id)
    const number = type === "question" ? (element.number ?? null) : null
    const label = reading.label(id)
    const kind = example ? "example" : "question"
    const name = nameOf(kind, label ?? (example ? "" : heading), number)
    found.push({
      id,
      kind: example ? "example" : "practice",
      name,
      short:
        /^\d/.test(number ?? "") && !example ? nameOf(kind, "", number) : name,
      number,
      box,
      rtl: type === "example" || /\p{Script=Arabic}/u.test(element.text ?? ""),
    })
  }
  // Some books print no number: those of one name are counted from the top.
  const seen = new Map<string, number>()
  const all = found.map(({ name }) => name)
  return found.map((one) => {
    if (all.indexOf(one.name) === all.lastIndexOf(one.name)) return one
    const turn = (seen.get(one.name) ?? 0) + 1
    seen.set(one.name, turn)
    const name = `${one.name} (${turn})`
    return { ...one, name, short: one.short === one.name ? name : one.short }
  })
}

export const FIGURE_PARTS = "أجزاء الرسمة"

/** What opens in its place on the page: a question, a figure, or a part of it. */
export type Spot = { id: string; kind: "practice" | "part" | "figure" }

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
