import { createFileRoute } from "@tanstack/react-router"
import { z } from "zod"

import { PlanScreen, planLoader } from "@/components/plan/plan-screen"
import { dayOf } from "@/lib/dates"

/** «خطتي»: today or the day in the address. */
export const Route = createFileRoute("/_student/today")({
  validateSearch: z.object({
    day: z.string().optional().catch(undefined),
    add: z.string().optional().catch(undefined),
  }),
  loaderDeps: ({ search: { day } }) => ({ day }),
  loader: ({ context: { queryClient }, deps: { day } }) =>
    planLoader(queryClient, dayOf(day) ?? new Date()),
  component: Today,
})

function Today() {
  const { day, add } = Route.useSearch()
  return <PlanScreen day={dayOf(day) ?? new Date()} add={add} />
}
