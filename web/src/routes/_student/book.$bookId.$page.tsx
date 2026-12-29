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
import { useEffect, useLayoutEffect, useMemo, useRef, useState } from "react"

import { InteractivePage } from "@/components/book/book-page"
import { FullScreen } from "@/components/book/full-screen"
import { Button } from "@/components/ui/button"
import { ApiError } from "@/lib/api"
import {
  activitiesOf,
  BOOK_KIND,
  bookPageQuery,
  booksQuery,
  elementKey,
  Reading,
  subjectColours,
} from "@/lib/library"
import { meQuery } from "@/lib/student"
import { usePageTitle } from "@/lib/use-page-title"
import { cn } from "@/lib/utils"
import { apiErrorMessage } from "@/lib/validation"

const ZOOMS = [1, 1.5, 2]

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
    ])
  },
  pendingComponent: () => (
    <p role="status" className="py-4 text-body">
      جارٍ التحميل…
    </p>
  ),
  errorComponent: BookError,
  component: BookRoute,
})

function BookRoute() {
  const { bookId, page: pageParam } = Route.useParams()
  const { open, video, mathlab } = Route.useSearch()
  const router = useRouter()
  const navigate = Route.useNavigate()
  const { data: page } = useSuspenseQuery(
    bookPageQuery(bookId, Number(pageParam)),
  )
  const { data: books } = useSuspenseQuery(booksQuery)
  const { data: me } = useQuery(meQuery)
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
  const lesson = page.lesson?.lesson_name ?? book?.title ?? "الكتاب"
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
  const idOf = (key: string) =>
    `${page.elements[0]?.id.replace(/[^/]+$/, "") ?? ""}${key}`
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
          to="/subjects"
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
            <PageLink
              bookId={bookId}
              page={page.previous_page}
              side="previous"
            />
            <p className="whitespace-nowrap text-meta">صفحة&nbsp;{number}</p>
            <PageLink bookId={bookId} page={page.next_page} side="next" />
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
        />
      </div>
      <nav
        aria-label="صفحات الكتاب"
        className="flex justify-between gap-5 py-2.5"
      >
        <PageLink
          bookId={bookId}
          page={page.previous_page}
          side="previous"
          named
        />
        <PageLink bookId={bookId} page={page.next_page} side="next" named />
      </nav>
    </div>
  )
}

/** Right to left: the page before is on the right, the one after on the left. */
const SIDES = {
  previous: { label: "الصفحة السابقة", icon: "M10 6l6 6-6 6" },
  next: { label: "الصفحة التالية", icon: "M14 6l-6 6 6 6" },
}

function PageLink({
  bookId,
  page,
  side,
  named = false,
}: {
  bookId: string
  page: number | null
  side: keyof typeof SIDES
  named?: boolean
}) {
  const { label, icon } = SIDES[side]
  if (page === null) return <span className={named ? undefined : "size-11"} />
  return (
    <Link
      to="/book/$bookId/$page"
      params={{ bookId, page: String(page) }}
      aria-label={label}
      className="flex min-h-11 min-w-11 items-center justify-center gap-1 rounded-chip text-section text-brand-link active:text-brand-pressed"
    >
      {side === "previous" && <Arrow d={icon} />}
      {named && label}
      {side === "next" && <Arrow d={icon} />}
    </Link>
  )
}

function Arrow({ d }: { d: string }) {
  return (
    <svg
      aria-hidden="true"
      width="24"
      height="24"
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="2"
      strokeLinecap="round"
      strokeLinejoin="round"
    >
      <path d={d} />
    </svg>
  )
}

function BookError({ error }: ErrorComponentProps) {
  const router = useRouter()
  const queryClient = useQueryClient()
  const { status, code } =
    error instanceof ApiError ? error : { status: undefined, code: undefined }

  // Signed out meanwhile: asking who is signed in leads to the log-in page.
  useEffect(() => {
    if (status === 401) queryClient.invalidateQueries(meQuery)
  }, [status, queryClient])

  const missing =
    code === "book_not_found"
      ? ["هذا الكتاب غير موجود", "اختر كتابًا من موادك."]
      : code === "page_not_prepared"
        ? ["هذه الصفحة غير مجهّزة بعد", "افتح درسًا مجهّزًا من موادك."]
        : undefined
  const [title, text] = missing ?? ["لم تُفتح الصفحة", apiErrorMessage(error)]
  usePageTitle(title)

  return (
    <div className="flex flex-col gap-3 pt-4 lg:pt-0">
      <h1 className="text-title">{title}</h1>
      <p role="alert" className="text-body">
        {text}
      </p>
      {!missing && (
        <Button
          className="self-start max-lg:self-stretch"
          onClick={() => router.invalidate()}
        >
          حاول مرة ثانية
        </Button>
      )}
      <Button asChild variant="quiet">
        <Link to="/subjects">افتح موادي</Link>
      </Button>
    </div>
  )
}
