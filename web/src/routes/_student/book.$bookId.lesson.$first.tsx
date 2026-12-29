import { useQuery, useSuspenseQuery } from "@tanstack/react-query"
import { createFileRoute, Link } from "@tanstack/react-router"

import { Arrow } from "@/components/book/arrow"
import { BookError } from "@/components/book/book-error"
import { RichText } from "@/components/rich-text"
import { Button } from "@/components/ui/button"
import { type ActivityWork, ApiError } from "@/lib/api"
import { lessonExamsQuery } from "@/lib/exam"
import {
  BOOK_KIND,
  booksQuery,
  elementKey,
  lessonsQuery,
  lessonTitle,
  otherPartsQuery,
  pagesOf,
  pagesQuery,
  partTitle,
  printedNumber,
  subjectColours,
} from "@/lib/library"
import { lessonWorkQuery } from "@/lib/practice"
import { usePageTitle } from "@/lib/use-page-title"
import { cn } from "@/lib/utils"

/**
 * «ختام الدرس» (D25, D120): after the lesson's last page and before what comes
 * next, or straight from the index. It is the platform's page, not the book's.
 */
export const Route = createFileRoute("/_student/book/$bookId/lesson/$first")({
  loader: async ({ context: { queryClient }, params: { bookId, first } }) => {
    const [, { lessons }] = await Promise.all([
      queryClient.ensureQueryData(booksQuery),
      queryClient.ensureQueryData(lessonsQuery(bookId)),
      queryClient.ensureQueryData(pagesQuery(bookId)),
    ])
    if (!lessons.some(({ first_page }) => String(first_page) === first))
      throw new ApiError(404, "lesson_not_found")
    await queryClient.fetchQuery(lessonWorkQuery(bookId, Number(first)))
  },
  pendingComponent: () => (
    <p role="status" className="py-4 text-body">
      جارٍ التحميل…
    </p>
  ),
  errorComponent: BookError,
  component: LessonEnd,
})

const EXAM = "امتحان الدرس"

/** The five ways in of D124. Only the exam has anything behind it yet. */
const ENTRIES = [
  "ملخّص الدرس",
  "الخرائط الذهنية",
  "اختبر نفسك",
  EXAM,
  "أسئلة السنوات",
]

function LessonEnd() {
  const { bookId, first } = Route.useParams()
  const { data: books } = useSuspenseQuery(booksQuery)
  const { data: lessons } = useSuspenseQuery(lessonsQuery(bookId))
  const { data: parts } = useSuspenseQuery(otherPartsQuery(bookId))
  const { data: pages } = useSuspenseQuery(pagesQuery(bookId))
  const { data: work } = useSuspenseQuery(
    lessonWorkQuery(bookId, Number(first)),
  )
  // Without it the entry says that nothing is prepared, and the page stands.
  const { data: exams = [] } = useQuery(lessonExamsQuery(bookId, Number(first)))
  const book = books.find(({ id }) => id === bookId)
  const lesson = lessons.find(({ first_page }) => String(first_page) === first)
  const title = lesson ? lessonTitle(lesson) : ""
  usePageTitle(`ختام الدرس، ${title}`)
  if (!book || !lesson) return null

  // What comes after in the book itself: a lesson, or a page between two.
  const after = pages.find(({ page }) => page === lesson.last_page + 1)
  const next = lessons.find(({ first_page }) => first_page === after?.page)
  // A unit's last lesson is followed by its test, which has a name too.
  const part = parts.find(({ first_page }) => first_page === after?.page)
  const last = pagesOf(lesson, pages).at(-1)
  const number = (page: number) => {
    const found = pages.find((one) => one.page === page)
    return found ? printedNumber(found) : String(page)
  }

  const examples = work.filter(({ kind }) => kind === "example")
  const questions = work.filter(({ kind }) => kind === "question")
  const watched = examples.filter(({ explanation }) => explanation)
  const rest = questions.filter(({ sheet_written }) => !sheet_written)

  return (
    <div className="flex w-full max-w-160 flex-col gap-5 lg:mx-auto">
      <div>
        <div className="flex items-center gap-1">
          <Link
            to="/subjects/$grade/$title"
            params={{ grade: String(book.grade), title: book.title }}
            aria-label="رجوع"
            className="-ms-2.5 grid size-11 flex-none place-items-center rounded-chip"
          >
            <Arrow d="M4 12h16M14 6l6 6-6 6" />
          </Link>
          <h1 className="text-title">ختام الدرس</h1>
        </div>
        <p className="text-section">{title}</p>
        <p className="mt-1.5 flex flex-wrap items-center gap-2 text-meta text-ink-secondary">
          <span
            className={cn(
              "rounded-chip px-2.5 py-0.5 font-bold",
              subjectColours(book.title),
            )}
          >
            {book.title}
          </span>
          {BOOK_KIND[book.kind]}
        </p>
      </div>

      <div className="flex flex-col gap-2">
        {after ? (
          <Button asChild className="grid place-items-center py-2 text-center">
            <Link
              to="/book/$bookId/$page"
              params={{ bookId, page: String(after.page) }}
            >
              {next
                ? `الدرس التالي: ${lessonTitle(next)}`
                : part
                  ? `التالي: ${partTitle(part)}`
                  : "تابع في الكتاب"}
            </Link>
          </Button>
        ) : (
          <p className="rounded-task bg-info-tint p-3.5 text-body">
            {lesson.last_page >= book.page_count
              ? "وصلت إلى آخر الكتاب."
              : "ما بعد هذا الدرس في الكتاب غير مجهّز بعد."}
          </p>
        )}
        {rest.length > 0 && (
          <p className="text-meta text-ink-secondary">
            تستطيع المتابعة وإن بقيت تمارين دون حل، والرجوع إليها متى أردت.
          </p>
        )}
        {last && (
          <Button asChild variant="quiet">
            <Link
              to="/book/$bookId/$page"
              params={{ bookId, page: String(last.page) }}
            >
              ارجع إلى الدرس
            </Link>
          </Button>
        )}
      </div>

      <section aria-labelledby="work" className="flex flex-col gap-2">
        <h2 id="work" className="text-section">
          ما فعلته في هذا الدرس
        </h2>
        {!lesson.prepared && (
          <p className="text-meta text-warning">
            الدرس ناقص. الأعداد هنا للصفحات المجهّزة منه فقط.
          </p>
        )}
        <Row
          name="أمثلة فتحت شرحها"
          of={examples.length}
          activities={watched}
          open="video"
          number={number}
          note={({ explanation }) =>
            explanation === "finished" ? "وصلت إلى آخره" : undefined
          }
        />
        <Row
          name="أسئلة كتبت حلّها في MathLab"
          of={questions.length}
          activities={questions.filter(({ sheet_written }) => sheet_written)}
          open="mathlab"
          number={number}
        />
        <Row
          name="أمثلة كتبت حلّها في MathLab"
          of={examples.length}
          activities={examples.filter(({ sheet_written }) => sheet_written)}
          open="mathlab"
          number={number}
        />
        <Row
          name="أسئلة فتحت لها تلميحًا"
          of={questions.length}
          activities={questions.filter(({ hints_opened }) => hints_opened > 0)}
          open="open"
          number={number}
          note={({ hints_opened }) =>
            hints_opened === 2 ? "التلميحان" : "تلميح واحد"
          }
        />
        <Row
          name="أسئلة أظهرت حلّها"
          of={questions.length}
          activities={questions.filter(
            ({ solution_opened }) => solution_opened,
          )}
          open="open"
          number={number}
        />
        <Row
          name="أسئلة لم تكتب لها حلًّا هنا"
          of={questions.length}
          activities={rest}
          open="open"
          number={number}
          about="قد تكون حللتها على الورق. لا تُحسب خطأً."
        />
        <p data-mastery className="rounded-task bg-info-tint p-3.5 text-body">
          لا نعرض تقديرًا لإتقانك بعد. الإتقان يُقدَّر من تصحيح حلّك، والتصحيح غير
          جاهز. وفتح تلميح أو حل ليس دليل ضعف.
        </p>
      </section>

      <section aria-labelledby="entries" className="flex flex-col gap-2">
        <h2 id="entries" className="text-section">
          راجع الدرس
        </h2>
        <ul>
          {ENTRIES.map((name) => (
            <li
              key={name}
              className="flex min-h-11 items-center justify-between gap-3 border-b border-border text-body"
            >
              {name}
              {name === EXAM && exams.length > 0 ? (
                // Opening it starts nothing: the page of the exam asks first.
                <Button asChild variant="quiet" className="self-center">
                  <Link to="/exams/$examId" params={{ examId: exams[0].id }}>
                    افتح الامتحان
                  </Link>
                </Button>
              ) : (
                <span className="text-meta text-ink-secondary">
                  لم يُجهَّز بعد
                </span>
              )}
            </li>
          ))}
        </ul>
      </section>
    </div>
  )
}

/** A count of what was recorded, and the way back to each. */
function Row({
  name,
  of,
  activities,
  open,
  number,
  note,
  about,
}: {
  name: string
  of: number
  activities: ActivityWork[]
  open: "open" | "video" | "mathlab"
  /** The number printed on a page. */
  number: (page: number) => string
  note?: (activity: ActivityWork) => string | undefined
  about?: string
}) {
  const { bookId } = Route.useParams()
  const head = (
    <>
      <span className="min-w-0 flex-1">{name}</span>
      <span data-count className="flex-none font-bold">
        {activities.length} من {of}
      </span>
    </>
  )
  const className =
    "flex min-h-11 items-center gap-3 rounded-task bg-brand-tint px-3.5 py-2 text-body"
  if (of === 0) return null
  if (activities.length === 0)
    return (
      <div data-work={name} className={className}>
        {head}
        <span className="size-6 flex-none" />
      </div>
    )
  return (
    <details data-work={name} className="group">
      <summary
        className={cn(
          className,
          "cursor-pointer list-none [&::-webkit-details-marker]:hidden",
        )}
      >
        {head}
        <span className="flex-none text-brand-link group-open:rotate-180">
          <Arrow d="M7 10l5 5 5-5" />
        </span>
      </summary>
      {about && (
        <p className="px-3.5 pt-2 text-meta text-ink-secondary">{about}</p>
      )}
      <ul className="px-3.5">
        {activities.map((activity) => (
          <li key={activity.activity_id}>
            <Link
              to="/book/$bookId/$page"
              params={{ bookId, page: String(activity.page) }}
              search={{ [open]: elementKey(activity.activity_id) }}
              className="flex min-h-11 items-center gap-3 border-b border-border py-1.5 text-body text-brand-link active:text-brand-pressed"
            >
              <span className="min-w-0 flex-1">
                <RichText
                  text={nameOf(activity)}
                  fallback={activity.kind === "example" ? "مثال" : "سؤال"}
                />
              </span>
              <span className="flex-none text-meta text-ink-secondary">
                {[note?.(activity), `صفحة ${number(activity.page)}`]
                  .filter(Boolean)
                  .join(" · ")}
              </span>
            </Link>
          </li>
        ))}
      </ul>
    </details>
  )
}

/** The same name as over its buttons on the page (`activitiesOf`). */
const nameOf = ({ kind, label, number }: ActivityWork) =>
  kind === "example"
    ? (label ?? "مثال")
    : [label, number && `السؤال\u00a0${number}`].filter(Boolean).join("، ") ||
      "سؤال"
