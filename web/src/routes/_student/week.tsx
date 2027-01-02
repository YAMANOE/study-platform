import { createFileRoute } from "@tanstack/react-router"
import { z } from "zod"

import { PlanScreen, planLoader } from "@/components/plan/plan-screen"
import { dayOf } from "@/lib/dates"

/** «خطتي»: this week, or the one of the day in the address. */
export const Route = createFileRoute("/_student/week")({
  validateSearch: z.object({
    from: z.string().optional().catch(undefined),
    add: z.string().optional().catch(undefined),
  }),
  loaderDeps: ({ search: { from } }) => ({ from }),
  loader: ({ context: { queryClient }, deps: { from } }) =>
    planLoader(queryClient, dayOf(from) ?? new Date()),
  component: Week,
})

function Week() {
  const { from, add } = Route.useSearch()
  return <PlanScreen week day={dayOf(from) ?? new Date()} add={add} />
}
