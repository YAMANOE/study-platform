import { useSuspenseQuery } from "@tanstack/react-query"
import {
  createFileRoute,
  type ErrorComponentProps,
  Link,
} from "@tanstack/react-router"

import { AppSheet, Lead } from "@/components/app/frame"
import { Icon } from "@/components/app/icon"
import { useSmall } from "@/components/app/small"
import { BookError } from "@/components/book/book-error"
import { PageRegion } from "@/components/book/page-image"
import { RichText } from "@/components/rich-text"
import { PageLink } from "@/components/subjects/picture"
import { Title } from "@/components/subjects/title"
import type { Box, LessonParts } from "@/lib/api"
import {
  BOOK_KIND,
  booksQuery,
  elementKey,
  lessonsQuery,
  lessonTitle,
  printedNumber,
  spoken,
  subjectStyle,
} from "@/lib/library"
import { lessonPartsQuery } from "@/lib/subjects"
import { usePageTitle } from "@/lib/use-page-title"

type View = "summary" | "map"

/**
 * «ملخّص الدرس» and «الخريطة الذهنية» (D127). The words of a summary and the ties of
 * a map are not made yet. What is here is the book's own: each rule the lesson
 * prints, cut from its real page (D255), beside the page it stands on.
 */
export const Route = createFileRoute(
  "/_student/book/$bookId/lesson/$first_/summary",
)({
  validateSearch: ({ view }): { view?: "map" } =>
    view === "map" ? { view } : {},
  loader: async ({ context: { queryClient }, params: { bookId, first } }) => {
    await Promise.all([
      queryClient.ensureQueryData(booksQuery),
      queryClient.ensureQueryData(lessonsQuery(bookId)),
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
  component: Summary,
})

const NAMES: Record<View, string> = {
  summary: "ملخّص الدرس",
  map: "الخريطة الذهنية",
}

function Summary() {
  const { bookId, first } = Route.useParams()
  const { view = "summary" } = Route.useSearch()
  const small = useSmall()
  const { data: books } = useSuspenseQuery(booksQuery)
  const { data: lessons } = useSuspenseQuery(lessonsQuery(bookId))
  const { data: parts } = useSuspenseQuery(
    lessonPartsQuery(bookId, Number(first)),
  )
  const book = books.find(({ id }) => id === bookId)
  const lesson = lessons.find(({ first_page }) => String(first_page) === first)
  usePageTitle(`${NAMES[view]}، ${lesson ? lessonTitle(lesson) : ""}`)
  if (!book || !lesson) return null
  const ends = [parts.pages[0], parts.pages.at(-1)].map(
    (page) => page && printedNumber(page),
  )

  const views = (
    <nav aria-label="العرض" className="sj-switch">
      {(["summary", "map"] as const).map((one) => (
        <Link
          key={one}
          to="/book/$bookId/lesson/$first/summary"
          params={{ bookId, first }}
          search={one === "map" ? { view: "map" } : {}}
          replace
          activeOptions={{ exact: true, includeSearch: true }}
          aria-current={view === one ? "page" : undefined}
        >
          {one === "map" ? "الخريطة" : "الملخّص"}
        </Link>
      ))}
    </nav>
  )

  return (
    <>
      <Title
        back={
          <Link
            to="/book/$bookId/lesson/$first"
            params={{ bookId, first }}
            aria-label="ارجع إلى ختام الدرس"
            className="app-square"
          >
            <Icon name="back" size={24} />
          </Link>
        }
        tool={!small && views}
      >
        {NAMES[view]}
      </Title>
      <AppSheet
        style={subjectStyle(book.title) as React.CSSProperties}
        className="sj-summary"
      >
        <section aria-label="التالي" className="app-panel">
          <Lead
            state={[
              lesson.unit_number && `الوحدة ${lesson.unit_number}`,
              lesson.lesson_number && `الدرس ${lesson.lesson_number}`,
            ]
              .filter(Boolean)
              .join("، ")}
            title={lessonTitle(lesson)}
            about={`${book.title}، ${BOOK_KIND[book.kind]}`}
            colour={subjectStyle(book.title)["--subject-edge"]}
            more={
              ends[0] === ends[1]
                ? `صفحة ${ends[0]}`
                : `الصفحات ${ends[0]} إلى ${ends[1]}`
            }
          />
          <button
            type="button"
            aria-disabled="true"
            aria-describedby="review-waits"
            className="app-key app-key-main sj-key-waits"
          >
            راجع معي
          </button>
          <p id="review-waits" className="app-t14 app-soft mt-2">
            المراجعة مع مساعدك غير جاهزة بعد.
          </p>
        </section>
        <section aria-label={NAMES[view]} className="app-canvas">
          {small && views}
          {view === "map" ? (
            <Waits
              title="الخريطة الذهنية لهذا الدرس غير جاهزة بعد"
              text="ستربط أفكار الدرس ببعضها، وكل فكرة بمكانها في كتابك."
            />
          ) : parts.laws.length === 0 ? (
            <Waits
              title="ملخّص هذا الدرس غير جاهز بعد"
              text="ارجع إلى صفحات الدرس في كتابك."
            />
          ) : (
            <>
              <p className="sj-says app-soft">
                هذه قوانين الدرس وتعريفاته كما طُبعت في كتابك. شرحها المختصر غير
                جاهز بعد.
              </p>
              <ul>
                {parts.laws.map((law) => (
                  <Law key={law.id} law={law} parts={parts} bookId={bookId} />
                ))}
              </ul>
            </>
          )}
        </section>
      </AppSheet>
    </>
  )
}

function Waits({ title, text }: { title: string; text: string }) {
  return (
    <div data-not-ready className="sj-waiting">
      <h2 className="sj-t20">{title}</h2>
      <p className="app-soft">{text}</p>
    </div>
  )
}

/** The heading of the box is printed a little over it. */
const around = ([x0, y0, x1, y1]: Box): Box => [
  Math.max(x0 - 0.004, 0),
  Math.max(y0 - 0.008, 0),
  Math.min(x1 + 0.004, 1),
  Math.min(y1 + 0.008, 1),
]

/** A rule in the book's own print, cut out of its page and never typed again. */
function Law({
  law,
  parts,
  bookId,
}: {
  law: LessonParts["laws"][number]
  parts: LessonParts
  bookId: string
}) {
  const page = parts.pages.find((one) => one.page === law.page)
  if (!page) return null
  const number = printedNumber(page)
  const name = law.name ?? law.label
  const { example } = law
  const other = parts.pages.find((one) => one.page === example?.page)
  const box = around(law.box)
  return (
    <li data-law={elementKey(law.id)} className="sj-law">
      <h2 className="sj-t20">
        <RichText text={name} fallback={spoken(name)} />
      </h2>
      <PageLink
        bookId={bookId}
        page={page}
        marks={[law.box]}
        label={`${spoken(name)} في الكتاب، صفحة ${number}`}
      >
        <b>صفحة {number}</b>
      </PageLink>
      <div className="sj-own">
        <div style={{ maxWidth: Math.min((box[2] - box[0]) * 1000, 640) }}>
          <PageRegion
            page={page}
            box={box}
            src={`${page.image_url}?width=${page.image_widths?.at(-1) ?? page.width}`}
            alt={`${spoken(name)}، كما طُبعت في صفحة ${number}`}
            className="sj-cut"
          />
        </div>
        {example && other && (
          <Link
            to="/book/$bookId/$page"
            params={{ bookId, page: String(example.page) }}
            search={{ open: elementKey(example.activity_id) }}
            className="sj-link"
          >
            {example.label}، صفحة {printedNumber(other)}
          </Link>
        )}
      </div>
    </li>
  )
}
