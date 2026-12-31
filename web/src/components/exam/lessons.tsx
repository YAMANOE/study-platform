import { useQueries, useQuery } from "@tanstack/react-query"
import { Link } from "@tanstack/react-router"

import type { LessonRef } from "@/lib/api"
import {
  BOOK_KIND,
  booksQuery,
  lessonsQuery,
  lessonTitle,
  pagesQuery,
  subjectStyle,
} from "@/lib/library"

const keyOf = ({ book_id, first_page }: LessonRef) => `${book_id}/${first_page}`

/** The lessons by the names and printed pages of the book itself. */
function useNames(refs: LessonRef[]) {
  const books = [...new Set(refs.map(({ book_id }) => book_id))]
  const indexes = useQueries({ queries: books.map(lessonsQuery) })
  const pages = useQueries({ queries: books.map(pagesQuery) })
  const { data: known } = useQuery(booksQuery)
  return refs.flatMap((ref) => {
    const at = books.indexOf(ref.book_id)
    const lesson = indexes[at].data?.find(
      ({ first_page }) => first_page === ref.first_page,
    )
    if (!lesson) return []
    const page = pages[at].data?.find(({ page }) => page === ref.first_page)
    const book = known?.find(({ id }) => id === ref.book_id)
    const where = [
      book && BOOK_KIND[book.kind],
      page?.printed_page_number && `صفحة ${page.printed_page_number}`,
    ]
    return [{ ref, lesson, where: where.filter(Boolean).join("، ") }]
  })
}

/** Each opens its first page. `tally` says how many of each were right. */
export function Lessons({
  refs,
  subject,
  tally,
}: {
  refs: LessonRef[]
  subject: string
  tally?: Map<string, { right: number; all: number }>
}) {
  const names = useNames(refs)
  return (
    <ul className="xm-lessons" style={subjectStyle(subject) as object}>
      {names.map(({ ref, lesson, where }) => {
        const count = tally?.get(keyOf(ref))
        return (
          <li key={keyOf(ref)}>
            <Link
              to="/book/$bookId/$page"
              params={{ bookId: ref.book_id, page: String(ref.first_page) }}
            >
              <i aria-hidden="true" className="xm-ring" />
              <span className="grid min-w-0">
                <b className="app-strong">{lessonTitle(lesson)}</b>
                {count && <span className="app-t14 app-soft">{where}</span>}
              </span>
              {count ? (
                <b data-lesson-tally className="app-strong">
                  {count.right} من&nbsp;{count.all}
                </b>
              ) : (
                <span className="app-t14 app-soft">{where}</span>
              )}
            </Link>
          </li>
        )
      })}
    </ul>
  )
}

export function tallyOf(
  questions: { lesson: LessonRef | null; outcome: string }[],
) {
  const found = new Map<
    string,
    { ref: LessonRef; right: number; all: number }
  >()
  for (const { lesson, outcome } of questions) {
    if (!lesson) continue
    const one = found.get(keyOf(lesson)) ?? { ref: lesson, right: 0, all: 0 }
    one.all += 1
    if (outcome === "correct") one.right += 1
    found.set(keyOf(lesson), one)
  }
  const refs = [...found.values()]
    .map(({ ref }) => ref)
    .sort(
      (a, b) =>
        a.book_id.localeCompare(b.book_id) || a.first_page - b.first_page,
    )
  return { refs, tally: found }
}
