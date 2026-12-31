import { useQuery, useSuspenseQuery } from "@tanstack/react-query"
import { createFileRoute, Link, redirect } from "@tanstack/react-router"

import { AppSheet, Lead } from "@/components/app/frame"
import { Icon } from "@/components/app/icon"
import { PageFigure, usePagePart } from "@/components/plan/page-figure"
import { Title } from "@/components/plan/parts"
import {
  bookName,
  placeLink,
  placesIn,
  placeTitle,
} from "@/components/plan/stopped"
import { shortDay } from "@/lib/dates"
import {
  bookPageQuery,
  booksQuery,
  lessonAt,
  lessonsQuery,
  subjectStyle,
} from "@/lib/library"
import { lessonWorkQuery, placesQuery } from "@/lib/practice"
import { usePageTitle } from "@/lib/use-page-title"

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
    if (!found) throw redirect({ to: "/today" })
    await Promise.all([
      queryClient.ensureQueryData(lessonsQuery(bookId)),
      // Closed for some, which is said in its place.
      queryClient.prefetchQuery(bookPageQuery(bookId, found.place.page)),
    ])
  },
  component: LeftPage,
})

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
  const part = usePagePart(book.id, place.page, place.activity_id)
  const { name } = part
  const lesson = lessonAt(lessons, place.page)
  const { data: work } = useQuery({
    ...lessonWorkQuery(book.id, lesson?.first_page ?? 0),
    enabled: !!lesson && place.activity_id !== null,
  })
  const colour = subjectStyle(book.title)
  const number = place.printed_page_number ?? place.page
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
          <Link to="/today" aria-label="ارجع إلى خطتي" className="app-square">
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
          <PageFigure
            part={part}
            subject={book.title}
            kind={book.kind}
            number={number}
          />
        </section>
      </AppSheet>
    </>
  )
}
