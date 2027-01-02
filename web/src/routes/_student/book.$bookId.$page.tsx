import { useQuery } from "@tanstack/react-query"
import {
  createFileRoute,
  type ErrorComponentProps,
} from "@tanstack/react-router"

import { AppSheet } from "@/components/app/frame"
import { BookError } from "@/components/book/book-error"
import { TooFast } from "@/components/book/too-fast"
import { Reader, type ReaderSearch } from "@/components/reader/reader"
import { ApiError } from "@/lib/api"
import {
  bookPageQuery,
  booksQuery,
  lessonsQuery,
  pagesQuery,
} from "@/lib/library"
import { placesQuery } from "@/lib/practice"

export const Route = createFileRoute("/_student/book/$bookId/$page")({
  validateSearch: ({ open, view, video, mathlab }): ReaderSearch => ({
    ...(typeof open === "string" && { open }),
    ...(view === "larger" && { view }),
    ...(typeof video === "string" && { video }),
    ...(typeof mathlab === "string" && { mathlab }),
  }),
  loader: async ({ context: { queryClient }, params, cause }) => {
    if (!/^[1-9]\d{0,3}$/.test(params.page))
      throw new ApiError(404, "page_not_prepared")
    const page = bookPageQuery(params.bookId, Number(params.page))
    await Promise.all([
      // While he turns the pages, each says for itself what is wrong with it.
      cause !== "stay" && queryClient.ensureQueryData(page),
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
  const { bookId, page } = Route.useParams()
  const search = Route.useSearch()
  const navigate = Route.useNavigate()
  return (
    <Reader
      key={bookId}
      bookId={bookId}
      page={Number(page)}
      search={search}
      move={({ page: to, search: change = {}, replace }) =>
        navigate({
          params: to ? { bookId, page: String(to) } : undefined,
          search: (before) => {
            const after = { ...before, ...change } as ReaderSearch
            for (const name of Object.keys(after) as (keyof ReaderSearch)[])
              if (!after[name]) delete after[name]
            return after
          },
          replace,
          resetScroll: false,
        })
      }
    />
  )
}
