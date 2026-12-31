import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import { useEffect, useRef } from "react"

import { useLeaf } from "@/components/book/leaf-context"
import { PrintedRegion } from "@/components/book/page-image"
import { HelpClosed } from "@/components/exam/help-closed"
import { LockNote } from "@/components/locked"
import { RichText } from "@/components/rich-text"
import { getHints, openHint, type Solution, type SolutionStep } from "@/lib/api"
import { type Activity, spoken } from "@/lib/library"
import { examIn } from "@/lib/notices"
import { lockOf } from "@/lib/plan"
import { revealed } from "@/lib/practice"
import { useOperationId } from "@/lib/use-operation-id"
import { cn } from "@/lib/utils"
import { apiErrorMessage } from "@/lib/validation"

const HINTS = ["التلميح الأول", "التلميح الثاني"]

/**
 * What opens under a question: two hints at most, each only when asked for
 * (D93, D96), then its solution, blurred until it is asked for (D253). A hint's
 * words come from the server at that moment, which records it.
 */
export function QuestionPanel({
  unit,
  named = false,
}: {
  unit: Activity
  /** Says whose it is, where others stand beside the question. */
  named?: boolean
}) {
  const { reading, exam: running, asked, ask, tried } = useLeaf()
  const { id } = unit
  const queryClient = useQueryClient()
  const queryKey = ["hints", id]
  const { data, error, refetch } = useQuery({
    queryKey,
    queryFn: () => getHints(id),
  })
  const operationId = useOperationId()
  const opening = useMutation({
    mutationFn: (level: number) =>
      openHint(id, level, operationId({ id, level })),
    onSuccess: (list) => {
      pressed.current = true
      queryClient.setQueryData(queryKey, list)
    },
  })
  const hints = data?.opened ?? []
  const shown = revealed.use().has(id)

  // «تلميح» on the page asks for the first one too, when none was opened before.
  const wanted = useRef(asked?.id === id && asked.what === "hint")
  useEffect(() => {
    if (!data || !wanted.current) return
    wanted.current = false
    if (data.prepared > 0 && data.opened.length === 0) opening.mutate(1)
    else last.current?.focus({ preventScroll: true })
  }, [data, opening.mutate])

  // The key that was pressed may be gone: what came takes the focus.
  const pressed = useRef(false)
  const last = useRef<HTMLHeadingElement>(null)
  // biome-ignore lint/correctness/useExhaustiveDependencies: when another hint is shown.
  useEffect(() => {
    if (pressed.current) last.current?.focus({ preventScroll: true })
    pressed.current = false
  }, [hints.length])
  const words = useRef<HTMLDivElement>(null)
  const askedFor = asked?.id === id && asked.what === "solution"
  useEffect(() => {
    if (shown && askedFor) words.current?.focus({ preventScroll: true })
  }, [shown, askedFor])

  const placed = reading.get(id)
  const solution = placed?.element.solution
  if (!placed || !solution) return null
  const original = (
    <PrintedRegion page={placed.page} box={placed.element.bbox} />
  )
  // Also over hints read before the exam began.
  const exam = running ?? examIn(error) ?? examIn(opening.error)
  const lock = lockOf(opening.error) ?? (data ? undefined : lockOf(error))
  const next = data && hints.length < data.prepared ? hints.length : undefined

  return (
    <div data-panel="practice" className="bk-panel">
      {/* biome-ignore lint/a11y/useSemanticElements: a group of a page, not of a form. */}
      <div role="group" aria-label={spoken(unit.name)} className="bk-slip">
        {named && (
          <p className="app-t14 app-strong app-soft">{spoken(unit.short)}</p>
        )}
        {tried?.has(id) && (
          <p data-tried className="app-t14 app-strong text-correct">
            محاولتك محفوظة
          </p>
        )}
        {exam ? (
          <HelpClosed exam={exam} />
        ) : (
          <>
            {hints.map(({ level, text }) => (
              <div key={level} data-hint={level}>
                <h3
                  ref={level === hints.length ? last : undefined}
                  tabIndex={-1}
                  className="app-strong outline-none"
                >
                  {HINTS[level - 1]}
                </h3>
                <RichText text={text} fallback={original} />
              </div>
            ))}
            {data?.prepared === 0 && asked?.what === "hint" && (
              <p role="status">لا يوجد تلميح لهذا السؤال بعد.</p>
            )}
            {lock ? (
              <LockNote lock={lock} />
            ) : (
              error &&
              !data && (
                <div role="alert" className="flex flex-wrap items-center gap-2">
                  <p>لم يصل التلميح.</p>
                  <button
                    type="button"
                    onClick={() => refetch()}
                    className="app-key app-key-white"
                  >
                    حاول مرة ثانية
                  </button>
                </div>
              )
            )}
            {!shown && (
              <div className="bk-slip-keys">
                {next !== undefined && !lock && (
                  <button
                    type="button"
                    data-more
                    aria-disabled={opening.isPending}
                    onClick={() => {
                      if (!opening.isPending) opening.mutate(next + 1)
                    }}
                    className="app-key app-key-main app-key-low"
                  >
                    {HINTS[next]}
                  </button>
                )}
                <button
                  type="button"
                  data-show
                  onClick={() => ask(id, "solution")}
                  className="app-key app-key-white"
                >
                  إظهار الحل
                </button>
              </div>
            )}
            {opening.isError && !lock && (
              <p role="alert">{apiErrorMessage(opening.error)}</p>
            )}
            <div className="bk-solution">
              <div
                ref={words}
                tabIndex={-1}
                data-solution
                inert={!shown}
                aria-hidden={!shown}
                className="bk-words"
              >
                <Words solution={solution} original={original} />
              </div>
            </div>
          </>
        )}
      </div>
    </div>
  )
}

/**
 * The platform's own solution says that it is, and that the teacher's book has
 * not confirmed it yet (D256). A guide's words stand apart from ours (D98).
 */
function Words({
  solution,
  original,
}: {
  solution: Solution
  original: React.ReactNode
}) {
  const { source, source_reference, result, steps, platform_explanation } =
    solution
  const guide = source === "teacher_guide"
  return (
    <>
      <h3 className="app-strong">{guide ? "جواب دليل المعلّم" : "حلّ المنصة"}</h3>
      <p data-source className="app-t14 app-soft">
        {guide ? source_reference : "لم يُطابَق بعد مع كتاب المعلّم."}
      </p>
      {result && (
        <RichText
          text={result}
          fallback={original}
          className="mt-2 app-strong"
        />
      )}
      <Steps steps={steps} original={original} under={!!result} />
      {platform_explanation && (
        <>
          <h3 className="mt-4 app-strong">شرح المنصة</h3>
          <Steps steps={platform_explanation} original={original} />
        </>
      )}
    </>
  )
}

function Steps({
  steps,
  original,
  under = true,
}: {
  steps: SolutionStep[]
  original: React.ReactNode
  /** Whether something stands over them, which a line keeps apart. */
  under?: boolean
}) {
  if (steps.length === 0) return null
  return (
    <ol className={cn("bk-steps", !under && "mt-2")}>
      {steps.map(({ index, text, reason }) => (
        <li key={index} data-step-block>
          {reason && (
            <div data-reason>
              <RichText text={reason} fallback={original} />
            </div>
          )}
          <RichText text={text} fallback={original} className="app-strong" />
        </li>
      ))}
    </ol>
  )
}
