import { useQuery, useSuspenseQuery } from "@tanstack/react-query"
import { createFileRoute, Link } from "@tanstack/react-router"
import { useId } from "react"

import { AppSheet } from "@/components/app/frame"
import { Icon } from "@/components/app/icon"
import { LockIcon } from "@/components/locked"
import { RichText } from "@/components/rich-text"
import { DRAWN, Drawn } from "@/components/subjects/drawn"
import { Begin, GoOn } from "@/components/subjects/lead"
import { useStop } from "@/components/subjects/place"
import { Search, Title } from "@/components/subjects/title"
import type {
  Book,
  Lesson,
  OtherPart,
  PreparedPage,
  StoredPlace,
} from "@/lib/api"
import {
  BOOK_KIND,
  booksQuery,
  lessonAt,
  lessonsQuery,
  lessonTitle,
  otherPartsQuery,
  pagesOf,
  pagesQuery,
  printedNumber,
  SEMESTERS,
  subjectStyle,
  subjectsOf,
} from "@/lib/library"
import { booksLocked, myPlanQuery } from "@/lib/plan"
import { placesQuery } from "@/lib/practice"
import { pageOf, searchOf } from "@/lib/subjects"
import { usePageTitle } from "@/lib/use-page-title"
import { cn } from "@/lib/utils"

/** A subject: its two books, each with the place and the index of its own (D14, D54). */
export const Route = createFileRoute("/_student/subjects_/$grade/$title")({
  loader: async ({ context: { queryClient }, params }) => {
    const [books] = await Promise.all([
      queryClient.ensureQueryData(booksQuery),
      queryClient.fetchQuery(placesQuery),
      queryClient.prefetchQuery(myPlanQuery),
    ])
    const own = subjectOf(books, params)?.books ?? []
    await Promise.all(
      own.flatMap(({ id }) => [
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
  <Link to="/subjects" aria-label="ارجع إلى موادي" className="app-square">
    <Icon name="back" size={24} />
  </Link>
)

function SubjectPage() {
  const params = Route.useParams()
  const { data: books } = useSuspenseQuery(booksQuery)
  const { data: places } = useSuspenseQuery(placesQuery)
  const { data: mine } = useQuery(myPlanQuery)
  const locked = booksLocked(mine)
  const subject = subjectOf(books, params)
  usePageTitle(params.title)
  if (!subject)
    return (
      <>
        <Title back={back}>هذه المادة غير موجودة</Title>
        <AppSheet className="app-sheet-plain">
          <p>اختر مادة من موادك.</p>
        </AppSheet>
      </>
    )

  const own = subject.books
  const placeOf = ({ id }: Book) => places.find(({ book_id }) => book_id === id)
  const last = places.find((place) =>
    own.some(({ id }) => id === place.book_id),
  )
  const lastBook = own.find(({ id }) => id === last?.book_id)
  const several = own.some(({ semester }) => semester !== own[0].semester)
  return (
    <>
      <Title
        back={back}
        tool={
          <Search>
            {own.length > 1 ? "ابحث في الكتابين" : "ابحث في الكتاب"}
          </Search>
        }
      >
        {subject.title}
      </Title>
      <AppSheet
        style={subjectStyle(subject.title) as React.CSSProperties}
        className="sj-subject-page"
      >
        <section aria-label="التالي" className="app-panel">
          {last && lastBook ? (
            <GoOn state="آخر ما فتحته" book={lastBook} place={last} />
          ) : (
            <FirstLesson books={own} locked={locked} />
          )}
          <div className="app-part sj-whole">
            <div className="app-act sj-waits">
              <Drawn d={DRAWN.exam} />
              <span>
                أسئلة السنوات
                <small>غير جاهزة بعد.</small>
              </span>
            </div>
            <Link to="/progress" className="app-act">
              <Icon name="progress" />
              <span>
                أين وصلت؟
                <small>ما سُجّل من عملك في موادك.</small>
              </span>
              <Icon name="next" />
            </Link>
          </div>
        </section>
        <div
          className={cn("app-canvas sj-pair", own.length === 1 && "sj-solo")}
        >
          {own.map((book) => (
            <BookCard
              key={book.id}
              book={book}
              name={[BOOK_KIND[book.kind], several && SEMESTERS[book.semester]]
                .filter(Boolean)
                .join("، ")}
              place={placeOf(book)}
              // The other book's place says which unit the student is in.
              beside={last}
              locked={locked}
            />
          ))}
        </div>
      </AppSheet>
    </>
  )
}

function FirstLesson({ books, locked }: { books: Book[]; locked: boolean }) {
  const tried = locked && books.find(({ trial_lesson }) => trial_lesson)
  const book = tried || books[0]
  const { data: lessons } = useSuspenseQuery(lessonsQuery(book.id))
  const { data: pages } = useSuspenseQuery(pagesQuery(book.id))
  const first = (tried ? tried.trial_lesson : undefined) || lessons[0]
  const page = first && pagesOf(first, pages)[0]
  return (
    <Begin
      title="ابدأ من أي درس"
      book={book}
      first={page?.page}
      number={page && printedNumber(page)}
      trial={!!tried}
    />
  )
}

type Row = Lesson | OtherPart
const nameOfRow = (row: Row) =>
  "title" in row ? (row.title ?? "") : lessonTitle(row)

/** One book: where the student stopped in it, and the unit of that place. */
function BookCard({
  book,
  name,
  place,
  beside,
  locked,
}: {
  book: Book
  name: string
  place?: StoredPlace
  beside?: StoredPlace
  locked: boolean
}) {
  const heading = useId()
  const { data: lessons } = useSuspenseQuery(lessonsQuery(book.id))
  const { data: parts } = useSuspenseQuery(otherPartsQuery(book.id))
  const { data: pages } = useSuspenseQuery(pagesQuery(book.id))
  const { data: besideLessons } = useQuery({
    ...lessonsQuery(beside?.book_id ?? ""),
    enabled: !!beside,
  })
  const stop = useStop(place)
  const here =
    place && (lessonAt(lessons, place.page) ?? lessonAt(parts, place.page))
  const near = !place && beside && lessonAt(besideLessons ?? [], beside.page)
  const start = pages.find(({ page }) => page === lessons[0]?.first_page)

  const units = [...new Set(lessons.map(({ unit_number }) => unit_number))]
  const wanted = (here ?? (near || undefined))?.unit_number
  const unit = units.find((one) => one !== null && one === wanted) ?? units[0]
  const inside = (row: Row) => row.unit_number === unit
  const rows: Row[] = [
    ...lessons.filter(inside),
    // The unit's opening prints no name but the unit's own, which is over the list.
    ...parts.filter((row) => inside(row) && row.title && unit !== null),
  ].sort((a, b) => a.first_page - b.first_page)
  const unitName = lessons.find(inside)?.unit_name

  return (
    <section aria-labelledby={heading} data-book={book.id} className="sj-card">
      <h2 id={heading} className={cn("sj-head", !place && "sj-head-new")}>
        {name}
      </h2>
      <div className="sj-stop">
        {place ? (
          <>
            <p className="app-t14 app-soft">توقفت في صفحة {pageOf(place)}</p>
            <p className="sj-t20">{place.lesson_name ?? name}</p>
            <p className="app-t14 app-soft">{stop}</p>
            <Link
              to="/book/$bookId/$page"
              params={{ bookId: book.id, page: String(place.page) }}
              search={searchOf(place)}
              className="app-key"
            >
              افتح صفحة {pageOf(place)}
            </Link>
          </>
        ) : (
          <>
            <p className="app-t14 app-soft">لم تفتحه بعد</p>
            <p className="sj-t20">ابدأ من أي درس</p>
            <p className="app-t14 app-soft">
              {start && `أول درس في صفحة ${printedNumber(start)}`}
            </p>
            {start && (
              <Link
                to="/book/$bookId/$page"
                params={{ bookId: book.id, page: String(start.page) }}
                className="app-key"
              >
                ابدأ من أوله
              </Link>
            )}
          </>
        )}
      </div>
      {(unit || unitName) && (
        <h3 className="sj-unit app-t14 app-soft">
          {[unit && `الوحدة ${unit}`, unitName].filter(Boolean).join("، ")}
        </h3>
      )}
      <ul>
        {rows.map((row) => (
          <LessonRow
            key={row.first_page}
            bookId={book.id}
            row={row}
            pages={pagesOf(row, pages)}
            here={!!place && row === here}
            open={
              !locked ||
              (!("title" in row) &&
                row.first_page === book.trial_lesson?.first_page)
            }
            trial={locked}
          />
        ))}
      </ul>
      {book.pages_prepared < book.page_count && (
        <p className="sj-partly app-t14 app-soft">
          المجهّز منه {book.pages_prepared} من {book.page_count} صفحة
        </p>
      )}
      <div className="sj-all">
        <Link
          to="/book/$bookId"
          params={{ bookId: book.id }}
          aria-label={`فهرس ${name}`}
          className="app-quiet"
        >
          <span className="sj-wide">فهرس {name}</span>
          <span className="sj-small">الفهرس كاملًا</span>
        </Link>
      </div>
    </section>
  )
}

/** A lesson, or what stands between two, by its name and its printed page. */
function LessonRow({
  bookId,
  row,
  pages,
  here,
  open,
  trial,
}: {
  bookId: string
  row: Row
  /** The ones of it that can be opened. */
  pages: PreparedPage[]
  here: boolean
  /** Whether it opens for this student. */
  open: boolean
  /** Whether only the trial lesson does. */
  trial: boolean
}) {
  const title = nameOfRow(row)
  const count = row.last_page - row.first_page + 1
  const about = !pages.length
    ? "غير مجهّز بعد"
    : pages.length < count
      ? `المجهّز منه ${pages.length} من ${count}`
      : trial && open
        ? "الدرس التجريبي، مفتوح لك"
        : undefined
  const text = (
    <>
      <div className="min-w-0">
        <RichText text={title} fallback={title.replaceAll("$", "")} />
        {about && <small className="app-t14">{about}</small>}
      </div>
      <span className="sj-page-number">
        {!open && (
          <>
            <LockIcon className="size-4" />
            <span className="sr-only">مقفل</span>
          </>
        )}
        {pages.length > 0 && (
          <>
            <span className="sr-only">صفحة </span>
            {printedNumber(pages[0])}
          </>
        )}
      </span>
    </>
  )
  return (
    <li>
      {pages.length > 0 ? (
        <Link
          to="/book/$bookId/$page"
          params={{ bookId, page: String(pages[0].page) }}
          data-here={here || undefined}
          className="sj-line"
        >
          {text}
        </Link>
      ) : (
        <div className="sj-line sj-line-missing">{text}</div>
      )}
    </li>
  )
}
