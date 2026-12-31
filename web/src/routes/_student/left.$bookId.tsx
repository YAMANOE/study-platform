import { useQuery, useSuspenseQuery } from "@tanstack/react-query"
import { createFileRoute, Link, redirect } from "@tanstack/react-router"
import { useMemo } from "react"

import { AppSheet, Lead } from "@/components/app/frame"
import { Icon } from "@/components/app/icon"
import { LockNote } from "@/components/locked"
import { PageCrop } from "@/components/plan/page-crop"
import { Title } from "@/components/plan/parts"
import {
  bookName,
  placeLink,
  placesIn,
  placeTitle,
} from "@/components/plan/stopped"
import type { Box } from "@/lib/api"
import { shortDay } from "@/lib/dates"
import {
  activitiesOf,
  bookPageQuery,
  booksQuery,
  lessonAt,
  lessonsQuery,
  Reading,
  spoken,
  subjectStyle,
} from "@/lib/library"
import { lockOf } from "@/lib/plan"
import { lessonWorkQuery, placesQuery } from "@/lib/practice"
import { meQuery } from "@/lib/student"
import { usePageTitle } from "@/lib/use-page-title"
import { apiErrorMessage } from "@/lib/validation"

/**
 * What the student left in one book, on the real page (D255). It is the screen
 * of a task («تفاصيل المهمة») without what only a plan can give it: a time.
 */
export const Route = createFileRoute("/_student/left/$bookId")({
  loader: async ({ context: { queryClient }, params: { bookId } }) => {
    const [books, places] = await Promise.all([
      queryClient.ensureQueryData(booksQuery),
      queryClient.fetchQuery(placesQuery),
    ])
    const found = placesIn(places, books).find(({ book }) => book.id === bookId)
    if (!found) throw redirect({ to: "/" })
    await Promise.all([
      queryClient.ensureQueryData(lessonsQuery(bookId)),
      // Closed for some, which is said in its place.
      queryClient.prefetchQuery(bookPageQuery(bookId, found.place.page)),
    ])
  },
  component: LeftPage,
})

/** The part of the page that holds all of these, with a little air. */
function around(boxes: Box[]): Box {
  const pad = 0.012
  return [
    Math.max(Math.min(...boxes.map(([x]) => x)) - pad, 0),
    Math.max(Math.min(...boxes.map(([, y]) => y)) - pad, 0),
    Math.min(Math.max(...boxes.map(([, , x]) => x)) + pad, 1),
    Math.min(Math.max(...boxes.map(([, , , y]) => y)) + pad, 1),
  ]
}

function LeftPage() {
  const { bookId } = Route.useParams()
  const { data: places } = useSuspenseQuery(placesQuery)
  const { data: books } = useSuspenseQuery(booksQuery)
  const found = placesIn(places, books).find(({ book }) => book.id === bookId)
  // Only while the way home is being taken.
  if (!found) return null
  return <Left {...found} />
}

function Left({ place, book }: ReturnType<typeof placesIn>[number]) {
  const { data: lessons } = useSuspenseQuery(lessonsQuery(book.id))
  const { data: page, error } = useQuery(bookPageQuery(book.id, place.page))
  const { data: me } = useQuery(meQuery)
  const lesson = lessonAt(lessons, place.page)
  const { data: work } = useQuery({
    ...lessonWorkQuery(book.id, lesson?.first_page ?? 0),
    enabled: !!lesson && place.activity_id !== null,
  })
  const lock = lockOf(error)
  const colour = subjectStyle(book.title)
  const number = place.printed_page_number ?? place.page
  const { name, box } = useMemo(() => {
    const whole: Box = [0, 0, 1, 1]
    if (!page || !place.activity_id) return { box: whole }
    const reading = new Reading(page)
    const activity = activitiesOf(reading).find(
      ({ id }) => id === place.activity_id,
    )
    if (!activity) return { box: whole }
    const shown = [
      ...reading.chain(activity.id),
      ...reading.figures(activity.id),
      ...reading.tables(activity.id),
    ]
    return {
      name: spoken(activity.short),
      box: around(
        shown
          .filter((one) => one.page === page)
          .map(({ element }) => element.bbox),
      ),
    }
  }, [page, place.activity_id])
  const written = work?.some(
    ({ activity_id, sheet_written }) =>
      activity_id === place.activity_id && sheet_written,
  )
  const title = placeTitle(place, book)
  usePageTitle(title)

  return (
    <>
      <Title
        back={
          <Link to="/" aria-label="ارجع إلى خطتي" className="app-square">
            <Icon name="back" size={24} />
          </Link>
        }
      >
        {title}
      </Title>
      <AppSheet style={colour as React.CSSProperties}>
        <section aria-label="التالي" className="app-panel">
          <Lead
            state="توقفت هنا"
            title={name ?? `صفحة ${number}`}
            about={
              written
                ? "كتابتك محفوظة كما تركتها."
                : place.saved_at
                  ? `آخر مرة: ${shortDay(place.saved_at)}`
                  : "مكانك محفوظ."
            }
            more={`${bookName(book)}، صفحة ${number}`}
          />
          <Link {...placeLink(place)} className="app-key app-key-main">
            كمّل من مكانك
          </Link>
        </section>
        <section aria-label="من كتابك" className="app-canvas">
          {lock && <LockNote lock={lock} />}
          {error && !lock && (
            <p role="alert" className="app-no">
              {apiErrorMessage(error)}
            </p>
          )}
          {page && (
            <figure data-left-page>
              <div className="pl-page">
                <div className="pl-page-head">
                  <span>{bookName(book)}</span>
                  <span>{number}</span>
                </div>
                <PageCrop
                  page={page}
                  box={box}
                  alt={[bookName(book), `صفحة ${number}`, name]
                    .filter(Boolean)
                    .join("، ")}
                  code={me?.watermark_code ?? undefined}
                />
              </div>
              <figcaption className="app-t14 app-soft mt-2">
                {["من كتابك", `صفحة ${number}`, name]
                  .filter(Boolean)
                  .join("، ")}
                .
              </figcaption>
            </figure>
          )}
        </section>
      </AppSheet>
    </>
  )
}
