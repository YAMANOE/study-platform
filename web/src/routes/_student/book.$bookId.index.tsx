import { useQuery, useSuspenseQuery } from "@tanstack/react-query"
import {
  createFileRoute,
  type ErrorComponentProps,
  Link,
  notFound,
} from "@tanstack/react-router"
import { useId, useRef, useState } from "react"

import { AppSheet } from "@/components/app/frame"
import { Icon } from "@/components/app/icon"
import { useSmall } from "@/components/app/small"
import { BookError } from "@/components/book/book-error"
import { ContentsList, PrintedContents } from "@/components/book/contents"
import { Search, Solo, Title } from "@/components/subjects/title"
import { ApiError, type Lesson, type PreparedPage } from "@/lib/api"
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
    <AppSheet className="app-sheet-plain sj-alone">
      <p role="status">جارٍ التحميل…</p>
    </AppSheet>
  ),
  errorComponent: ({ error }: ErrorComponentProps) => (
    <AppSheet className="app-sheet-plain sj-alone">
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
  const jump = useJump(bookId, pages, lessons)
  const book = books.find(({ id }) => id === bookId)
  const kind = book ? BOOK_KIND[book.kind] : ""
  usePageTitle(`فهرس ${kind}`)
  if (!book) throw notFound()

  const place = places.find((one) => one.book_id === bookId)
  const first = pages.find(({ page }) => page === lessons[0]?.first_page)
  const other = subjectsOf(books, book.grade)
    .find(({ title }) => title === book.title)
    ?.books.find((one) => one.semester === book.semester && one !== book)
  const shared = { book, pages, lessons, place, found: jump.found?.page }

  const swap = other && (
    <Link
      to="/book/$bookId"
      params={{ bookId: other.id }}
      className="app-quiet sj-quiet-icon"
    >
      <Icon name="subjects" />
      فهرس {BOOK_KIND[other.kind]}
    </Link>
  )
  const search = (
    <Search>{other ? "ابحث في الكتابين" : "ابحث في الكتاب"}</Search>
  )
  const strip = (
    <>
      {place ? (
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
          className="app-key app-key-main bk-go"
        >
          كمّل من مكانك
          <small>صفحة {place.printed_page_number ?? place.page}</small>
        </Link>
      ) : (
        first && (
          <Link
            to="/book/$bookId/$page"
            params={{ bookId, page: String(first.page) }}
            className="app-key app-key-main bk-go"
          >
            ابدأ من أول درس
            <small>صفحة {printedNumber(first)}</small>
          </Link>
        )
      )}
      <JumpForm {...jump} name={kind} />
    </>
  )
  // The answer to a number takes the place of the quiet words.
  const words = (tip?: string) => (
    <p
      id={jump.answer}
      aria-live="polite"
      className={jump.wrong ? "app-no" : ""}
    >
      {jump.words ?? (
        <>
          {tip}
          {place?.activity_id && <PlaceName bookId={bookId} {...place} />}
        </>
      )}
    </p>
  )
  const printed = contents.length > 0 && !locked

  return (
    <Solo
      top={
        <Title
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
          corner={small && search}
          tool={
            !small && (
              <>
                {swap}
                {search}
              </>
            )
          }
        >
          فهرس {kind}
        </Title>
      }
    >
      <section
        aria-label={`فهرس ${kind}`}
        style={subjectStyle(book.title) as React.CSSProperties}
        className="bk-index"
      >
        {printed ? (
          <PrintedContents
            contents={contents}
            strip={strip}
            words={words}
            end={small && swap}
            {...shared}
          />
        ) : (
          <>
            <div className="bk-strip">{strip}</div>
            <div className="bk-under-strip">
              {words()}
              {small && swap}
            </div>
            <div className="app-sheet sj-card">
              <ContentsList parts={parts} locked={locked} {...shared} />
            </div>
          </>
        )}
      </section>
    </Solo>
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
  return found && ` توقفت عند ${spoken(found.short)}.`
}

/** D121: the student knows a page by the number printed on it. */
function useJump(bookId: string, pages: PreparedPage[], lessons: Lesson[]) {
  const navigate = Route.useNavigate()
  const input = useRef<HTMLInputElement>(null)
  const answer = useId()
  const [{ of, typed, asked }, setState] = useState({
    of: bookId,
    typed: "",
    asked: false,
  })
  // The other book begins with an empty field.
  const own = of === bookId
  const wanted = own ? westernDigits(typed).trim() : ""
  const numbers = pages
    .map(({ printed_page_number }) => Number(printed_page_number ?? Number.NaN))
    .filter((one) => one > 0)
  const found = wanted
    ? pages.find(
        (one) => one.printed_page_number === String(Number(wanted) || wanted),
      )
    : undefined
  const lesson = found && lessonAt(lessons, found.page)?.lesson_name
  const [least, most] = [Math.min(...numbers), Math.max(...numbers)]
  const outside =
    !/^\d+$/.test(wanted) || Number(wanted) < least || Number(wanted) > most
  return {
    input,
    answer,
    found,
    typed: own ? typed : "",
    wrong: wanted ? !found : own && asked,
    words: !wanted
      ? own && asked
        ? "اكتب الرقم المطبوع على صفحة الكتاب."
        : undefined
      : found
        ? `صفحة ${wanted}${lesson ? ` في «${lesson}»` : ""}.`
        : outside && numbers.length > 0
          ? `الكتاب من ${least} لـ ${most}.`
          : `صفحة ${wanted} غير مجهّزة بعد.`,
    type: (next: string) => setState({ of: bookId, typed: next, asked: false }),
    open() {
      if (found)
        return navigate({
          to: "/book/$bookId/$page",
          params: { bookId, page: String(found.page) },
        })
      setState({ of: bookId, typed: own ? typed : "", asked: true })
      input.current?.focus()
    },
  }
}

function JumpForm({
  input,
  answer,
  typed,
  wrong,
  type,
  open,
  name,
}: ReturnType<typeof useJump> & { name: string }) {
  return (
    <form
      aria-label={`صفحة من ${name}`}
      noValidate
      onSubmit={(event) => {
        event.preventDefault()
        open()
      }}
      className="bk-number"
    >
      <input
        ref={input}
        name="page"
        inputMode="numeric"
        autoComplete="off"
        maxLength={4}
        placeholder="رقم الصفحة"
        aria-label="رقم الصفحة المطبوع على صفحة الكتاب"
        value={typed}
        aria-invalid={wrong}
        aria-describedby={answer}
        onChange={({ target }) => type(target.value)}
      />
      <button type="submit" className="app-key">
        افتحها
      </button>
    </form>
  )
}
