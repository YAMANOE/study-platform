import { createFileRoute } from "@tanstack/react-router"
import { z } from "zod"

import { PlanScreen } from "@/components/plan/plan-screen"
import { dayOf } from "@/lib/dates"
import { booksQuery } from "@/lib/library"
import { placesQuery } from "@/lib/practice"

/** «خطتي»: this week, or the one of the day in the address. */
export const Route = createFileRoute("/_student/week")({
  validateSearch: z.object({ from: z.string().optional().catch(undefined) }),
  loader: ({ context: { queryClient } }) =>
    Promise.all([
      queryClient.ensureQueryData(booksQuery),
      queryClient.fetchQuery(placesQuery),
    ]),
  component: Week,
})

function Week() {
  const { from } = Route.useSearch()
  return <PlanScreen week day={dayOf(from) ?? new Date()} />
}
