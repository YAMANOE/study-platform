import type { QueryClient } from "@tanstack/react-query"

import type { Book, BookSummary } from "@/lib/api"
import { bookSummariesQuery } from "@/lib/home"
import { booksQuery, type Subject, subjectsOf } from "@/lib/library"
import { lockOf } from "@/lib/plan"
import { shelfOf } from "@/lib/subjects"

/** The first letters of a book's id say its subject, also before it is loaded. */
const CODES: Record<string, string> = {
  MT: "الرياضيات",
  PH: "الفيزياء",
  CH: "الكيمياء",
  BI: "العلوم الحياتية",
  AR: "اللغة العربية",
  EN: "الإنجليزي",
  IS: "التربية الإسلامية",
  JH: "تاريخ الأردن",
  ES: "علوم الأرض والبيئة",
}

/** A subject whose books are to come, with its cover where there is one. */
export type Coming = { title: string; bookId?: string }

/** What of a grade is ready, and what is not yet. */
export function shelvesOf(
  books: Book[],
  grade: number,
  covers: { book_id: string }[],
): { ready: Subject[]; coming: Coming[] } {
  const shelf = shelfOf(books, grade)
  const ready = subjectsOf(books, grade)
  const inOrder = shelf.filter((one) => one.books.length > 0)
  const known = (title: string) =>
    ready.some((one) => one.title.includes(title))
  const covered = covers.flatMap(({ book_id }) => {
    const [, code, of] = book_id.match(/^([A-Z]{2})(\d\d)_SE1$/) ?? []
    const title = CODES[code]
    return title && Number(of) === grade && !known(title)
      ? [{ title, bookId: book_id }]
      : []
  })
  const missing = shelf
    .filter((one) => one.books.length === 0)
    .filter(({ title }) => !covered.some((one) => one.title === title))
  const order = Object.values(CODES)
  return {
    ready: inOrder,
    coming: [...covered, ...missing.map(({ title }) => ({ title }))].sort(
      (a, b) => order.indexOf(a.title) - order.indexOf(b.title),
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
