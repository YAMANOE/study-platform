import { useQuery, useSuspenseQuery } from "@tanstack/react-query"
import { createFileRoute, Link } from "@tanstack/react-router"
import { useLayoutEffect } from "react"

import { AppSheet, TitleRow } from "@/components/app/frame"
import { Icon } from "@/components/app/icon"
import { Cover } from "@/components/home/cover"
import "@/components/subjects/shelf.css"
import type { Book, BookSummary, StoredPlace } from "@/lib/api"
import { bookSummariesQuery } from "@/lib/home"
import {
  BOOK_KIND,
  booksQuery,
  lessonsQuery,
  pagesOf,
  pagesQuery,
  printedNumber,
  SEMESTERS,
  subjectStyle,
  subjectsOf,
} from "@/lib/library"
import { booksLocked, myPlanQuery } from "@/lib/plan"
import { placesQuery } from "@/lib/practice"
import { land, loadShelf, summaryOf, takeOff } from "@/lib/shelf"
import { classLine, counted, QUESTIONS, searchOf } from "@/lib/subjects"
import { usePageTitle } from "@/lib/use-page-title"
import { cn } from "@/lib/utils"

/** A subject (board J91): its books side by side, each with its place (D14, D54). */
export const Route = createFileRoute("/_student/subjects_/$grade/$title")({
  loader: async ({ context: { queryClient }, params }) => {
    const [books] = await Promise.all([
      loadShelf(queryClient),
      // What was open on the page, which the summary does not say (D121).
      queryClient.fetchQuery(placesQuery).catch(() => []),
      // Only for what is open: without it the books are shown all the same.
      queryClient.prefetchQuery(myPlanQuery),
    ])
    // Where a book begins that was never opened.
    await Promise.all(
      (subjectOf(books, params)?.books ?? []).flatMap(({ id }) => [
        queryClient.ensureQueryData(lessonsQuery(id)),
        queryClient.ensureQueryData(pagesQuery(id)),
      ]),
    )
  },
  component: SubjectPage,
})

const subjectOf = (
  books: Book[],
  { grade, title }: { grade: string; title: string },
) => subjectsOf(books, Number(grade)).find((one) => one.title === title)

const back = (
  <Link
    to="/subjects"
    aria-label="رجوع إلى موادي"
    onClick={takeOff}
    className="sh-back"
  >
    <Icon name="previous" size={20} />
    رجوع
  </Link>
)

function SubjectPage() {
  const params = Route.useParams()
  const { data: books } = useSuspenseQuery(booksQuery)
  const { data: summaries } = useSuspenseQuery(bookSummariesQuery)
  const { data: places = [] } = useQuery(placesQuery)
  const { data: mine } = useQuery(myPlanQuery)
  const subject = subjectOf(books, params)
  usePageTitle(params.title)
  useLayoutEffect(land, [])
  if (!subject)
    return (
      <>
        <TitleRow back={back}>هذه المادة غير موجودة</TitleRow>
        <AppSheet className="app-sheet-plain">
          <p>اختر مادة من موادك.</p>
        </AppSheet>
      </>
    )
  const { title, grade, books: own } = subject
  const several = own.some(({ semester }) => semester !== own[0].semester)
  return (
    <>
      <header className="app-title hm-title sh-title">
        {back}
        <div>
          <h1 tabIndex={-1}>{title}</h1>
          <p>{classLine(grade, null)}</p>
        </div>
      </header>
      <main
        style={subjectStyle(title) as React.CSSProperties}
        className="sh-page"
      >
        <div className="sh-open">
          {own.map((book, index) => (
            <BookPart
              key={book.id}
              book={book}
              name={[BOOK_KIND[book.kind], several && SEMESTERS[book.semester]]
                .filter(Boolean)
                .join("، ")}
              summary={summaryOf(summaries, book)}
              stored={places.find(({ book_id }) => book_id === book.id)}
              main={index === 0}
              locked={booksLocked(mine)}
            />
          ))}
        </div>
        <Link
          to="/progress/$grade/$title"
          params={{ grade: String(grade), title }}
          className="app-quiet sh-progress"
        >
          تقدّمك في هذه المادة
        </Link>
      </main>
    </>
  )
}

/** One book: how far, what was written in it, and the key that opens it. */
function BookPart({
  book,
  name,
  summary,
  stored,
  main,
  locked,
}: {
  book: Book
  name: string
  summary?: BookSummary
  stored?: StoredPlace
  /** The one blue key of the screen is the first book's. */
  main: boolean
  /** Without a plan only the trial lesson opens (D238). */
  locked: boolean
}) {
  const { data: lessons } = useSuspenseQuery(lessonsQuery(book.id))
  const { data: pages } = useSuspenseQuery(pagesQuery(book.id))
  const place = summary?.place
  const trial = !place && locked ? book.trial_lesson : null
  const start = lessons[0] && (pagesOf(lessons[0], pages)[0] ?? pages[0])
  const first = trial
    ? { page: trial.first_page, printed_page_number: null }
    : start
  const page = place?.page ?? first?.page
  const words = place
    ? `كمّل من صفحة ${printedNumber(place)}`
    : trial
      ? "افتح الدرس التجريبي"
      : first && `ابدأ من صفحة ${printedNumber(first)}`
  const cover = (
    <Cover
      bookId={book.id}
      subject={book.title}
      kind={BOOK_KIND[book.kind]}
      missing={book.cover_url === null}
    />
  )
  const link = page && {
    to: "/book/$bookId/$page" as const,
    params: { bookId: book.id, page: String(page) },
    search: place && stored?.page === page ? searchOf(stored) : {},
  }
  return (
    <article data-book={book.id} aria-label={name}>
      {link ? (
        <Link
          {...link}
          tabIndex={-1}
          aria-hidden="true"
          data-flies={book.id}
          className="sh-cover"
        >
          {cover}
        </Link>
      ) : (
        <span data-flies={book.id} className="sh-cover">
          {cover}
        </span>
      )}
      <i aria-hidden="true" className="sh-way">
        <i style={{ width: `${(place?.share ?? 0) * 100}%` }} />
      </i>
      <h2>{name}</h2>
      {place ? (
        <>
          <p>
            صفحة {printedNumber(place)} من {book.page_count}
          </p>
          <p>
            كتبت في {counted(summary.written, WRITTEN)} من {summary.questions}
          </p>
        </>
      ) : (
        <>
          <p>لم تفتحه بعد</p>
          {summary && <p>فيه {counted(summary.questions, QUESTIONS)}</p>}
        </>
      )}
      {book.pages_prepared < book.page_count && (
        <p>
          المجهّز منه {book.pages_prepared} من {book.page_count} صفحة
        </p>
      )}
      {link && (
        <Link {...link} className={cn("app-key", main && "app-key-main")}>
          {words}
        </Link>
      )}
      <Link
        to="/book/$bookId"
        params={{ bookId: book.id }}
        aria-label={`فهرس ${name}`}
        className="app-quiet"
      >
        فهرس الكتاب
      </Link>
    </article>
  )
}

/** After «في». */
const WRITTEN = { ...QUESTIONS, two: "سؤالين" }
