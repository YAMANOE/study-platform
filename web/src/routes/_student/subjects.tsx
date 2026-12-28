import {
  useQuery,
  useSuspenseQueries,
  useSuspenseQuery,
} from "@tanstack/react-query"
import { createFileRoute, Link } from "@tanstack/react-router"

import { EmptyPage } from "@/components/empty-page"
import type { Book, Lesson } from "@/lib/api"
import {
  BOOK_KIND,
  booksQuery,
  lessonsQuery,
  loadLibrary,
  subjectColours,
} from "@/lib/library"
import { meQuery } from "@/lib/student"
import { usePageTitle } from "@/lib/use-page-title"
import { cn } from "@/lib/utils"

/** «موادي»: the student book and the workbook are two entries (D14, D54). */
export const Route = createFileRoute("/_student/subjects")({
  loader: ({ context }) => loadLibrary(context.queryClient),
  component: SubjectsPage,
})

const GRADES: Record<number, string> = { 11: "الحادي عشر", 12: "الثاني عشر" }
const SEMESTERS: Record<number, string> = { 1: "الأول", 2: "الثاني" }

function SubjectsPage() {
  const { data: books } = useSuspenseQuery(booksQuery)
  if (books.length === 0)
    return <EmptyPage title="موادي" text="لا توجد كتب بعد." />
  return <Library books={books} />
}

function Library({ books }: { books: Book[] }) {
  usePageTitle("موادي")
  const lessons = useSuspenseQueries({
    queries: books.map(({ id }) => lessonsQuery(id)),
  })
  const { data: me } = useQuery(meQuery)
  // What can be opened comes first, and the student's own grade before others.
  const shelf = books
    .map((book, index) => ({
      book,
      lessons: lessons[index].data.filter(({ prepared }) => prepared),
    }))
    .sort(
      (a, b) =>
        Number(b.lessons.length > 0) - Number(a.lessons.length > 0) ||
        Number(b.book.grade === me?.grade) - Number(a.book.grade === me?.grade),
    )

  return (
    <>
      <h1 className="text-title">موادي</h1>
      <ul className="mt-3 grid items-start gap-3 lg:grid-cols-2">
        {shelf.map(({ book, lessons }) => (
          <BookCard key={book.id} book={book} lessons={lessons} />
        ))}
      </ul>
    </>
  )
}

function BookCard({ book, lessons }: { book: Book; lessons: Lesson[] }) {
  return (
    <li
      className={cn(
        "flex flex-col gap-3 rounded-current-task p-2",
        subjectColours(book.title),
      )}
    >
      <div className="px-2.5 pt-2">
        <h2 className="text-section">
          {book.title} · {BOOK_KIND[book.kind]}
        </h2>
        <p className="text-meta">
          الصف {GRADES[book.grade] ?? book.grade} · الفصل{" "}
          {SEMESTERS[book.semester] ?? book.semester}
        </p>
      </div>
      {lessons.length === 0 && (
        <p className="px-2.5 pb-2 text-body">لم يُجهَّز درس من هذا الكتاب بعد.</p>
      )}
      <ul className="flex flex-col gap-2 empty:hidden">
        {lessons.map((lesson) => (
          <LessonRow
            key={`${lesson.unit_number}/${lesson.lesson_number}/${lesson.first_page}`}
            bookId={book.id}
            lesson={lesson}
          />
        ))}
      </ul>
    </li>
  )
}

function LessonRow({ bookId, lesson }: { bookId: string; lesson: Lesson }) {
  return (
    <li>
      <Link
        to="/book/$bookId/$page"
        params={{ bookId, page: String(lesson.first_page) }}
        className="flex min-h-14 flex-col rounded-button bg-surface px-3.5 py-2 text-ink active:bg-brand-tint"
      >
        <span className="text-subject">
          {lesson.lesson_name ?? `الدرس ${lesson.lesson_number ?? ""}`}
        </span>
        <span className="text-meta text-ink-secondary">
          {[
            lesson.unit_name,
            lesson.lesson_number && `الدرس ${lesson.lesson_number}`,
          ]
            .filter(Boolean)
            .join(" · ")}
        </span>
      </Link>
    </li>
  )
}
