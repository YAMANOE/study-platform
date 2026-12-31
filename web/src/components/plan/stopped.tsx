import { useQuery } from "@tanstack/react-query"
import { Link } from "@tanstack/react-router"

import { Lead } from "@/components/app/frame"
import type { Book, StoredPlace } from "@/lib/api"
import {
  activitiesOf,
  BOOK_KIND,
  bookPageQuery,
  elementKey,
  Reading,
  spoken,
  subjectStyle,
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

/** The first four lines and the blue key: where the student stopped last. */
export function StoppedLead({
  place,
  book,
}: {
  place: StoredPlace
  book: Book
}) {
  const name = usePlaceName(place)
  return (
    <>
      <Lead
        state="توقفت هنا"
        title={placeTitle(place, book)}
        about={bookName(book)}
        colour={subjectStyle(book.title)["--subject-edge"]}
        more={[pageOf(place), name].filter(Boolean).join("، ")}
      />
      <Link {...placeLink(place)} className="app-key app-key-main">
        كمّل من مكانك
      </Link>
    </>
  )
}

/** The place in another book, under the first. */
export function StoppedToo({
  place,
  book,
}: {
  place: StoredPlace
  book: Book
}) {
  const name = usePlaceName(place)
  return (
    <div data-second-place className="app-part">
      <p className="app-strong">{placeTitle(place, book)}</p>
      <p className="app-soft mb-3">
        {[bookName(book), pageOf(place), name].filter(Boolean).join("، ")}
      </p>
      <Link
        {...placeLink(place)}
        aria-label={`كمّل من مكانك: ${placeTitle(place, book)}`}
        className="app-key"
      >
        كمّل من مكانك
      </Link>
    </div>
  )
}

/** The places whose book is still here, the last one read first. */
export const placesIn = (places: StoredPlace[], books: Book[]) =>
  places.flatMap((place) => {
    const book = books.find(({ id }) => id === place.book_id)
    return book ? [{ place, book }] : []
  })

/** The same place of the panel for a student who stopped nowhere yet. */
export const StartLead = () => (
  <>
    <Lead
      state="ابدأ من كتابك"
      title="اختر مادة"
      about="افتح أي درس تريده."
      more="نحفظ مكانك عندما تتوقف."
    />
    <Link to="/subjects" className="app-key app-key-main">
      افتح موادي
    </Link>
  </>
)
