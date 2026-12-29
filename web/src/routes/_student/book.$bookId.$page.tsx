import { useQuery, useSuspenseQuery } from "@tanstack/react-query"
import { createFileRoute, Link, useRouter } from "@tanstack/react-router"
import { useEffect, useLayoutEffect, useMemo, useRef, useState } from "react"

import { Arrow } from "@/components/book/arrow"
import { BookElsewhere, BookError } from "@/components/book/book-error"
import { InteractivePage } from "@/components/book/book-page"
import { FullScreen } from "@/components/book/full-screen"
import { TooFast } from "@/components/book/too-fast"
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
  partTitle,
  Reading,
  subjectColours,
} from "@/lib/library"
import { studyStop } from "@/lib/notices"
import { lockOf } from "@/lib/plan"
import { flushPlaces, savePlace } from "@/lib/practice"
import { meQuery } from "@/lib/student"
import { usePageTitle } from "@/lib/use-page-title"
import { cn } from "@/lib/utils"

const ZOOMS = [1, 1.5, 2]
const LESSON_END = "ختام الدرس"

/** Each is an element's key on the open page. */
type Search = {
  /** The question or figure part that is open in its place. */
  open?: string
  /** The activity whose explanation, or whose MathLab, fills the screen. */
  video?: string
  mathlab?: string
}

export const Route = createFileRoute("/_student/book/$bookId/$page")({
  validateSearch: ({ open, video, mathlab }): Search => ({
    ...(typeof open === "string" && { open }),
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
    ])
  },
  pendingComponent: PageOnItsWay,
  errorComponent: BookError,
  component: BookRoute,
})

function PageOnItsWay() {
  const { bookId, page } = Route.useParams()
  const { failureReason } = useQuery({
    ...bookPageQuery(bookId, Number(page)),
    enabled: false,
  })
  return (
    <>
      <p role="status" className="py-4 text-body">
        جارٍ التحميل…
      </p>
      {failureReason instanceof ApiError && failureReason.status === 429 && (
        <TooFast />
      )}
    </>
  )
}

function BookRoute() {
  const { bookId, page: pageParam } = Route.useParams()
  const { open, video, mathlab } = Route.useSearch()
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
  const { data: me } = useQuery(meQuery)
  const stop = studyStop.use()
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
  const [zoom, setZoom] = useState(1)
  const area = useRef<HTMLDivElement>(null)
  const middle = useRef<number>(undefined)

  const book = books.find(({ id }) => id === bookId)
  const kind = book ? BOOK_KIND[book.kind] : ""
  const number = page.printed_page_number ?? String(page.page)
  // Between the lessons a page still has a name: a unit's test, an appendix.
  const part = lessonAt(parts, page.page)
  const lesson =
    page.lesson?.lesson_name ||
    (part && partTitle(part)) ||
    book?.title ||
    "الكتاب"
  usePageTitle(`${lesson}، صفحة ${number}`)

  // A new page starts from its top.
  // biome-ignore lint/correctness/useExhaustiveDependencies: runs when the page changes.
  useEffect(() => {
    if (!open) window.scrollTo(0, 0)
  }, [bookId, pageParam])

  // Zooming keeps the line in the middle of the screen where it was.
  const changeZoom = (value: number) => {
    const box = area.current?.getBoundingClientRect()
    if (box) middle.current = (window.innerHeight / 2 - box.top) / box.height
    setZoom(value)
  }
  // biome-ignore lint/correctness/useExhaustiveDependencies: runs when the zoom changes.
  useLayoutEffect(() => {
    const box = area.current?.getBoundingClientRect()
    if (box && middle.current !== undefined && middle.current > 0)
      window.scrollBy(
        0,
        box.top + middle.current * box.height - window.innerHeight / 2,
      )
  }, [zoom])

  const openElement = (id?: string) => {
    const target = id ? reading.get(id)?.page.page : undefined
    navigate({
      params: { bookId, page: String(target ?? page.page) },
      search: id ? { open: elementKey(id) } : {},
      // Opening is not a step back; going to the other page is.
      replace: !target || target === page.page,
      resetScroll: false,
    })
  }

  const idOf = (key: string) =>
    `${page.elements[0]?.id.replace(/[^/]+$/, "") ?? ""}${key}`

  // D54, D121: where the book opens next time, with what is open on the page.
  const opened = video ?? mathlab ?? open
  const at =
    opened && activitiesOf(reading).find(({ id }) => id === idOf(opened))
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

  // The full screen is a step forward, so the phone's back button closes it.
  const entered = useRef(false)
  const enter = (search: Search) => {
    entered.current = true
    navigate({ search: { open, ...search }, resetScroll: false })
  }
  const leave = () => {
    if (entered.current) router.history.back()
    else navigate({ search: { open }, replace: true, resetScroll: false })
  }
  const active = video ?? mathlab
  const activity =
    active && reading.get(idOf(active))
      ? activitiesOf(reading).find(({ id }) => id === idOf(active))
      : undefined
  // The buttons that opened it take the focus back.
  const lastActive = useRef<string>(undefined)
  useEffect(() => {
    if (active) {
      lastActive.current = `[data-pair="${idOf(active)}"] [data-open=${video ? "video" : "sheet"}]`
      return
    }
    if (!lastActive.current) return
    entered.current = false
    document
      .querySelector<HTMLElement>(lastActive.current)
      ?.focus({ preventScroll: true })
    lastActive.current = undefined
  })

  // D120, D25: the lesson's end page comes after its last page, before the next.
  const here = lessonAt(lessons, page.page)
  const endOf = here?.last_page === page.page ? here.first_page : undefined
  const sides = { bookId, page, pageCount: book?.page_count ?? 0, endOf }

  // Read a moment ago and locked since: a plan ended, or consent was withdrawn.
  if (lockOf(error)) return <BookError error={error} />
  // Study moved to another device. What is written on an open sheet stays on
  // the screen until the student closes it.
  if (stop && !activity) return <BookElsewhere stop={stop} />

  return (
    <div className="flex flex-col">
      {activity && (
        <FullScreen
          key={`${video ? "video" : "sheet"} ${activity.id}`}
          view={video ? "video" : "sheet"}
          id={activity.id}
          name={activity.name}
          reading={reading}
          waiting={previous.isLoading || next.isLoading}
          watermark={me?.watermark_code}
          onClose={leave}
        />
      )}
      <div className="flex flex-wrap items-center gap-x-3">
        <Link
          {...(book
            ? {
                to: "/subjects/$grade/$title",
                params: { grade: String(book.grade), title: book.title },
              }
            : { to: "/subjects" })}
          aria-label="رجوع"
          className="-ms-2.5 grid size-11 flex-none place-items-center rounded-chip"
        >
          <Arrow d="M4 12h16M14 6l6 6-6 6" />
        </Link>
        {book && (
          <span
            className={cn(
              "rounded-chip px-2.5 py-0.5 text-section",
              subjectColours(book.title),
            )}
          >
            {book.title}
          </span>
        )}
        <div className="min-w-0 flex-1">
          <h1 className="text-section">{lesson}</h1>
          <p className="text-meta text-ink-secondary">{kind}</p>
        </div>
        <div className="flex items-center max-lg:w-full max-lg:justify-between lg:gap-5">
          <div className="flex items-center gap-1">
            <PageLink {...sides} side="previous" />
            <p className="whitespace-nowrap text-meta">صفحة&nbsp;{number}</p>
            <PageLink {...sides} side="next" />
          </div>
          <fieldset
            aria-label="حجم الصفحة"
            className="flex rounded-chip bg-brand-tint"
          >
            {ZOOMS.map((value) => (
              <button
                key={value}
                type="button"
                aria-pressed={zoom === value}
                onClick={() => changeZoom(value)}
                className="min-h-11 min-w-13 rounded-chip text-meta text-brand-link aria-pressed:bg-brand aria-pressed:font-bold aria-pressed:text-on-brand"
              >
                <bdi dir="ltr">{value * 100}%</bdi>
              </button>
            ))}
          </fieldset>
        </div>
      </div>
      {page.review_status === "unreviewed" && (
        <p
          role="note"
          className="my-2 rounded-chip bg-info-tint px-3 py-1.5 text-meta text-info"
        >
          لم يراجع معلّم هذا المحتوى بعد.
        </p>
      )}
      <div ref={area} className="max-lg:-mx-4">
        <InteractivePage
          key={`${bookId}/${page.page}`}
          reading={reading}
          alt={`صفحة ${number}${kind && ` من ${kind}`}`}
          subject={subjectColours(book?.title ?? "")}
          zoom={zoom}
          watermark={me?.watermark_code}
          openId={open && idOf(open)}
          onOpen={openElement}
          onVideo={(id) => enter({ video: elementKey(id) })}
          onSheet={(id) => enter({ mathlab: elementKey(id) })}
          onImageFailed={refetch}
        />
      </div>
      <nav
        aria-label="صفحات الكتاب"
        className="flex justify-between gap-5 py-2.5"
      >
        <PageLink {...sides} side="previous" named />
        <PageLink {...sides} side="next" named />
      </nav>
    </div>
  )
}

/** Right to left: the page before is on the right, the one after on the left. */
const SIDES = {
  previous: {
    label: "الصفحة السابقة",
    missing: "الصفحة السابقة غير مجهّزة بعد.",
    icon: "M10 6l6 6-6 6",
  },
  next: {
    label: "الصفحة التالية",
    missing: "الصفحة التالية غير مجهّزة بعد.",
    icon: "M14 6l-6 6 6 6",
  },
}

function PageLink({
  bookId,
  page,
  pageCount,
  endOf,
  side,
  named = false,
}: {
  bookId: string
  page: BookPage
  pageCount: number
  /** The first page of the lesson that ends here. */
  endOf?: number
  side: keyof typeof SIDES
  named?: boolean
}) {
  const { label, missing, icon } = SIDES[side]
  const next = side === "next"
  const className =
    "flex min-h-11 min-w-11 items-center justify-center gap-1 rounded-chip text-section text-brand-link active:text-brand-pressed"
  if (next && endOf !== undefined)
    return (
      <Link
        to="/book/$bookId/lesson/$first"
        params={{ bookId, first: String(endOf) }}
        aria-label={LESSON_END}
        className={className}
      >
        {named && LESSON_END}
        <Arrow d={icon} />
      </Link>
    )
  const to = next ? page.next_page : page.previous_page
  if (to === null) {
    if (!named) return <span className="size-11" />
    // The book goes on, and what comes there is not prepared: said, not hidden.
    const more = next ? page.page < pageCount : page.page > 1
    return (
      <p className="self-center text-meta text-ink-secondary">
        {more && missing}
      </p>
    )
  }
  return (
    <Link
      to="/book/$bookId/$page"
      params={{ bookId, page: String(to) }}
      aria-label={label}
      className={className}
    >
      {!next && <Arrow d={icon} />}
      {named && label}
      {next && <Arrow d={icon} />}
    </Link>
  )
}
