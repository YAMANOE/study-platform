import { Link } from "@tanstack/react-router"

import { Lead } from "@/components/app/frame"
import { StopLine } from "@/components/subjects/place"
import type { Book, StoredPlace } from "@/lib/api"
import { BOOK_KIND, subjectStyle } from "@/lib/library"
import { searchOf } from "@/lib/subjects"

/** Where the student stopped last, and the one blue key that goes on from it. */
export function GoOn({
  state,
  book,
  place,
}: {
  state: string
  book: Book
  place: StoredPlace
}) {
  const kind = BOOK_KIND[book.kind]
  return (
    <div>
      <Lead
        state={state}
        title={place.lesson_name ?? kind}
        about={`${book.title}، ${kind}`}
        colour={subjectStyle(book.title)["--subject-edge"]}
        more={<StopLine place={place} />}
      />
      <Link
        to="/book/$bookId/$page"
        params={{ bookId: book.id, page: String(place.page) }}
        search={searchOf(place)}
        className="app-key app-key-main"
      >
        كمّل من مكانك
      </Link>
    </div>
  )
}

/** The same four lines before any book was opened. */
export function Begin({
  title,
  book,
  first,
  number,
  trial,
}: {
  title: string
  book: Book
  /** The sheet of the first lesson, or of the trial lesson. */
  first?: number
  /** Printed on it. */
  number?: string
  trial: boolean
}) {
  return (
    <div>
      <Lead
        state="لم تفتح كتابًا بعد"
        title={trial ? "ابدأ بالدرس التجريبي" : title}
        about={`${book.title}، ${BOOK_KIND[book.kind]}`}
        colour={subjectStyle(book.title)["--subject-edge"]}
        more={
          trial
            ? "مفتوح لك دون اشتراك."
            : number
              ? `أول درس في صفحة ${number}`
              : "اختر درسك من فهرس الكتاب."
        }
      />
      {first !== undefined && (
        <Link
          to="/book/$bookId/$page"
          params={{ bookId: book.id, page: String(first) }}
          className="app-key app-key-main"
        >
          {trial ? "افتح الدرس التجريبي" : "ابدأ من أول درس"}
        </Link>
      )}
    </div>
  )
}
