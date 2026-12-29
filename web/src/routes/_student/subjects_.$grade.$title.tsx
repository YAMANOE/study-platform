import { useQuery, useSuspenseQuery } from "@tanstack/react-query"
import { createFileRoute, Link } from "@tanstack/react-router"
import { useId, useState } from "react"

import { Arrow } from "@/components/book/arrow"
import { Books } from "@/components/book/book-tile"
import { EmptyPage } from "@/components/empty-page"
import { LockIcon } from "@/components/locked"
import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import type { Book, Lesson, PreparedPage } from "@/lib/api"
import {
  BOOK_KIND,
  booksQuery,
  GRADES,
  lessonsQuery,
  lessonTitle,
  pagesOf,
  pagesQuery,
  printedNumber,
  SEMESTERS,
  subjectsOf,
} from "@/lib/library"
import { booksLocked, myPlanQuery } from "@/lib/plan"
import { placesQuery } from "@/lib/practice"
import { usePageTitle } from "@/lib/use-page-title"
import { westernDigits } from "@/lib/validation"

/** An open subject: its books side by side, and the index of each (D14, D54). */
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
        <EmptyPage title="هذه المادة غير موجودة" text="اختر مادة من موادك." />
        <Button asChild variant="quiet">
          <Link to="/subjects">افتح موادي</Link>
        </Button>
      </>
    )

  const several = subject.books.some(
    ({ semester }) => semester !== subject.books[0].semester,
  )
  return (
    <>
      <div className="flex items-center gap-1">
        <Link
          to="/subjects"
          aria-label="رجوع"
          className="-ms-2.5 grid size-11 flex-none place-items-center rounded-chip"
        >
          <Arrow d="M4 12h16M14 6l6 6-6 6" />
        </Link>
        <h1 className="text-title">{subject.title}</h1>
      </div>
      <div className="mt-1.5">
        <Books subject={subject} places={places} locked={locked}>
          <p className="text-section">{GRADES[subject.grade]}</p>
        </Books>
      </div>
      <div className="mt-5 grid items-start gap-x-5 gap-y-9 lg:grid-cols-2">
        {subject.books.map((book) => (
          <BookIndex
            key={book.id}
            book={book}
            locked={locked}
            name={[
              `فهرس ${BOOK_KIND[book.kind]}`,
              several && SEMESTERS[book.semester],
            ]
              .filter(Boolean)
              .join("، ")}
          />
        ))}
      </div>
    </>
  )
}

/** The lessons known so far, under their units, in the order of the pages. */
function BookIndex({
  book,
  name,
  locked,
}: {
  book: Book
  name: string
  locked: boolean
}) {
  const { data: lessons } = useSuspenseQuery(lessonsQuery(book.id))
  const { data: pages } = useSuspenseQuery(pagesQuery(book.id))
  const heading = useId()
  const units: { name: string; lessons: Lesson[] }[] = []
  for (const lesson of lessons) {
    const unit = [
      lesson.unit_number && `الوحدة ${lesson.unit_number}`,
      lesson.unit_name,
    ]
      .filter(Boolean)
      .join(" · ")
    const last = units.at(-1)
    if (last?.name === unit) last.lessons.push(lesson)
    else units.push({ name: unit, lessons: [lesson] })
  }
  return (
    <section aria-labelledby={heading} className="flex flex-col gap-3">
      <h2 id={heading} className="text-section">
        {name}
      </h2>
      <GoToPage book={book} name={name} pages={pages} />
      {book.pages_prepared < book.page_count && (
        <p className="text-meta text-ink-secondary">
          لم يُجهَّز الكتاب كله بعد. هنا الدروس التي جُهِّزت صفحات منها فقط.
        </p>
      )}
      {units.map((unit) => (
        <div key={`${unit.name}/${unit.lessons[0].first_page}`}>
          <h3 className="text-meta font-bold text-ink-secondary">
            {unit.name}
          </h3>
          <ul>
            {unit.lessons.map((lesson) => (
              <LessonRow
                key={`${lesson.lesson_number}/${lesson.first_page}`}
                bookId={book.id}
                lesson={lesson}
                pages={pagesOf(lesson, pages)}
                trial={lesson.first_page === book.trial_lesson?.first_page}
                locked={locked}
              />
            ))}
          </ul>
        </div>
      ))}
    </section>
  )
}

function LessonRow({
  bookId,
  lesson,
  pages,
  trial,
  locked,
}: {
  bookId: string
  lesson: Lesson
  /** The subject's trial lesson, open to everyone (D238). */
  trial: boolean
  /** Whether only that one opens for this student. */
  locked: boolean
  /** The ones of this lesson that can be opened. */
  pages: PreparedPage[]
}) {
  const title = lessonTitle(lesson)
  const first = pages.find(({ page }) => page === lesson.first_page)
  const last = pages.find(({ page }) => page === lesson.last_page)
  const count = lesson.last_page - lesson.first_page + 1
  const range =
    first && last
      ? first === last
        ? `صفحة ${printedNumber(first)}`
        : `من صفحة ${printedNumber(first)} إلى صفحة ${printedNumber(last)}`
      : undefined
  const about = [
    lesson.lesson_name &&
      lesson.lesson_number &&
      `الدرس ${lesson.lesson_number}`,
    range,
  ]
    .filter(Boolean)
    .join(" · ")
  const text = (
    <>
      <span className="text-subject">{title}</span>
      {about && <span className="text-meta text-ink-secondary">{about}</span>}
      {trial && locked && (
        <span className="text-meta font-bold text-correct">
          الدرس التجريبي، مفتوح لك
        </span>
      )}
      {!trial && locked && (
        <span className="flex items-center gap-1 text-meta font-bold text-ink-secondary">
          <LockIcon className="size-4.5" />
          مقفل
        </span>
      )}
      {!lesson.prepared && (
        <span className="text-meta text-warning">
          {pages.length > 0
            ? `الدرس ناقص. الصفحات المجهّزة منه: ${pages.length} من ${count}`
            : "لم يُجهَّز هذا الدرس بعد."}
        </span>
      )}
    </>
  )
  return (
    <li className="flex items-center gap-3 border-b border-border">
      {pages.length > 0 ? (
        <Link
          to="/book/$bookId/$page"
          params={{ bookId, page: String(pages[0].page) }}
          className="flex min-h-14 min-w-0 flex-1 flex-col justify-center rounded-chip py-2 active:bg-brand-tint"
        >
          {text}
        </Link>
      ) : (
        <div className="flex min-h-14 min-w-0 flex-1 flex-col justify-center py-2">
          {text}
        </div>
      )}
      {pages.length > 0 && (
        <Link
          to="/book/$bookId/lesson/$first"
          params={{ bookId, first: String(lesson.first_page) }}
          aria-label={`ختام الدرس، ${title}`}
          className="flex min-h-11 flex-none items-center rounded-chip px-2.5 text-meta font-bold text-brand-link active:text-brand-pressed"
        >
          ختام الدرس
        </Link>
      )}
    </li>
  )
}

/** D121: the student knows a page by the number printed on it. */
function GoToPage({
  book,
  name,
  pages,
}: {
  book: Book
  name: string
  pages: PreparedPage[]
}) {
  const navigate = Route.useNavigate()
  const id = useId()
  const [error, setError] = useState("")
  return (
    <form
      aria-label={name}
      noValidate
      onSubmit={(event) => {
        event.preventDefault()
        const field = event.currentTarget.elements.namedItem("page")
        const typed = (field as HTMLInputElement).value
        const wanted = westernDigits(typed).trim()
        const found = pages.find(
          ({ printed_page_number }) => printed_page_number === wanted,
        )
        if (found)
          navigate({
            to: "/book/$bookId/$page",
            params: { bookId: book.id, page: String(found.page) },
          })
        else
          setError(
            wanted
              ? `صفحة ${wanted} ليست بين الصفحات المجهّزة من هذا الكتاب.`
              : "اكتب رقم الصفحة المطبوع في الكتاب.",
          )
      }}
    >
      <label htmlFor={id} className="text-meta">
        رقم الصفحة المطبوع في الكتاب
      </label>
      <div className="mt-1 flex items-center gap-2">
        <Input
          id={id}
          name="page"
          inputMode="numeric"
          autoComplete="off"
          aria-invalid={!!error}
          aria-describedby={`${id}-error`}
          onChange={() => setError("")}
          className="w-28"
        />
        <button
          type="submit"
          className="min-h-14 rounded-button bg-brand-tint px-5 text-section text-brand-link active:text-brand-pressed"
        >
          افتح الصفحة
        </button>
      </div>
      <p
        id={`${id}-error`}
        role="alert"
        className="text-meta text-wrong not-empty:pt-1"
      >
        {error}
      </p>
    </form>
  )
}
