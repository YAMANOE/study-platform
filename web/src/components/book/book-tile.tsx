import { Link } from "@tanstack/react-router"

import type { Book, StoredPlace } from "@/lib/api"
import {
  BOOK_KIND,
  elementKey,
  SEMESTERS,
  type Subject,
  subjectColours,
} from "@/lib/library"
import { cn } from "@/lib/utils"

/**
 * One subject and its books side by side, each by its own name (D09, D54).
 * A book opens where the student stopped in it.
 */
export function Books({
  subject: { title, books },
  places,
  locked,
  children,
}: {
  subject: Subject
  places: StoredPlace[]
  /** Whether only the trial lesson opens for this student. */
  locked: boolean
  children: React.ReactNode
}) {
  const several = books.some(({ semester }) => semester !== books[0].semester)
  return (
    <div
      className={cn(
        "flex flex-col gap-2 rounded-current-task p-2",
        subjectColours(title),
      )}
    >
      <div className="px-2.5 pt-2">
        {children}
        {!several && (
          <p className="text-meta">
            {SEMESTERS[books[0].semester] ?? books[0].semester}
          </p>
        )}
      </div>
      <ul className="grid grid-cols-2 gap-2">
        {books.map((book) => (
          <li key={book.id} className="flex only:col-span-2">
            <BookTile
              book={book}
              place={places.find(({ book_id }) => book_id === book.id)}
              semester={several}
              locked={locked}
            />
          </li>
        ))}
      </ul>
    </div>
  )
}

/** The page opens as it was left: the question, its explanation or its sheet. */
function searchOf({ activity_id, view }: StoredPlace) {
  if (!activity_id) return {}
  const key = elementKey(activity_id)
  if (view === "explanation") return { video: key }
  return view === "sheet" ? { mathlab: key } : { open: key }
}

function BookTile({
  book,
  place,
  semester,
  locked,
}: {
  book: Book
  place?: StoredPlace
  semester: boolean
  locked: boolean
}) {
  // Without a plan, a book never opened begins where something is open.
  const trial = locked && !place ? book.trial_lesson : null
  const missing = book.pages_prepared < book.page_count
  return (
    <Link
      to="/book/$bookId/$page"
      params={{
        bookId: book.id,
        page: String(
          place?.page ?? trial?.first_page ?? book.pages_available[0],
        ),
      }}
      search={place ? searchOf(place) : {}}
      data-book={book.id}
      className="flex min-w-0 flex-1 flex-col rounded-button bg-surface px-3.5 py-3 text-ink active:bg-brand-tint"
    >
      <span className="text-subject">{BOOK_KIND[book.kind]}</span>
      {semester && (
        <span className="text-meta">
          {SEMESTERS[book.semester] ?? book.semester}
        </span>
      )}
      <span className="mt-1.5 text-section text-brand-link">
        {place ? "كمّل من مكانك" : trial ? "افتح الدرس التجريبي" : "افتح الكتاب"}
      </span>
      <span className="text-meta text-ink-secondary">
        {place ? (
          <>
            صفحة&nbsp;{place.printed_page_number ?? place.page}
            {place.lesson_name && ` · ${place.lesson_name}`}
          </>
        ) : (
          "لم تفتحه بعد"
        )}
      </span>
      {missing && (
        <span className="mt-auto pt-1.5 text-meta text-ink-secondary">
          المجهّز منه {book.pages_prepared} من {book.page_count} صفحة
        </span>
      )}
    </Link>
  )
}
