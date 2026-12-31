import { useQuery, useSuspenseQuery } from "@tanstack/react-query"
import {
  createFileRoute,
  type ErrorComponentProps,
  Link,
  useRouter,
} from "@tanstack/react-router"
import { useEffect, useLayoutEffect, useMemo, useRef, useState } from "react"

import { AppSheet, Lead, TitleRow } from "@/components/app/frame"
import { Icon } from "@/components/app/icon"
import { useSmall } from "@/components/app/small"
import { BookElsewhere, BookError } from "@/components/book/book-error"
import { FullScreen } from "@/components/book/full-screen"
import { Leaf } from "@/components/book/leaf"
import { PageStrip } from "@/components/book/page-strip"
import { TooFast } from "@/components/book/too-fast"
import { HelpClosed } from "@/components/exam/help-closed"
import { ApiError, type BookPage } from "@/lib/api"
import {
  activitiesOf,
  BOOK_KIND,
  bookPageQuery,
  booksQuery,
  elementKey,
  lessonAt,
  lessonsQuery,
  otherPartsQuery,
  pagesQuery,
  partTitle,
  Reading,
  spoken,
  subjectStyle,
} from "@/lib/library"
import { studyStop } from "@/lib/notices"
import { flatRows } from "@/lib/page-layout"
import { lockOf } from "@/lib/plan"
import { flushPlaces, placesQuery, savePlace } from "@/lib/practice"
import { meQuery } from "@/lib/student"
import { usePageTitle } from "@/lib/use-page-title"
import { cn } from "@/lib/utils"

const LESSON_END = "ختام الدرس"

/** Each is an element's key on the open page. */
type Search = {
  /** What is open in its place: a question, its branches, a part of a figure. */
  open?: string
  /** On a phone, the page a piece at a time and larger. */
  view?: "larger"
  /** The activity whose explanation, or whose MathLab, fills the screen. */
  video?: string
  mathlab?: string
}

export const Route = createFileRoute("/_student/book/$bookId/$page")({
  validateSearch: ({ open, view, video, mathlab }): Search => ({
    ...(typeof open === "string" && { open }),
    ...(view === "larger" && { view }),
    ...(typeof video === "string" && { video }),
    ...(typeof mathlab === "string" && { mathlab }),
  }),
  loader: async ({ context: { queryClient }, params }) => {
    if (!/^[1-9]\d{0,3}$/.test(params.page))
      throw new ApiError(404, "page_not_prepared")
    await Promise.all([
      queryClient.ensureQueryData(
        bookPageQuery(params.bookId, Number(params.page)),
      ),
      queryClient.ensureQueryData(booksQuery),
      queryClient.ensureQueryData(lessonsQuery(params.bookId)),
      queryClient.ensureQueryData(pagesQuery(params.bookId)),
      // Where the student stopped is only a mark on the page.
      queryClient.ensureQueryData(placesQuery).catch(() => []),
    ])
  },
  pendingComponent: PageOnItsWay,
  errorComponent: ({ error }: ErrorComponentProps) => (
    <AppSheet className="app-sheet-plain">
      <BookError error={error} />
    </AppSheet>
  ),
  component: BookRoute,
})

function PageOnItsWay() {
  const { bookId, page } = Route.useParams()
  const { failureReason } = useQuery({
    ...bookPageQuery(bookId, Number(page)),
    enabled: false,
  })
  return (
    <AppSheet className="app-sheet-plain">
      <p role="status">جارٍ التحميل…</p>
      {failureReason instanceof ApiError && failureReason.status === 429 && (
        <TooFast />
      )}
    </AppSheet>
  )
}

function BookRoute() {
  const { bookId, page: pageParam } = Route.useParams()
  const search = Route.useSearch()
  const { open, video, mathlab } = search
  const router = useRouter()
  const navigate = Route.useNavigate()
  const {
    data: page,
    error,
    refetch,
  } = useSuspenseQuery(bookPageQuery(bookId, Number(pageParam)))
  const { data: books } = useSuspenseQuery(booksQuery)
  const { data: lessons } = useSuspenseQuery(lessonsQuery(bookId))
  const { data: parts } = useSuspenseQuery(otherPartsQuery(bookId))
  const { data: prepared } = useSuspenseQuery(pagesQuery(bookId))
  const { data: places = [] } = useQuery(placesQuery)
  const { data: me } = useQuery(meQuery)
  const stop = studyStop.use()
  const small = useSmall()
  // The pages beside this one: an example can start on one and end on another.
  const previous = useQuery({
    ...bookPageQuery(bookId, page.previous_page ?? 0),
    enabled: page.previous_page !== null,
  })
  const next = useQuery({
    ...bookPageQuery(bookId, page.next_page ?? 0),
    enabled: page.next_page !== null,
  })
  const reading = useMemo(
    () => new Reading(page, previous.data, next.data),
    [page, previous.data, next.data],
  )
  const activities = useMemo(() => activitiesOf(reading), [reading])

  const book = books.find(({ id }) => id === bookId)
  const kind = book ? BOOK_KIND[book.kind] : ""
  const number = page.printed_page_number ?? String(page.page)
  // Between the lessons a page still has a name: a unit's test, an appendix.
  const part = lessonAt(parts, page.page)
  const title =
    page.lesson?.lesson_name ||
    (part && partTitle(part)) ||
    book?.title ||
    "الكتاب"
  usePageTitle(`${title}، صفحة ${number}`)

  // A new page starts from its top, and comes in from the side it is on.
  const turned = useRef({ bookId, page: page.page })
  const canvas = useRef<HTMLElement>(null)
  const [here, setHere] = useState<string>()
  // biome-ignore lint/correctness/useExhaustiveDependencies: runs when the page changes.
  useLayoutEffect(() => {
    const { current: before } = turned
    if (before.bookId === bookId && before.page === page.page) return
    turned.current = { bookId, page: page.page }
    setHere(undefined)
    if (!open) window.scrollTo(0, 0)
    const leaf = canvas.current?.querySelector<HTMLElement>("[data-leaf]")
    leaf?.style.setProperty(
      "--from",
      page.page > before.page ? "-16px" : "16px",
    )
    leaf?.classList.add("bk-turned")
  }, [bookId, page.page])

  const idOf = (key: string) =>
    `${page.elements[0]?.id.replace(/[^/]+$/, "") ?? ""}${key}`
  const opened = open ? open.split(",").map(idOf) : []
  const units = useMemo(
    () => flatRows(page.layout?.rows ?? []).flatMap((row) => row.units),
    [page],
  )
  /** An example by its whole stands for the first of its parts on the page. */
  const unitOf = (id: string) =>
    units.includes(id) ? id : units.find((one) => one.startsWith(`${id}.`))

  // Where the student stopped last time, as it was when the book was opened.
  const [saved] = useState(() => places.find((one) => one.book_id === bookId))
  const stay =
    saved?.page === page.page && saved.activity_id
      ? unitOf(saved.activity_id)
      : undefined

  // D54, D121: where the book opens next time, with what is open on the page.
  const active = video ?? mathlab
  const last = active ? idOf(active) : (opened[0] ?? here ?? stay)
  const at = last && activities.find(({ id }) => id === last)
  const placeId = at ? at.id : null
  useEffect(() => {
    savePlace({
      book_id: bookId,
      page: page.page,
      activity_id: placeId,
      view: !placeId
        ? null
        : video
          ? "explanation"
          : mathlab
            ? "sheet"
            : "question",
    })
  }, [bookId, page.page, placeId, video, mathlab])
  useEffect(() => flushPlaces, [])
  useEffect(() => {
    if (placeId && placeId !== stay) setHere(placeId)
  }, [placeId, stay])

  const show = (change: Partial<Search>, replace: boolean) =>
    navigate({
      search: (before) => {
        const after = { ...before, ...change }
        for (const name of Object.keys(after) as (keyof Search)[])
          if (!after[name]) delete after[name]
        return after
      },
      replace,
      resetScroll: false,
    })

  // The full screen and the larger page are steps forward, so that the phone's
  // back button closes them.
  const entered = useRef(false)
  const enter = (id: string, what: "video" | "mathlab") => {
    entered.current = true
    show({ [what]: elementKey(id) }, false)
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
  const activity = active
    ? activities.find(({ id }) => id === idOf(active))
    : undefined
  // The buttons that opened it take the focus back.
  const lastActive = useRef<string>(undefined)
  useEffect(() => {
    if (active) {
      const unit = unitOf(idOf(active)) ?? idOf(active)
      lastActive.current = `[data-pair="${unit}"] [data-open=${video ? "video" : "sheet"}]`
      return
    }
    if (!lastActive.current) return
    entered.current = false
    // Closed by the back button too: opened again, it waits to be asked.
    setGoOn(false)
    document
      .querySelector<HTMLElement>(lastActive.current)
      ?.focus({ preventScroll: true })
    lastActive.current = undefined
  })

  // An address that opens something on a phone opens it where it can be read.
  const larger = search.view === "larger" || (small && opened.length > 0)
  const grown = useRef(false)
  const setLarger = (value: boolean) => {
    if (value) show({ view: "larger" }, false)
    else if (grown.current) router.history.back()
    else show({ view: undefined, open: undefined }, true)
    grown.current = value
  }

  // Read a moment ago and locked since: a plan ended, or consent was withdrawn.
  if (lockOf(error))
    return (
      <AppSheet className="app-sheet-plain">
        <BookError error={error} />
      </AppSheet>
    )
  // Study moved to another device. What is written on an open sheet stays on
  // the screen until the student closes it.
  if (stop && !activity)
    return (
      <AppSheet className="app-sheet-plain">
        <BookElsewhere stop={stop} />
      </AppSheet>
    )

  const lesson = lessonAt(lessons, page.page)
  const run = lesson ?? part ?? { first_page: page.page, last_page: page.page }
  const nth = page.page - run.first_page + 1
  const of = run.last_page - run.first_page + 1
  const inside = lesson ? "في الدرس" : "في هذا الجزء"
  const turns = <Turns page={page} endOf={lesson} pages={book?.page_count} />
  const more = (
    <>
      <PageStrip
        page={page}
        name={lesson ? "صفحات الدرس" : "صفحات هذا الجزء"}
        first={run.first_page}
        last={run.last_page}
        prepared={prepared}
      />
      <div>
        <Link to="/book/$bookId" params={{ bookId }} className="app-act">
          <Icon name="subjects" />
          فهرس {kind}
        </Link>
        {lesson && lesson.last_page !== page.page && (
          <Link
            to="/book/$bookId/lesson/$first"
            params={{ bookId, first: String(lesson.first_page) }}
            className="app-act"
          >
            <Icon name="flag" />
            {LESSON_END}
          </Link>
        )}
      </div>
      {page.review_status === "unreviewed" && (
        <p role="note" className="app-t14 app-soft">
          لم يراجع معلّم هذا المحتوى بعد.
        </p>
      )}
    </>
  )
  const shown = at ?? undefined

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
          waiting={previous.isLoading || next.isLoading}
          watermark={me?.watermark_code}
          goOn={goOn}
          onVideo={toVideo}
          onClose={leave}
        />
      )}
      <TitleRow
        back={
          <Link
            to="/book/$bookId"
            params={{ bookId }}
            aria-label={`ارجع إلى فهرس ${kind}`}
            className="app-square"
          >
            <Icon name="back" size={24} />
          </Link>
        }
      >
        {title}
      </TitleRow>
      <AppSheet className={cn(small && "bk-small")}>
        <section aria-label="التالي" className="app-panel">
          {small ? (
            <>
              <div className="bk-bar">
                <p>
                  <b className="app-strong">صفحة {number}</b>
                  <span className="app-t14 app-soft">
                    {nth} من {of} {inside}
                  </span>
                </p>
                {/* biome-ignore lint/a11y/useSemanticElements: two keys, not a form. */}
                <div
                  role="group"
                  aria-label="حجم الصفحة"
                  className="flex gap-1"
                >
                  <button
                    type="button"
                    aria-pressed={!larger}
                    onClick={() => larger && setLarger(false)}
                    className="app-choice"
                  >
                    كاملة
                  </button>
                  <button
                    type="button"
                    aria-pressed={larger}
                    onClick={() => !larger && setLarger(true)}
                    className="app-choice"
                  >
                    مكبّرة
                  </button>
                </div>
              </div>
              {!larger && units.length > 0 && (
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
              )}
            </>
          ) : (
            <div className="app-stick">
              <Lead
                state={
                  shown
                    ? `مكانك محفوظ عند ${spoken(shown.short)}`
                    : "مكانك محفوظ هنا"
                }
                title={`صفحة ${number}`}
                about={[book?.title, kind].filter(Boolean).join("، ")}
                colour={subjectStyle(book?.title ?? "")["--subject-edge"]}
                more={`الصفحة ${nth} من ${of} ${inside}`}
              />
              {turns}
              <div className="app-part mt-4 pt-4">{more}</div>
            </div>
          )}
        </section>
        <section ref={canvas} aria-label="صفحة الكتاب" className="app-canvas">
          {page.help_closed && (
            <div className="pb-3 max-lg:px-4">
              <HelpClosed exam={page.help_closed} />
            </div>
          )}
          <Leaf
            key={`${bookId}/${page.page}`}
            reading={reading}
            alt={`صفحة ${number}${kind && ` من ${kind}`}`}
            small={small}
            larger={larger}
            watermark={me?.watermark_code}
            open={opened}
            stay={here ? undefined : stay}
            onOpen={(ids) =>
              show(
                {
                  open: ids.map(elementKey).join(",") || undefined,
                  // Closing the last question leaves the page as it is seen.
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
        </section>
        {small && (
          <div className="grid gap-4 pt-4">
            {turns}
            {more}
          </div>
        )}
      </AppSheet>
    </>
  )
}

/** The next page is the one blue key. After a lesson's last comes its end (D120). */
function Turns({
  page,
  endOf,
  pages = 0,
}: {
  page: BookPage
  endOf?: { first_page: number; last_page: number }
  /** Of the whole book. */
  pages?: number
}) {
  const { book_id: bookId, previous_page, next_page } = page
  const main = "app-key app-key-main"
  return (
    <nav aria-label="صفحات الكتاب" className="app-keys">
      {endOf?.last_page === page.page ? (
        <Link
          to="/book/$bookId/lesson/$first"
          params={{ bookId, first: String(endOf.first_page) }}
          className={main}
        >
          {LESSON_END}
        </Link>
      ) : next_page !== null ? (
        <Link
          to="/book/$bookId/$page"
          params={{ bookId, page: String(next_page) }}
          className={main}
        >
          الصفحة التالية
        </Link>
      ) : (
        // The book goes on, and what comes there is not prepared: said, not hidden.
        page.page < pages && <p>الصفحة التالية غير مجهّزة بعد.</p>
      )}
      {previous_page !== null ? (
        <Link
          to="/book/$bookId/$page"
          params={{ bookId, page: String(previous_page) }}
          className="app-key"
        >
          الصفحة السابقة
        </Link>
      ) : (
        page.page > 1 && <p>الصفحة السابقة غير مجهّزة بعد.</p>
      )}
    </nav>
  )
}
