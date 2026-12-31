import { createFileRoute } from "@tanstack/react-router"
import { z } from "zod"

import { PlanScreen, planLoader } from "@/components/plan/plan-screen"
import { dayOf } from "@/lib/dates"

/** The student's home: «خطتي», today or the day in the address. */
export const Route = createFileRoute("/_student/")({
  validateSearch: z.object({
    day: z.string().optional().catch(undefined),
    add: z.string().optional().catch(undefined),
  }),
  loaderDeps: ({ search: { day } }) => ({ day }),
  loader: ({ context: { queryClient, visitor }, deps: { day } }) =>
    // A visitor sees the landing page at this address, and has no plan.
    visitor ? undefined : planLoader(queryClient, dayOf(day) ?? new Date()),
  component: Today,
})

function Today() {
  const { day, add } = Route.useSearch()
  return <PlanScreen day={dayOf(day) ?? new Date()} add={add} />
}
