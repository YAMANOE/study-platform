import { createFileRoute } from "@tanstack/react-router"
import { z } from "zod"

import { PlanScreen } from "@/components/plan/plan-screen"
import { dayOf } from "@/lib/dates"
import { booksQuery } from "@/lib/library"
import { placesQuery } from "@/lib/practice"

/** The student's home: «خطتي», today or the day in the address. */
export const Route = createFileRoute("/_student/")({
  validateSearch: z.object({ day: z.string().optional().catch(undefined) }),
  loader: ({ context: { queryClient, visitor } }) =>
    // A visitor sees the landing page at this address, and has no places.
    visitor
      ? undefined
      : Promise.all([
          queryClient.ensureQueryData(booksQuery),
          // Fetched at every visit: the student has just come from a book.
          queryClient.fetchQuery(placesQuery),
        ]),
  component: Today,
})

function Today() {
  const { day } = Route.useSearch()
  return <PlanScreen day={dayOf(day) ?? new Date()} />
}
