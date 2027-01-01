import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import { useEffect, useRef } from "react"

import { HelpClosed } from "@/components/exam/help-closed"
import { LockNote } from "@/components/locked"
import { RichText } from "@/components/rich-text"
import { getHints, openHint } from "@/lib/api"
import { examIn } from "@/lib/notices"
import { lockOf } from "@/lib/plan"
import { useOperationId } from "@/lib/use-operation-id"
import { apiErrorMessage } from "@/lib/validation"

const TITLES = ["التلميح الأول", "التلميح الثاني"]

/**
 * On the card of MathLab. Two at most (D96), each one only when asked for (D93):
 * «تلميح» asked for the first. The text itself comes from the server at that
 * moment, which records that it was opened, so a hint opened before is still
 * open.
 */
export function Hints({
  id,
  original,
}: {
  id: string
  /** In place of a hint whose maths cannot be read. */
  original: React.ReactNode
}) {
  const queryClient = useQueryClient()
  const queryKey = ["hints", id]
  const { data, error, refetch } = useQuery({
    queryKey,
    queryFn: () => getHints(id),
  })
  const operationId = useOperationId()
  const last = useRef<HTMLHeadingElement>(null)
  const asked = useRef(false)
  const opening = useMutation({
    mutationFn: (level: number) =>
      openHint(id, level, operationId({ id, level })),
    // A list asked for before this one would come after it, without the hint.
    onMutate: () => queryClient.cancelQueries({ queryKey }),
    onSuccess: (list) => {
      asked.current = true
      queryClient.setQueryData(queryKey, list)
    },
  })
  const shown = data?.opened.length ?? 0
  const wanted = useRef(true)
  useEffect(() => {
    if (!data || !wanted.current) return
    wanted.current = false
    if (data.prepared > 0 && data.opened.length === 0) opening.mutate(1)
  }, [data, opening.mutate])
  // The button that was pressed may be gone: the hint takes the focus.
  // biome-ignore lint/correctness/useExhaustiveDependencies: when another hint is shown.
  useEffect(() => {
    if (asked.current) last.current?.focus({ preventScroll: true })
    asked.current = false
  }, [shown])

  // Also over hints read before the exam began.
  const exam = examIn(error) ?? examIn(opening.error)
  if (exam) return <HelpClosed exam={exam} />
  const lock = lockOf(opening.error) ?? (data ? undefined : lockOf(error))
  if (lock && !data) return <LockNote lock={lock} />
  if (error && !data)
    return (
      <div role="alert" className="flex flex-wrap items-center gap-x-3">
        <p>لم يصل التلميح.</p>
        <button type="button" className="app-quiet" onClick={() => refetch()}>
          حاول مرة ثانية
        </button>
      </div>
    )
  if (!data) return <p role="status">جارٍ التحميل…</p>
  if (data.prepared === 0) return <p>لا يوجد تلميح لهذا السؤال بعد.</p>

  return (
    <div data-hints className="ex-hints">
      {data.opened.map(({ level, text }) => (
        <div key={level} data-hint={level}>
          <h3
            ref={level === shown ? last : undefined}
            tabIndex={-1}
            className="app-strong outline-none"
          >
            {TITLES[level - 1]}
          </h3>
          <RichText text={text} fallback={original} />
        </div>
      ))}
      {lock && <LockNote lock={lock} />}
      {shown === data.prepared && (
        <p className="app-t14 app-soft">هذا آخر تلميح لهذا السؤال.</p>
      )}
      {!lock && shown < data.prepared && (
        <button
          type="button"
          className="app-key"
          aria-disabled={opening.isPending}
          aria-busy={opening.isPending}
          onClick={() => {
            if (!opening.isPending) opening.mutate(shown + 1)
          }}
        >
          {TITLES[shown]}
        </button>
      )}
      {opening.isError && !lock && (
        <p role="alert">{apiErrorMessage(opening.error)}</p>
      )}
    </div>
  )
}
