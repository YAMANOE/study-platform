import { useQuery, useSuspenseQuery } from "@tanstack/react-query"
import { createFileRoute, Link } from "@tanstack/react-router"
import { useLayoutEffect } from "react"

import { Cover } from "@/components/home/cover"
import "@/components/subjects/shelf.css"
import { coversQuery } from "@/lib/home"
import {
  BOOK_KIND,
  booksQuery,
  type Subject,
  subjectStyle,
} from "@/lib/library"
import { land, loadShelf, shelvesOf, takeOff } from "@/lib/shelf"
import { meQuery } from "@/lib/student"
import { classLine } from "@/lib/subjects"
import { usePageTitle } from "@/lib/use-page-title"
import { cn } from "@/lib/utils"

/** «موادي» (board J91): each subject by the covers of its books (D09). */
export const Route = createFileRoute("/_student/subjects")({
  loader: async ({ context: { queryClient } }) => {
    await Promise.all([
      loadShelf(queryClient),
      // Without the list of covers the names are enough.
      queryClient.prefetchQuery(coversQuery),
    ])
  },
  component: SubjectsPage,
})

function SubjectsPage() {
  const { data: books } = useSuspenseQuery(booksQuery)
  const { data: covers = [] } = useQuery(coversQuery)
  const { data: me } = useQuery(meQuery)
  usePageTitle("موادي")
  useLayoutEffect(land, [])
  if (!me) return null
  const { ready, coming } = shelvesOf(books, me.grade, covers)
  return (
    <>
      <header className="app-title hm-title sh-title">
        <div>
          <h1 tabIndex={-1}>موادي</h1>
          <p>{classLine(me.grade, me.track)}</p>
        </div>
      </header>
      <main className="sh-page">
        {ready.length > 0 && (
          <ul className="sh-shelf">
            {ready.map((subject) => (
              <Pair key={subject.title} subject={subject} />
            ))}
          </ul>
        )}
        {coming.length > 0 && (
          <section className="sh-coming" aria-labelledby="coming">
            <h2 id="coming">غير جاهزة بعد</h2>
            <ul>
              {coming.map(({ title, bookId }) => (
                <li key={title} data-coming={title}>
                  <Cover bookId={bookId} subject={title} className="sh-small" />
                  <span className={cn(!bookId && "sr-only")}>{title}</span>
                </li>
              ))}
            </ul>
          </section>
        )}
      </main>
    </>
  )
}

/** The student's book, and what goes with it behind it. */
function Pair({ subject: { title, grade, books } }: { subject: Subject }) {
  const [front, behind] = books
  return (
    <li data-subject={title} style={subjectStyle(title) as React.CSSProperties}>
      <Link
        to="/subjects/$grade/$title"
        params={{ grade: String(grade), title }}
        onClick={takeOff}
        className="sh-subject"
      >
        <span className={cn("sh-pair", !behind && "sh-pair-one")}>
          {behind && (
            <span data-flies={behind.id} className="sh-behind">
              <Cover
                bookId={behind.id}
                subject={title}
                kind={BOOK_KIND[behind.kind]}
                missing={behind.cover_url === null}
              />
            </span>
          )}
          <span data-flies={front.id}>
            <Cover
              bookId={front.id}
              subject={title}
              kind={BOOK_KIND[front.kind]}
              missing={front.cover_url === null}
            />
          </span>
        </span>
        <span className="sh-name">{title}</span>
      </Link>
    </li>
  )
}
