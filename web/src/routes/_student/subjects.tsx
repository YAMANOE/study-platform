import { useQuery, useSuspenseQuery } from "@tanstack/react-query"
import { createFileRoute, Link } from "@tanstack/react-router"

import { Books } from "@/components/book/book-tile"
import { EmptyPage } from "@/components/empty-page"
import { Button } from "@/components/ui/button"
import { booksQuery, GRADES, subjectsOf } from "@/lib/library"
import { booksLocked, myPlanQuery } from "@/lib/plan"
import { placesQuery } from "@/lib/practice"
import { meQuery } from "@/lib/student"
import { usePageTitle } from "@/lib/use-page-title"

/** «موادي»: the subjects of the student's grade, each with its books (D09). */
export const Route = createFileRoute("/_student/subjects")({
  loader: async ({ context: { queryClient } }) => {
    await Promise.all([
      queryClient.ensureQueryData(booksQuery),
      // Fetched at every visit: the student has just come from a book.
      queryClient.fetchQuery(placesQuery),
      // Only for the marks: without it the books are listed all the same.
      queryClient.prefetchQuery(myPlanQuery),
    ])
  },
  component: SubjectsPage,
})

function SubjectsPage() {
  const { data: books } = useSuspenseQuery(booksQuery)
  const { data: places } = useSuspenseQuery(placesQuery)
  const { data: me } = useQuery(meQuery)
  const { data: mine } = useQuery(myPlanQuery)
  usePageTitle("موادي")
  if (!me) return null
  const subjects = subjectsOf(books, me.grade)
  if (subjects.length === 0)
    return <EmptyPage title="موادي" text="لا توجد كتب لصفّك بعد." />

  return (
    <>
      <div className="flex items-center justify-between gap-3">
        <h1 className="text-title">موادي</h1>
        <Button asChild variant="quiet" className="self-center">
          <Link to="/exams">امتحاناتي</Link>
        </Button>
      </div>
      <p className="text-meta text-ink-secondary">{GRADES[me.grade]}</p>
      <ul className="mt-3 grid items-start gap-3 lg:grid-cols-2">
        {subjects.map((subject) => (
          <li key={subject.title}>
            <Books subject={subject} places={places} locked={booksLocked(mine)}>
              <div className="flex items-center justify-between gap-3">
                <h2 className="text-section">{subject.title}</h2>
                <Button asChild variant="quiet">
                  <Link
                    to="/subjects/$grade/$title"
                    params={{
                      grade: String(subject.grade),
                      title: subject.title,
                    }}
                    aria-label={`فهرس الدروس، ${subject.title}`}
                  >
                    فهرس الدروس
                  </Link>
                </Button>
              </div>
            </Books>
          </li>
        ))}
      </ul>
    </>
  )
}
