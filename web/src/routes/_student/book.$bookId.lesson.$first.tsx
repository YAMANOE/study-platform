import { useQuery, useSuspenseQuery } from "@tanstack/react-query"
import {
  createFileRoute,
  type ErrorComponentProps,
  Link,
  type LinkProps,
} from "@tanstack/react-router"
import { useEffect, useState } from "react"

import { AppSheet, Lead } from "@/components/app/frame"
import { Icon } from "@/components/app/icon"
import { useSmall } from "@/components/app/small"
import { BookError } from "@/components/book/book-error"
import { PageRegion } from "@/components/book/page-image"
import { DoorPicture } from "@/components/subjects/doors"
import { DRAWN, Drawn } from "@/components/subjects/drawn"
import { PageLink } from "@/components/subjects/picture"
import { Title } from "@/components/subjects/title"
import { type ActivityWork, ApiError, type LessonParts } from "@/lib/api"
import { lessonExamsQuery } from "@/lib/exam"
import {
  BOOK_KIND,
  booksQuery,
  elementKey,
  lessonsQuery,
  lessonTitle,
  nameOf,
  otherPartsQuery,
  pagesQuery,
  partTitle,
  printedNumber,
  spoken,
  subjectStyle,
} from "@/lib/library"
import { lessonWorkQuery, placesQuery } from "@/lib/practice"
import {
  counted,
  lessonPartsQuery,
  pageOf,
  QUESTIONS,
  UNFINISHED,
} from "@/lib/subjects"
import { usePageTitle } from "@/lib/use-page-title"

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
      // Only for the words over the lesson's name.
      queryClient.fetchQuery(placesQuery).catch(() => []),
    ])
    if (!lessons.some(({ first_page }) => String(first_page) === first))
      throw new ApiError(404, "lesson_not_found")
    await Promise.all([
      queryClient.fetchQuery(lessonWorkQuery(bookId, Number(first))),
      queryClient.ensureQueryData(lessonPartsQuery(bookId, Number(first))),
    ])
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
  component: LessonEnd,
})

function LessonEnd() {
  const { bookId, first } = Route.useParams()
  const small = useSmall()
  const { data: books } = useSuspenseQuery(booksQuery)
  const { data: lessons } = useSuspenseQuery(lessonsQuery(bookId))
  const { data: between } = useSuspenseQuery(otherPartsQuery(bookId))
  const { data: pages } = useSuspenseQuery(pagesQuery(bookId))
  const { data: parts } = useSuspenseQuery(
    lessonPartsQuery(bookId, Number(first)),
  )
  const { data: work } = useSuspenseQuery(
    lessonWorkQuery(bookId, Number(first)),
  )
  const { data: places = [] } = useQuery(placesQuery)
  const book = books.find(({ id }) => id === bookId)
  const lesson = lessons.find(({ first_page }) => String(first_page) === first)
  const title = lesson ? lessonTitle(lesson) : ""
  usePageTitle(`ختام الدرس، ${title}`)
  if (!book || !lesson) return null

  // How the student came, from the place kept in the book: at its last page,
  // inside it, or nowhere in it (D120).
  const place = places.find((one) => one.book_id === bookId)
  const inside =
    place && place.page >= lesson.first_page && place.page <= lesson.last_page
  const read = inside && place.page === lesson.last_page
  const questions = work.filter(({ kind }) => kind === "question")
  const rest = questions.filter(({ sheet_written }) => !sheet_written)
  const done = questions.length > 0 && rest.length === 0 && lesson.prepared

  // What comes after in the book itself: a lesson, or a page between two.
  const after = pages.find(({ page }) => page === lesson.last_page + 1)
  const next = lessons.find(({ first_page }) => first_page === after?.page)
  // A unit's last lesson is followed by its test, which has a name too.
  const part = between.find(({ first_page }) => first_page === after?.page)
  const ends = [parts.pages[0], parts.pages.at(-1)].map(
    (page) => page && printedNumber(page),
  )
  const test = parts.checks.length > 0
  const testFirst = !read && !done && !inside && test

  const onward = (main: boolean) =>
    after ? (
      <Link
        to="/book/$bookId/$page"
        params={{ bookId, page: String(after.page) }}
        className={
          main ? "app-key app-key-main app-key-long" : "app-key app-key-long"
        }
      >
        {next
          ? `الدرس التالي: ${lessonTitle(next)}`
          : part
            ? `التالي: ${partTitle(part)}`
            : "تابع في الكتاب"}
      </Link>
    ) : (
      <p>
        {lesson.last_page >= book.page_count
          ? "وصلت إلى آخر الكتاب."
          : "ما بعد هذا الدرس في الكتاب غير مجهّز بعد."}
      </p>
    )

  const left = (
    <div className="sj-left">
      {testFirst && (
        <div className="app-part">
          <h2 className="app-strong">درسته على الورق أو مع أستاذ؟</h2>
          <p className="app-soft mb-3">
            ادخل من أي مدخل. لا يلزمك تقليب الصفحات ولا أي اختبار.
          </p>
          <Outside />
          {onward(false)}
        </div>
      )}
      {!testFirst && rest.length > 0 && (
        <div className="app-part">
          <h2 data-left className="app-strong">
            {counted(rest.length, UNFINISHED)}
          </h2>
          <p className="app-soft mb-3">
            محاولاتك محفوظة. وما تركته لا يُحسب خطأً.
          </p>
          <Link
            to="/book/$bookId/$page"
            params={{ bookId, page: String(rest[0].page) }}
            search={{ open: elementKey(rest[0].activity_id) }}
            className="app-key"
          >
            كمّلها من صفحة{" "}
            {numberOf(parts, rest[0].page) ?? String(rest[0].page)}
          </Link>
        </div>
      )}
      {done && (
        <div className="app-part">
          <h2 className="sj-done app-strong">
            <Drawn d={DRAWN.tick} />
            كل تمارين الدرس مكتملة
          </h2>
          <p className="app-soft">محاولاتك محفوظة، وترجع لأي صفحة متى أردت.</p>
        </div>
      )}
    </div>
  )

  return (
    <>
      <Title
        back={
          inside ? (
            <Link
              to="/book/$bookId/$page"
              params={{ bookId, page: String(place.page) }}
              aria-label="ارجع إلى الكتاب"
              className="app-square"
            >
              <Icon name="back" size={24} />
            </Link>
          ) : (
            <Link
              to="/book/$bookId"
              params={{ bookId }}
              aria-label="ارجع إلى الفهرس"
              className="app-square"
            >
              <Icon name="back" size={24} />
            </Link>
          )
        }
      >
        ختام الدرس
      </Title>
      <AppSheet
        style={subjectStyle(book.title) as React.CSSProperties}
        className="sj-end-page"
      >
        <section aria-label="التالي" className="app-panel">
          <Lead
            state={
              done
                ? "أنهيت الدرس"
                : read
                  ? "وصلت آخر الدرس"
                  : inside
                    ? `توقفت في صفحة ${pageOf(place)}`
                    : "فتحته من الفهرس"
            }
            title={title}
            about={[
              book.title,
              lesson.unit_number && `الوحدة ${lesson.unit_number}`,
            ]
              .filter(Boolean)
              .join("، ")}
            colour={subjectStyle(book.title)["--subject-edge"]}
            more={`${BOOK_KIND[book.kind]}، ${
              ends[0] === ends[1]
                ? `صفحة ${ends[0]}`
                : `الصفحات ${ends[0]} إلى ${ends[1]}`
            }`}
          />
          {testFirst ? (
            <Link
              to="/book/$bookId/lesson/$first/test"
              params={{ bookId, first }}
              className="app-key app-key-main"
            >
              اختبر نفسك
            </Link>
          ) : (
            onward(true)
          )}
          {!small && left}
        </section>
        <div className="app-canvas">
          <div className="sj-end">
            <Doors parts={parts} bookId={bookId} first={first} />
            {small && left}
            <section aria-labelledby="lesson-pages" className="sj-pages-of">
              <h2 id="lesson-pages" className="app-strong">
                صفحات الدرس
              </h2>
              {!lesson.prepared && (
                <p className="app-t14 app-no">
                  الدرس ناقص. هنا الصفحات المجهّزة منه فقط.
                </p>
              )}
              <Pages parts={parts} bookId={bookId} rest={rest} />
            </section>
          </div>
        </div>
      </AppSheet>
    </>
  )
}

const numberOf = ({ pages }: LessonParts, sheet: number) => {
  const page = pages.find((one) => one.page === sheet)
  return page && printedNumber(page)
}

/** More than this many frames on a small page say nothing. */
const FRAMES = 3

/** The lesson's own pages, and on each what is left of it to solve. */
function Pages({
  parts,
  bookId,
  rest,
}: {
  parts: LessonParts
  bookId: string
  rest: ActivityWork[]
}) {
  return (
    <ol className="sj-pages">
      {parts.pages.map((page) => {
        const own = rest.filter((one) => one.page === page.page)
        const [only] = own
        const left =
          own.length === 1 && only.number
            ? spoken(nameOf("question", "", only.number)).replace(
                "الفرع",
                "السؤال",
              )
            : own.length > 0
              ? counted(own.length, QUESTIONS)
              : undefined
        return (
          <li key={page.page}>
            <PageLink
              bookId={bookId}
              page={page}
              marks={own.length <= FRAMES ? own.map(({ box }) => box) : []}
              open={own.length === 1 ? elementKey(only.activity_id) : undefined}
              label={[`صفحة ${printedNumber(page)}`, left && `بقي ${left}`]
                .filter(Boolean)
                .join("، ")}
            >
              {printedNumber(page)}
              {left && <b>{left}</b>}
            </PageLink>
          </li>
        )
      })}
    </ol>
  )
}

/** The five ways in of D124, always the five: one that is not ready says so. */
function Doors({
  parts,
  bookId,
  first,
}: {
  parts: LessonParts
  bookId: string
  first: string
}) {
  // Without them the entry says that nothing is prepared, and the page stands.
  const { data: exams = [] } = useQuery(lessonExamsQuery(bookId, Number(first)))
  const { laws, checks } = parts
  const params = { bookId, first }
  const box = checks[0]
  const boxPage = parts.pages.find(({ page }) => page === box?.page)
  const asked = checks.flatMap(({ questions }) => questions).length
  const [exam] = exams
  return (
    <ul className="sj-doors">
      <Door
        name="ملخّص الدرس"
        about={
          laws.length > 0
            ? "قوانينه وتعريفاته، ومكان كل واحد في كتابك."
            : "غير جاهز بعد."
        }
        picture={<DoorPicture name="summary" />}
        to={
          laws.length > 0
            ? { to: "/book/$bookId/lesson/$first/summary", params }
            : undefined
        }
      />
      <Door
        name="الخرائط الذهنية"
        about="غير جاهزة بعد."
        picture={<DoorPicture name="map" />}
      />
      <Door
        name="اختبر نفسك"
        about={
          box
            ? `${counted(asked, QUESTIONS)} من كتابك: «${box.label}».`
            : "لا توجد في هذا الدرس صناديق «أتحقَّق من فهمي»."
        }
        picture={
          box && boxPage ? (
            <PageRegion
              page={boxPage}
              box={cropOf(box.box)}
              src={`${boxPage.image_url}?width=${boxPage.image_widths?.[1] ?? boxPage.width}`}
              alt=""
              className="w-full"
            />
          ) : (
            <DoorPicture name="summary" />
          )
        }
        to={
          box ? { to: "/book/$bookId/lesson/$first/test", params } : undefined
        }
      />
      <Door
        name="امتحان الدرس"
        about={exam ? "أسئلة «ضع دائرة»، دون مساعدة." : "غير جاهز بعد."}
        picture={<DoorPicture name="exam" />}
        // Opening it starts nothing: the page of the exam asks first.
        to={
          exam
            ? { to: "/exams/$examId", params: { examId: exam.id } }
            : undefined
        }
      />
      <Door
        name="أسئلة السنوات"
        about="غير جاهزة بعد."
        picture={<DoorPicture name="years" />}
      />
    </ul>
  )
}

/** The right part of a box, where its name is printed, in the entry's shape. */
function cropOf([x0, y0, x1, y1]: LessonParts["checks"][number]["box"]) {
  const width = Math.min(x1 - x0, 0.42)
  const height = Math.min(y1 - y0 + 0.02, 0.17)
  return [x1 - width, y0 - 0.012, x1 + 0.01, y0 - 0.012 + height] as [
    number,
    number,
    number,
    number,
  ]
}

function Door({
  name,
  about,
  picture,
  to,
}: {
  name: string
  about: string
  picture: React.ReactNode
  to?: Pick<LinkProps, "to" | "params">
}) {
  const inside = (
    <>
      <span className="sj-door-picture">{picture}</span>
      <span className="sj-door-words">
        <b className="sj-t20">{name}</b>
        <span>{about}</span>
      </span>
      {to && <Icon name="next" />}
    </>
  )
  return (
    <li>
      {to ? (
        <Link {...(to as LinkProps)} className="sj-door">
          {inside}
        </Link>
      ) : (
        <div data-not-ready className="sj-door sj-door-waits">
          {inside}
        </div>
      )}
    </li>
  )
}

const TOLD_MS = 3200

/** Studying away from the platform has no record yet (D87, T03), so it says so. */
function Outside() {
  const [told, setTold] = useState(false)
  useEffect(() => {
    if (!told) return
    const timer = setTimeout(() => setTold(false), TOLD_MS)
    return () => clearTimeout(timer)
  }, [told])
  return (
    <>
      <button
        type="button"
        onClick={() => setTold(true)}
        className="app-act mb-3"
      >
        <Drawn d={DRAWN.plus} />
        درسته خارج المنصة
      </button>
      <p role="status" className="app-tell">
        {told && "تسجيل ما درسته خارج المنصة غير جاهز بعد."}
      </p>
    </>
  )
}
