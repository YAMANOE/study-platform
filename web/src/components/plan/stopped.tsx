import { useQuery } from "@tanstack/react-query"
import { Link } from "@tanstack/react-router"

import { Card, PageTop } from "@/components/app/page"
import { LeadCard } from "@/components/plan/parts"
import type { Book, StoredPlace } from "@/lib/api"
import {
  activitiesOf,
  BOOK_KIND,
  bookPageQuery,
  elementKey,
  Reading,
  spoken,
} from "@/lib/library"

/** The way back into the book, with what was open there open again (D54). */
export const placeLink = ({ book_id, page, activity_id, view }: StoredPlace) =>
  ({
    to: "/book/$bookId/$page",
    params: { bookId: book_id, page: String(page) },
    search:
      activity_id && view !== "question"
        ? {
            [view === "explanation" ? "video" : "mathlab"]:
              elementKey(activity_id),
          }
        : {},
  }) as const

/** The printed name of what was open: «مثال 3», «السؤال 14». */
export function usePlaceName({
  book_id,
  page,
  activity_id,
}: Pick<StoredPlace, "book_id" | "page" | "activity_id">) {
  const { data } = useQuery({
    ...bookPageQuery(book_id, page),
    enabled: activity_id !== null,
  })
  const found =
    data && activitiesOf(new Reading(data)).find(({ id }) => id === activity_id)
  return found && spoken(found.short)
}

const pageOf = ({ page, printed_page_number }: StoredPlace) =>
  `صفحة ${printed_page_number ?? page}`

/** The lesson, or the book where the page is in no lesson. */
export const placeTitle = (place: StoredPlace, book: Book) =>
  place.lesson_name ? spoken(place.lesson_name) : BOOK_KIND[book.kind]

export const bookName = ({ title, kind }: Book) =>
  `${title}، ${BOOK_KIND[kind]}`

/** Where the student stopped last, as what leads the plan. */
export function StoppedLead({
  place,
  book,
}: {
  place: StoredPlace
  book: Book
}) {
  const name = usePlaceName(place)
  return (
    <LeadCard
      state="توقفت هنا"
      title={placeTitle(place, book)}
      about={bookName(book)}
      more={[pageOf(place), name].filter(Boolean).join("، ")}
      subject={book.title}
    >
      <Link {...placeLink(place)} className="app-key app-key-main">
        كمّل من مكانك
      </Link>
      <Link
        to="/left/$bookId"
        params={{ bookId: book.id }}
        className="app-quiet"
      >
        تفاصيل ما تركته
      </Link>
    </LeadCard>
  )
}

/** The place in another book, beside what leads. */
export function StoppedToo({
  place,
  book,
}: {
  place: StoredPlace
  book: Book
}) {
  const name = usePlaceName(place)
  return (
    <Card data-second-place className="pl-stopped">
      <p className="app-strong">{placeTitle(place, book)}</p>
      <p className="app-soft">
        {[bookName(book), pageOf(place), name].filter(Boolean).join("، ")}
      </p>
      <Link
        {...placeLink(place)}
        aria-label={`كمّل من مكانك: ${placeTitle(place, book)}`}
        className="app-key"
      >
        كمّل من مكانك
      </Link>
    </Card>
  )
}

/** The same place as the top line of a page that is not of the plan. */
export function StoppedTop({
  place,
  book,
  ...top
}: {
  place: StoredPlace
  book: Book
} & Pick<React.ComponentProps<typeof PageTop>, "title" | "back">) {
  const name = usePlaceName(place)
  return (
    <PageTop
      {...top}
      lead={placeTitle(place, book)}
      facts={[
        "توقفت هنا",
        bookName(book),
        [pageOf(place), name].filter(Boolean).join("، "),
      ]}
    >
      <Link {...placeLink(place)} className="app-key app-key-main">
        كمّل من مكانك
      </Link>
    </PageTop>
  )
}

/** The places whose book is still here, the last one read first. */
export const placesIn = (places: StoredPlace[], books: Book[]) =>
  places.flatMap((place) => {
    const book = books.find(({ id }) => id === place.book_id)
    return book ? [{ place, book }] : []
  })

/** For a student who stopped nowhere yet. */
export const StartLead = () => (
  <LeadCard
    state="ابدأ من كتابك"
    title="اختر مادة"
    about="افتح أي درس تريده."
    more="نحفظ مكانك عندما تتوقف."
  >
    <Link to="/subjects" className="app-key app-key-main">
      افتح موادي
    </Link>
  </LeadCard>
)
