import { useQuery, useSuspenseQuery } from "@tanstack/react-query"
import {
  createFileRoute,
  type ErrorComponentProps,
  Link,
  notFound,
} from "@tanstack/react-router"
import { useId, useState } from "react"

import { AppSheet, Lead, TitleRow } from "@/components/app/frame"
import { Icon } from "@/components/app/icon"
import { useSmall } from "@/components/app/small"
import { BookError } from "@/components/book/book-error"
import { ContentsList, PrintedContents } from "@/components/book/contents"
import { ApiError, type Book, type PreparedPage } from "@/lib/api"
import {
  activitiesOf,
  BOOK_KIND,
  bookPageQuery,
  booksQuery,
  contentsQuery,
  elementKey,
  lessonAt,
  lessonsQuery,
  otherPartsQuery,
  pagesQuery,
  printedNumber,
  Reading,
  spoken,
  subjectStyle,
  subjectsOf,
} from "@/lib/library"
import { booksLocked, myPlanQuery } from "@/lib/plan"
import { placesQuery } from "@/lib/practice"
import { usePageTitle } from "@/lib/use-page-title"
import { westernDigits } from "@/lib/validation"

/** The book's own contents pages, each printed line pressable (D255). */
export const Route = createFileRoute("/_student/book/$bookId/")({
  loader: async ({ context: { queryClient }, params: { bookId } }) => {
    const [books] = await Promise.all([
      queryClient.ensureQueryData(booksQuery),
      queryClient.ensureQueryData(lessonsQuery(bookId)),
      queryClient.ensureQueryData(pagesQuery(bookId)),
      queryClient.ensureQueryData(contentsQuery(bookId)),
      queryClient.fetchQuery(placesQuery).catch(() => []),
      queryClient.prefetchQuery(myPlanQuery),
    ])
    if (!books.some(({ id }) => id === bookId))
      throw new ApiError(404, "book_not_found")
  },
  pendingComponent: () => (
    <AppSheet className="app-sheet-plain">
      <p role="status">جارٍ التحميل…</p>
    </AppSheet>
  ),
  errorComponent: ({ error }: ErrorComponentProps) => (
    <AppSheet className="app-sheet-plain">
      <BookError error={error} />
    </AppSheet>
  ),
  component: BookIndex,
})

function BookIndex() {
  const { bookId } = Route.useParams()
  const small = useSmall()
  const { data: books } = useSuspenseQuery(booksQuery)
  const { data: lessons } = useSuspenseQuery(lessonsQuery(bookId))
  const { data: parts } = useSuspenseQuery(otherPartsQuery(bookId))
  const { data: pages } = useSuspenseQuery(pagesQuery(bookId))
  const { data: contents } = useSuspenseQuery(contentsQuery(bookId))
  const { data: places = [] } = useQuery(placesQuery)
  const { data: mine } = useQuery(myPlanQuery)
  const locked = booksLocked(mine)
  const [found, setFound] = useState<number>()
  const book = books.find(({ id }) => id === bookId)
  const kind = book ? BOOK_KIND[book.kind] : ""
  usePageTitle(`فهرس ${kind}`)
  if (!book) throw notFound()

  const place = places.find((one) => one.book_id === bookId)
  const lesson = place && lessonAt(lessons, place.page)
  const first = pages.find(({ page }) => page === lessons[0]?.first_page)
  const other = subjectsOf(books, book.grade)
    .find(({ title }) => title === book.title)
    ?.books.find((one) => one.semester === book.semester && one !== book)
  const colour = subjectStyle(book.title)
  const shared = { book, pages, lessons, place, found }

  const side = (
    <>
      <GoToPage key={bookId} book={book} pages={pages} onFound={setFound} />
      {other && (
        <div className="app-part mt-3 pt-3">
          <Link
            to="/book/$bookId"
            params={{ bookId: other.id }}
            className="app-act"
          >
            <Icon name="subjects" />
            فهرس {BOOK_KIND[other.kind]}
            <Icon name="next" />
          </Link>
        </div>
      )}
    </>
  )

  return (
    <>
      <TitleRow
        back={
          <Link
            to="/subjects/$grade/$title"
            params={{ grade: String(book.grade), title: book.title }}
            aria-label={`ارجع إلى ${book.title}`}
            className="app-square"
          >
            <Icon name="back" size={24} />
          </Link>
        }
      >
        فهرس {kind}
      </TitleRow>
      <AppSheet style={colour as React.CSSProperties}>
        <section aria-label="التالي" className="app-panel">
          {place ? (
            <>
              <Lead
                state="توقفت هنا"
                title={place.lesson_name ?? kind}
                about={[
                  book.title,
                  lesson?.unit_number && `الوحدة ${lesson.unit_number}`,
                ]
                  .filter(Boolean)
                  .join("، ")}
                colour={colour["--subject-edge"]}
                more={
                  <>
                    صفحة {place.printed_page_number ?? place.page}
                    {place.activity_id && (
                      <PlaceName bookId={bookId} {...place} />
                    )}
                  </>
                }
              />
              <Link
                to="/book/$bookId/$page"
                params={{ bookId, page: String(place.page) }}
                search={
                  place.activity_id && place.view !== "question"
                    ? {
                        [place.view === "explanation" ? "video" : "mathlab"]:
                          elementKey(place.activity_id),
                      }
                    : {}
                }
                className="app-key app-key-main"
              >
                كمّل من مكانك
              </Link>
            </>
          ) : (
            <>
              <Lead
                state="لم تفتح هذا الكتاب بعد"
                title="ابدأ من أي درس"
                about={[
                  book.title,
                  first && `أول درس في صفحة ${printedNumber(first)}`,
                ]
                  .filter(Boolean)
                  .join("، ")}
                colour={colour["--subject-edge"]}
                more="أو اختر درسك من الفهرس."
              />
              {first && (
                <Link
                  to="/book/$bookId/$page"
                  params={{ bookId, page: String(first.page) }}
                  className="app-key app-key-main"
                >
                  ابدأ من أول درس
                </Link>
              )}
            </>
          )}
          {!small && side}
        </section>
        <section aria-label={`فهرس ${kind}`} className="app-canvas">
          {contents.length > 0 && !locked ? (
            <PrintedContents contents={contents} {...shared} />
          ) : (
            <ContentsList parts={parts} locked={locked} {...shared} />
          )}
        </section>
        {small && side}
      </AppSheet>
    </>
  )
}

/** What the student stopped at, by the name printed over it. */
function PlaceName({
  bookId,
  page,
  activity_id,
}: {
  bookId: string
  page: number
  activity_id: string | null
}) {
  const { data } = useQuery(bookPageQuery(bookId, page))
  const found =
    data && activitiesOf(new Reading(data)).find(({ id }) => id === activity_id)
  return found && `، ${spoken(found.short)}`
}

/** D121: the student knows a page by the number printed on it. */
function GoToPage({
  book,
  pages,
  onFound,
}: {
  book: Book
  pages: PreparedPage[]
  /** The sheet whose line is shown on the contents page. */
  onFound: (page?: number) => void
}) {
  const navigate = Route.useNavigate()
  const id = useId()
  const [typed, setTyped] = useState("")
  const [asked, setAsked] = useState(false)
  const { data: lessons } = useSuspenseQuery(lessonsQuery(book.id))
  const numbers = pages.map(({ printed_page_number }) =>
    Number(printed_page_number ?? Number.NaN),
  )
  const known = numbers.filter((one) => one > 0)
  const wanted = westernDigits(typed).trim()
  const look = (text: string) =>
    pages.find(
      (one) => one.printed_page_number === String(Number(text) || text),
    )
  const found = wanted ? look(wanted) : undefined
  const lesson = found && lessonAt(lessons, found.page)?.lesson_name
  const outside =
    !/^\d+$/.test(wanted) ||
    Number(wanted) < Math.min(...known) ||
    Number(wanted) > Math.max(...known)
  const wrong = wanted ? !found : asked
  const words = !wanted
    ? "الرقم المطبوع على صفحة الكتاب."
    : found
      ? `صفحة ${wanted}${lesson ? ` في «${lesson}»` : ""}.`
      : outside && known.length > 0
        ? `صفحات هذا الكتاب من ${Math.min(...known)} إلى ${Math.max(...known)}.`
        : `صفحة ${wanted} غير مجهّزة بعد.`
  return (
    <form
      aria-label={`صفحة من ${BOOK_KIND[book.kind]}`}
      noValidate
      onSubmit={(event) => {
        event.preventDefault()
        if (found)
          navigate({
            to: "/book/$bookId/$page",
            params: { bookId: book.id, page: String(found.page) },
          })
        else {
          setAsked(true)
          document.getElementById(id)?.focus()
        }
      }}
      className="app-part bk-jump"
    >
      <label htmlFor={id} className="app-strong">
        عندك رقم الصفحة؟
      </label>
      <input
        id={id}
        name="page"
        inputMode="numeric"
        autoComplete="off"
        maxLength={4}
        value={typed}
        aria-invalid={wrong}
        aria-describedby={`${id}-words`}
        onChange={({ target }) => {
          setTyped(target.value)
          setAsked(false)
          onFound(look(westernDigits(target.value).trim())?.page)
        }}
      />
      <button type="submit" className="app-key">
        افتحها
      </button>
      <p
        id={`${id}-words`}
        aria-live="polite"
        className={`app-t14 ${wrong ? "app-no" : "app-soft"}`}
      >
        {words}
      </p>
    </form>
  )
}
