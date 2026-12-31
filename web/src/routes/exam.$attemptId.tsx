import { useQuery, useQueryClient } from "@tanstack/react-query"
import { createFileRoute, redirect } from "@tanstack/react-router"
import { useEffect, useState, useSyncExternalStore } from "react"

import { ExamScreen } from "@/components/exam/paper"
import { ExamKeeper } from "@/lib/exam"
import { forgetHelp } from "@/lib/library"
import { useInside } from "@/lib/look"
import { meQuery } from "@/lib/student"

/**
 * The paper. Outside the shell of the other pages on purpose: an exam has no
 * way to a book, a hint or the assistant until it is submitted (D20, D132).
 */
export const Route = createFileRoute("/exam/$attemptId")({
  beforeLoad: async ({ context }) => {
    const me = await context.queryClient.ensureQueryData(meQuery)
    if (!me) throw redirect({ to: "/login" })
  },
  component: ExamPage,
})

function ExamPage() {
  useInside()
  const { attemptId } = Route.useParams()
  return <Sitting key={attemptId} attemptId={attemptId} />
}

function Sitting({ attemptId }: { attemptId: string }) {
  const { data: me } = useQuery({ ...meQuery, enabled: false })
  const [keeper] = useState(() => new ExamKeeper(attemptId))
  useEffect(() => {
    keeper.start()
    return () => keeper.stop()
  }, [keeper])
  // Hints and solutions read before the exam close with it, and open after it.
  const queryClient = useQueryClient()
  const phase = useSyncExternalStore(keeper.watch, () => keeper.phase.is)
  // biome-ignore lint/correctness/useExhaustiveDependencies: at every change of phase.
  useEffect(() => forgetHelp(queryClient), [phase, queryClient])
  return <ExamScreen keeper={keeper} watermark={me?.watermark_code} />
}
