import type { QueryClient } from "@tanstack/react-query"

import type { Book, BookSummary, SubjectList, SubjectRead } from "@/lib/api"
import { bookSummariesQuery } from "@/lib/home"
import { booksQuery } from "@/lib/library"
import { lockOf } from "@/lib/plan"

/** The first letters of a book's id say its subject, also before it is loaded. */
const CODES: Record<string, string> = {
  MT: "الرياضيات",
  PH: "الفيزياء",
  CH: "الكيمياء",
  BI: "العلوم الحياتية",
  ES: "علوم الأرض والبيئة",
  AR: "اللغة العربية",
  EN: "الإنجليزي",
  IS: "التربية الإسلامية",
  JH: "تاريخ الأردن",
}

/** A fixed order, so that a subject never moves when another is loaded. */
const ORDER = [...Object.values(CODES), "المهارات الرقمية"]
const placeOf = ({ title }: { title: string }) => {
  const found = ORDER.findIndex((name) => title.includes(name))
  return found < 0 ? ORDER.length : found
}
const inOrder = <T extends { title: string }>(all: T[]) =>
  all.sort((a, b) => placeOf(a) - placeOf(b))

/**
 * What every student of a grade has, ready or not (docs/plan/01-Books.md and
 * study_plan.toml). Arabic, Islamic education and the history of Jordan are
 * sat in the eleventh; of the twelfth only English is in every field.
 */
const SHARED: Record<number, string[]> = {
  11: [
    "الرياضيات",
    "اللغة العربية",
    "الإنجليزي",
    "التربية الإسلامية",
    "تاريخ الأردن",
  ],
  12: ["الإنجليزي"],
}

/** A subject whose books are to come, with its cover where there is one. */
export type Coming = { title: string; bookId?: string }

/** What of the student's subjects is ready, and what is not yet. */
export function shelvesOf(
  { complete, subjects }: SubjectList,
  grade: number,
  covers: { book_id: string }[],
): { ready: SubjectRead[]; coming: Coming[] } {
  const ready = subjects.filter(({ books }) => books.length > 0)
  const covered = covers.flatMap(({ book_id }) => {
    const [, code, of] = book_id.match(/^([A-Z]{2})(\d\d)_SE1$/) ?? []
    const title = CODES[code]
    return title && Number(of) === grade ? [{ title, bookId: book_id }] : []
  })
  if (complete)
    return {
      ready,
      coming: subjects
        .filter(({ books }) => books.length === 0)
        .map(
          ({ title }) =>
            covered.find((one) => one.title === title) ?? { title },
        ),
    }
  const missing = (title: string) =>
    !ready.some((one) => one.title.includes(title))
  const unseen = (SHARED[grade] ?? [])
    .filter((title) => !covered.some((one) => one.title === title))
    .map((title) => ({ title }))
  return {
    ready: inOrder(ready),
    coming: inOrder(
      [...covered, ...unseen].filter(({ title }) => missing(title)),
    ),
  }
}

/** Before the consent the books are listed all the same, with no work in them. */
export async function loadShelf(queryClient: QueryClient) {
  const [books] = await Promise.all([
    queryClient.ensureQueryData(booksQuery),
    // Fetched at every visit: the student has just come from a book.
    queryClient.fetchQuery(bookSummariesQuery).catch((error) => {
      if (!lockOf(error)) throw error
      queryClient.setQueryData(bookSummariesQuery.queryKey, [])
    }),
  ])
  return books
}

export const summaryOf = (summaries: BookSummary[], { id }: Book) =>
  summaries.find(({ book_id }) => book_id === id)

// --- the covers fly from one screen to the other ----------------------------------

let left = new Map<string, DOMRect>()

const covers = () =>
  [...document.querySelectorAll<HTMLElement>("[data-flies]")].filter(
    (one) => one.offsetWidth > 0,
  )

/** Where the covers are now, before the screen changes. */
export function takeOff() {
  left = new Map(
    covers().map((one) => [
      one.dataset.flies ?? "",
      one.getBoundingClientRect(),
    ]),
  )
}

/** Each cover that was on the screen before starts from there. */
export function land() {
  const from = left
  left = new Map()
  if (matchMedia("(prefers-reduced-motion: reduce)").matches) return
  for (const one of covers()) {
    const before = from.get(one.dataset.flies ?? "")
    const now = one.getBoundingClientRect()
    if (!before || !now.width) continue
    one.animate(
      [
        {
          transformOrigin: "0 0",
          transform: `translate(${before.left - now.left}px, ${before.top - now.top}px) scale(${before.width / now.width})`,
        },
        { transformOrigin: "0 0", transform: "none" },
      ],
      { duration: 360, easing: "cubic-bezier(0.2, 0.8, 0.2, 1)" },
    )
  }
}
