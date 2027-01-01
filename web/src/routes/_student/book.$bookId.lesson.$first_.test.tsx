import {
  useQuery,
  useQueryClient,
  useSuspenseQuery,
} from "@tanstack/react-query"
import {
  createFileRoute,
  type ErrorComponentProps,
  Link,
  useRouter,
} from "@tanstack/react-router"
import { useEffect, useMemo, useRef, useState } from "react"

import { AppSheet } from "@/components/app/frame"
import { Icon } from "@/components/app/icon"
import { useSmall } from "@/components/app/small"
import { BookElsewhere, BookError } from "@/components/book/book-error"
import { FullScreen } from "@/components/book/full-screen"
import { Leaf } from "@/components/book/leaf"
import { HelpClosed } from "@/components/exam/help-closed"
import { SmallPage } from "@/components/subjects/picture"
import { Solo, Title } from "@/components/subjects/title"
import type { LessonParts } from "@/lib/api"
import { onlyBoxes } from "@/lib/box-layout"
import {
  activitiesOf,
  bookPageQuery,
  booksQuery,
  elementKey,
  lessonsQuery,
  lessonTitle,
  printedNumber,
  Reading,
} from "@/lib/library"
import { studyStop } from "@/lib/notices"
import { lockOf } from "@/lib/plan"
import { lessonWorkQuery } from "@/lib/practice"
import { meQuery } from "@/lib/student"
import {
  counted,
  lessonPartsQuery,
  PAGES,
  placeIn,
  QUESTIONS,
} from "@/lib/subjects"
import { usePageTitle } from "@/lib/use-page-title"
import { cn } from "@/lib/utils"

type Search = {
  /** The sheet that is shown. Left out: the first with a box. */
  page?: number
  /** As on the page of the book. */
  open?: string
  view?: "larger"
  video?: string
  mathlab?: string
}

/**
 * «اختبر نفسك»: the boxes the book itself prints for it, on their real pages
 * (D255), each question with two hints and its own blurred solution (D253). The
 * page is the book's `Leaf`, open at the questions of the box alone.
 */
export const Route = createFileRoute(
  "/_student/book/$bookId/lesson/$first_/test",
)({
  validateSearch: ({ page, open, view, video, mathlab }): Search => ({
    ...(Number.isInteger(page) && { page: page as number }),
    ...(typeof open === "string" && { open }),
    ...(view === "larger" && { view }),
    ...(typeof video === "string" && { video }),
    ...(typeof mathlab === "string" && { mathlab }),
  }),
  loaderDeps: ({ search: { page } }) => ({ page }),
  loader: async ({
    context: { queryClient },
    params: { bookId, first },
    deps: { page },
  }) => {
    const [parts] = await Promise.all([
      queryClient.ensureQueryData(lessonPartsQuery(bookId, Number(first))),
      queryClient.ensureQueryData(booksQuery),
      queryClient.ensureQueryData(lessonsQuery(bookId)),
      queryClient.ensureQueryData(lessonWorkQuery(bookId, Number(first))),
    ])
    const shown = shownOf(parts, page)
    if (shown) await queryClient.ensureQueryData(bookPageQuery(bookId, shown))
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
  component: TestYourself,
})

/** The sheets that have a box, in order. */
const sheetsOf = ({ checks }: LessonParts) => [
  ...new Set(checks.map(({ page }) => page)),
]
const shownOf = (parts: LessonParts, page?: number) => {
  const sheets = sheetsOf(parts)
  return page && sheets.includes(page) ? page : sheets[0]
}

function TestYourself() {
  const { bookId, first } = Route.useParams()
  const { page } = Route.useSearch()
  const { data: books } = useSuspenseQuery(booksQuery)
  const { data: lessons } = useSuspenseQuery(lessonsQuery(bookId))
  const { data: parts } = useSuspenseQuery(
    lessonPartsQuery(bookId, Number(first)),
  )
  const book = books.find(({ id }) => id === bookId)
  const lesson = lessons.find(({ first_page }) => String(first_page) === first)
  usePageTitle(`اختبر نفسك، ${lesson ? lessonTitle(lesson) : ""}`)
  if (!book || !lesson) return null
  const shown = shownOf(parts, page)
  const back = (
    <Link
      to="/book/$bookId/lesson/$first"
      params={{ bookId, first }}
      aria-label="ارجع إلى ختام الدرس"
      className="app-square"
    >
      <Icon name="back" size={24} />
    </Link>
  )
  if (!shown)
    return (
      <Solo assistant={false} top={<Title back={back}>{NAME}</Title>}>
        <div className="app-sheet sj-card">
          <p>لا توجد في هذا الدرس صناديق «أتحقَّق من فهمي».</p>
        </div>
      </Solo>
    )
  return (
    <Boxes
      parts={parts}
      sheet={shown}
      back={back}
      lesson={
        <>
          <b>{lessonTitle(lesson)}</b> · {placeIn(book.title, lesson)}
        </>
      }
    />
  )
}

const NAME = "اختبر نفسك"
const pageOfId = (id: string) => Number(id.split("/")[1].slice(1))

function Boxes({
  parts,
  sheet,
  back,
  lesson,
}: {
  parts: LessonParts
  sheet: number
  back: React.ReactNode
  /** Its name and where it stands in the book. */
  lesson: React.ReactNode
}) {
  const { bookId, first } = Route.useParams()
  const search = Route.useSearch()
  const { open, video, mathlab } = search
  const navigate = Route.useNavigate()
  const router = useRouter()
  const queryClient = useQueryClient()
  const small = useSmall()
  const stop = studyStop.use()
  const { data: me } = useQuery(meQuery)
  const { data: work } = useSuspenseQuery(
    lessonWorkQuery(bookId, Number(first)),
  )
  const {
    data: page,
    error,
    refetch,
  } = useSuspenseQuery(bookPageQuery(bookId, sheet))

  const { checks, pages } = parts
  const sheets = sheetsOf(parts)
  const all = checks.flatMap(({ questions }) => questions)
  const here = useMemo(
    () => checks.filter((one) => one.page === sheet),
    [checks, sheet],
  )
  const reading = useMemo(
    () => new Reading(onlyBoxes(page, here)),
    [page, here],
  )
  const tried = useMemo(
    () =>
      new Set(
        work
          .filter(({ sheet_written }) => sheet_written)
          .map(({ activity_id }) => activity_id),
      ),
    [work],
  )
  const solved = page.elements.some(
    ({ id, solution }) => solution && all.includes(id),
  )
  const attempts = all.filter((id) => tried.has(id)).length
  const next = all.find((id) => !tried.has(id))
  const printed = (one: number) => {
    const found = pages.find((each) => each.page === one)
    return found ? printedNumber(found) : String(one)
  }
  const idOf = (key: string) =>
    all.find((id) => pageOfId(id) === sheet && elementKey(id) === key)
  const opened = open ? open.split(",").flatMap((key) => idOf(key) ?? []) : []
  const larger = search.view === "larger" || (small && opened.length > 0)

  // Bumped by the blue key: the question it names is brought into sight again.
  const [turn, setTurn] = useState(0)
  const strip = useRef<HTMLOListElement>(null)

  const show = (change: Search, replace: boolean) =>
    navigate({
      search: (before) => {
        const after = { ...before, ...change }
        for (const key of Object.keys(after) as (keyof Search)[])
          if (!after[key]) delete after[key]
        return after
      },
      replace,
      resetScroll: false,
    })
  const turnTo = (to: number) =>
    show({ page: to, open: undefined, view: undefined }, true)

  // The full screen is a step forward, so that the phone's back button closes it.
  const entered = useRef(false)
  const enter = (id: string, what: "video" | "mathlab") => {
    entered.current = true
    show({ page: sheet, [what]: elementKey(id) }, false)
  }
  // MathLab and the explanation take each other's place: one step back closes both.
  const [goOn, setGoOn] = useState(false)
  const toVideo = () => {
    setGoOn(true)
    show({ video: mathlab, mathlab: undefined }, true)
  }
  const leave = () => {
    if (entered.current) router.history.back()
    else show({ video: undefined, mathlab: undefined }, true)
  }
  const grown = useRef(false)
  const setLarger = (value: boolean) => {
    if (value) show({ page: sheet, view: "larger" }, false)
    else if (grown.current) router.history.back()
    else show({ view: undefined, open: undefined }, true)
    grown.current = value
  }

  const active = video ?? mathlab
  const activity = active
    ? activitiesOf(reading).find(({ id }) => id === idOf(active))
    : undefined
  // Closed: what was written counts now, and its button takes the focus back.
  const last = useRef<string>(undefined)
  useEffect(() => {
    if (activity) {
      last.current = `[data-pair="${activity.id}"] [data-open=${video ? "video" : "sheet"}]`
      return
    }
    if (!last.current) return
    entered.current = false
    // Closed by the back button too: opened again, it waits to be asked.
    setGoOn(false)
    queryClient.invalidateQueries(lessonWorkQuery(bookId, Number(first)))
    document
      .querySelector<HTMLElement>(last.current)
      ?.focus({ preventScroll: true })
    last.current = undefined
  })

  const locked = lockOf(error)
  if (locked || (stop && !activity))
    return (
      <Solo assistant={false} top={<Title back={back}>{NAME}</Title>}>
        <div className="app-sheet sj-card">
          {locked ? (
            <BookError error={error} />
          ) : (
            stop && <BookElsewhere stop={stop} />
          )}
        </div>
      </Solo>
    )

  const at = sheets.indexOf(sheet)
  const step = (by: number) => {
    turnTo(sheets[at + by])
    strip.current?.scrollIntoView({ block: "start", behavior: "instant" })
  }

  return (
    <>
      {activity && (
        <FullScreen
          key={`${video ? "video" : "sheet"} ${activity.id}`}
          view={video ? "video" : "sheet"}
          id={activity.id}
          name={activity.name}
          short={activity.short}
          reading={reading}
          waiting={false}
          watermark={me?.watermark_code}
          goOn={goOn}
          assistant={false}
          onVideo={toVideo}
          onClose={leave}
        />
      )}
      <Solo
        assistant={false}
        top={
          <Title
            back={back}
            facts={[
              lesson,
              <>
                «{checks[0].label}» في كتابك ·{" "}
                {attempts === 0
                  ? `${counted(all.length, QUESTIONS)} في ${counted(sheets.length, PAGES)}`
                  : attempts === all.length
                    ? "جرّبت الأسئلة كلها"
                    : `جرّبت ${attempts} من ${all.length}`}
              </>,
            ]}
            tool={
              next ? (
                <button
                  type="button"
                  onClick={async () => {
                    await show(
                      {
                        page: pageOfId(next),
                        open: elementKey(next),
                        view: small ? "larger" : undefined,
                      },
                      true,
                    )
                    setTurn((count) => count + 1)
                    requestAnimationFrame(() => bringUp(next))
                  }}
                  className="app-key app-key-main"
                >
                  {attempts ? "كمّل" : "ابدأ"} من صفحة {printed(pageOfId(next))}
                </button>
              ) : (
                <Link
                  to="/book/$bookId/lesson/$first"
                  params={{ bookId, first }}
                  className="app-key app-key-main"
                >
                  ارجع إلى ختام الدرس
                </Link>
              )
            }
          >
            {NAME}
          </Title>
        }
      >
        <p className="sj-slim">
          {small
            ? "اضغط السؤال على الصفحة لتكبّره. "
            : solved && "اضغط السؤال على الصفحة. "}
          {solved
            ? "لكل سؤال تلميحان، وحله تحته متى أردت."
            : "حلول أسئلة هذه الصفحة غير جاهزة بعد."}
        </p>
        <section
          aria-label="أسئلة الصفحة"
          className={cn("sj-ground sj-test", small && "bk-small")}
        >
          <ol ref={strip} aria-label="صفحات الأسئلة" className="sj-turns">
            {sheets.map((one) => {
              const picture = pages.find((each) => each.page === one)
              return (
                <li key={one}>
                  <button
                    type="button"
                    aria-pressed={one === sheet}
                    aria-label={`صفحة ${printed(one)}`}
                    onClick={() => turnTo(one)}
                    className={small ? "app-choice w-full" : "sj-page"}
                  >
                    {!small && picture && (
                      <SmallPage
                        page={picture}
                        marks={checks
                          .filter((check) => check.page === one)
                          .map(({ box }) => box)}
                      />
                    )}
                    {printed(one)}
                  </button>
                </li>
              )
            })}
          </ol>
          {page.help_closed && (
            <div className="pb-3">
              <HelpClosed exam={page.help_closed} />
            </div>
          )}
          {small &&
            (larger ? (
              <button
                type="button"
                onClick={() => setLarger(false)}
                className="app-act sj-whole-page"
              >
                <Icon name="leaf" />
                الصفحة كاملة
              </button>
            ) : (
              <p className="bk-legend">
                <span>
                  <Icon name="play" />
                  فيديو الشرح
                </span>
                <span>
                  <Icon name="pen" />
                  <bdi>MathLab</bdi>
                </span>
              </p>
            ))}
          <Leaf
            key={`${sheet}/${turn}`}
            reading={reading}
            alt={`صفحة ${printed(sheet)} من الكتاب`}
            small={small}
            larger={larger}
            watermark={me?.watermark_code}
            open={opened}
            tried={tried}
            onOpen={(ids) =>
              show(
                {
                  page: sheet,
                  open: ids.map(elementKey).join(",") || undefined,
                  view: small ? "larger" : undefined,
                },
                true,
              )
            }
            onLarger={setLarger}
            onVideo={(id) => enter(id, "video")}
            onSheet={(id) => enter(id, "mathlab")}
            onImageFailed={refetch}
          />
          {sheets.length > 1 && (
            <nav aria-label="بين صفحات الأسئلة" className="sj-steps">
              {at > 0 && (
                <button
                  type="button"
                  onClick={() => step(-1)}
                  className="app-key"
                >
                  الصفحة السابقة
                </button>
              )}
              {at < sheets.length - 1 && (
                <button
                  type="button"
                  onClick={() => step(1)}
                  className="app-key sj-step-next"
                >
                  الصفحة التالية
                </button>
              )}
            </nav>
          )}
        </section>
      </Solo>
    </>
  )
}

/** A question without a solution yet opens nothing, and is brought up all the same. */
function bringUp(id: string) {
  const own = (name: string) =>
    document.querySelector<HTMLElement>(`[data-${name}="${CSS.escape(id)}"]`)
  if (own("spot")) return
  const key = own("pair")?.querySelector("button")
  key?.scrollIntoView({ block: "center", behavior: "instant" })
  key?.focus({ preventScroll: true })
}
