import { useQuery, useSuspenseQuery } from "@tanstack/react-query"
import { createFileRoute, Link } from "@tanstack/react-router"

import { AppSheet } from "@/components/app/frame"
import { Icon } from "@/components/app/icon"
import { DRAWN, Drawn } from "@/components/subjects/drawn"
import { Begin, GoOn } from "@/components/subjects/lead"
import { Search, Title } from "@/components/subjects/title"
import type { Book, StoredPlace } from "@/lib/api"
import {
  BOOK_KIND,
  booksQuery,
  lessonsQuery,
  pagesQuery,
  printedNumber,
  SEMESTERS,
  type Subject,
  subjectStyle,
} from "@/lib/library"
import { booksLocked, myPlanQuery } from "@/lib/plan"
import { placesQuery } from "@/lib/practice"
import { meQuery } from "@/lib/student"
import { classLine, fieldName, pageOf, searchOf, shelfOf } from "@/lib/subjects"
import { usePageTitle } from "@/lib/use-page-title"
import { cn } from "@/lib/utils"

/** «موادي»: the subjects of the student's class, each with its books (D09). */
export const Route = createFileRoute("/_student/subjects")({
  loader: async ({ context: { queryClient } }) => {
    await Promise.all([
      queryClient.ensureQueryData(booksQuery),
      // Fetched at every visit: the student has just come from a book.
      queryClient.fetchQuery(placesQuery),
      // Only for what is open: without it the books are listed all the same.
      queryClient.prefetchQuery(myPlanQuery),
    ])
  },
  component: SubjectsPage,
})

function SubjectsPage() {
  const { data: books } = useSuspenseQuery(booksQuery)
  const { data: places } = useSuspenseQuery(placesQuery)
  const { data: me } = useQuery(meQuery)
  const { data: mine } = useQuery(myPlanQuery)
  usePageTitle("موادي")
  if (!me) return null
  const locked = booksLocked(mine)
  const subjects = shelfOf(books, me.grade)
  const own = subjects.flatMap((subject) => subject.books)
  // The last book read comes first.
  const last = places.find((place) =>
    own.some(({ id }) => id === place.book_id),
  )
  const lastBook = own.find(({ id }) => id === last?.book_id)
  const field = fieldName(me.track)

  return (
    <>
      <Title
        note={classLine(me.grade, me.track)}
        tool={<Search>ابحث في كتبك</Search>}
      >
        موادي
      </Title>
      <AppSheet className="sj-subjects">
        <section aria-label="التالي" className="app-panel">
          {last && lastBook ? (
            <GoOn state="توقفت هنا" book={lastBook} place={last} />
          ) : (
            own.length > 0 && <FirstBook books={own} locked={locked} />
          )}
          <div className="app-part sj-more">
            <Link to="/exams" className="app-act">
              <Drawn d={DRAWN.exam} />
              امتحاناتي
              <Icon name="next" />
            </Link>
          </div>
        </section>
        <section aria-label="كل مادة بكتابيها" className="app-canvas">
          <ul>
            {subjects.map((subject) => (
              <SubjectRow
                key={subject.title}
                subject={subject}
                places={places}
                latest={lastBook}
                locked={locked}
              />
            ))}
          </ul>
          <p className="sj-rest app-t14 app-soft">
            {field
              ? `باقي مواد حقلك (${field}) غير جاهزة بعد.`
              : "باقي مواد صفّك غير جاهزة بعد."}
          </p>
        </section>
      </AppSheet>
    </>
  )
}

/** Before any book was opened: the first lesson of the first one. */
function FirstBook({ books, locked }: { books: Book[]; locked: boolean }) {
  const tried = locked && books.find(({ trial_lesson }) => trial_lesson)
  const book = tried || books[0]
  const { data: lessons } = useQuery(lessonsQuery(book.id))
  const { data: pages } = useQuery(pagesQuery(book.id))
  const first = tried
    ? tried.trial_lesson?.first_page
    : pages?.find(({ page }) => page === lessons?.[0]?.first_page)?.page
  const page = pages?.find((one) => one.page === first)
  return (
    <Begin
      title="ابدأ من أي كتاب"
      book={book}
      first={first}
      number={page && printedNumber(page)}
      trial={!!tried}
    />
  )
}

function SubjectRow({
  subject: { title, grade, books },
  places,
  latest,
  locked,
}: {
  subject: Subject
  places: StoredPlace[]
  /** The book the blue key goes on in. */
  latest?: Book
  locked: boolean
}) {
  const several = books.some(({ semester }) => semester !== books[0].semester)
  const dot = <i aria-hidden="true" className="sj-dot" />
  return (
    <li
      data-subject={title}
      style={subjectStyle(title) as React.CSSProperties}
      className="sj-subject"
    >
      <div className="sj-name">
        {books.length > 0 ? (
          <h2>
            <Link
              to="/subjects/$grade/$title"
              params={{ grade: String(grade), title }}
            >
              {dot}
              {title}
              <Icon name="next" />
            </Link>
          </h2>
        ) : (
          <h2>
            <span>
              {dot}
              {title}
            </span>
          </h2>
        )}
        {latest?.title === title && (
          <p className="app-t14 app-soft">آخر مادة فتحتها</p>
        )}
      </div>
      {books.map((book) => (
        <BookBlock
          key={book.id}
          book={book}
          place={places.find(({ book_id }) => book_id === book.id)}
          current={book === latest}
          semester={several}
          locked={locked}
        />
      ))}
      {books.length === 0 && (
        <p className="sj-only app-t14 app-soft">كتبها غير جاهزة بعد.</p>
      )}
      {books.length === 1 && (
        <p className="sj-only app-t14 app-soft">
          الجاهز منها {BOOK_KIND[books[0].kind]} فقط.
        </p>
      )}
    </li>
  )
}

/** Coloured where the student has a place in it, white before it is opened. */
function BookBlock({
  book,
  place,
  current,
  semester,
  locked,
}: {
  book: Book
  place?: StoredPlace
  current: boolean
  semester: boolean
  locked: boolean
}) {
  const name = [BOOK_KIND[book.kind], semester && SEMESTERS[book.semester]]
    .filter(Boolean)
    .join("، ")
  const missing = book.pages_prepared < book.page_count && (
    <span className="sj-lesson">
      المجهّز منه {book.pages_prepared} من {book.page_count} صفحة
    </span>
  )
  if (place)
    return (
      <Link
        to="/book/$bookId/$page"
        params={{ bookId: book.id, page: String(place.page) }}
        search={searchOf(place)}
        data-book={book.id}
        className={cn("sj-book sj-book-here", current && "sj-book-current")}
      >
        <b>{name}</b>
        <span className="sj-number">صفحة {pageOf(place)}</span>
        {place.lesson_name && (
          <span className="sj-lesson">{place.lesson_name}</span>
        )}
        {missing}
      </Link>
    )
  // Without a plan only the trial lesson opens (D238).
  const trial = locked ? book.trial_lesson : null
  const rest = (
    <>
      <b>{name}</b>
      <span className="sj-lesson">
        {trial ? "الدرس التجريبي مفتوح لك" : "لم تفتحه بعد"}
      </span>
      {missing}
    </>
  )
  return trial ? (
    <Link
      to="/book/$bookId/$page"
      params={{ bookId: book.id, page: String(trial.first_page) }}
      data-book={book.id}
      className="sj-book"
    >
      {rest}
    </Link>
  ) : (
    <Link
      to="/book/$bookId"
      params={{ bookId: book.id }}
      data-book={book.id}
      className="sj-book"
    >
      {rest}
    </Link>
  )
}
