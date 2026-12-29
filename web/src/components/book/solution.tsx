import { useRef, useState } from "react"

import { PrintedRegion } from "@/components/book/page-image"
import { RichText } from "@/components/rich-text"
import { StepBlock } from "@/components/step-block"
import { Button } from "@/components/ui/button"
import type { Solution, SolutionStep } from "@/lib/api"
import type { Placed, Reading } from "@/lib/library"
import { solutionsShown } from "@/lib/practice"
import { cn } from "@/lib/utils"

/**
 * The solution under its question, blurred until it is asked for (D253), and
 * under it a button for all the branches of the question together (D18).
 */
export function Solutions({ id, reading }: { id: string; reading: Reading }) {
  const [all, setAll] = useState(false)
  const placed = reading.get(id)
  if (!placed) return null
  const branches = reading
    .childrenOf(placed.element.parent_id ?? "", "question")
    .filter(({ element }) => element.id !== id && element.solution)

  return (
    <>
      {placed.element.solution ? (
        <HiddenSolution solution={placed.element.solution} placed={placed} />
      ) : (
        <p className="text-body text-ink-secondary">
          لم يُجهَّز حلّ هذا السؤال بعد.
        </p>
      )}
      {branches.length > 0 &&
        (all ? (
          branches.map((branch) => (
            <section key={branch.element.id} data-branch>
              <h3 className="pb-1 text-section">
                السؤال {branch.element.number}
              </h3>
              {branch.element.solution && (
                <Lines solution={branch.element.solution} placed={branch} />
              )}
            </section>
          ))
        ) : (
          <Button
            variant="quiet"
            onClick={() => {
              setAll(true)
              solutionsShown(branches.map(({ element }) => element.id))
            }}
          >
            إظهار حلول كل الفروع
          </Button>
        ))}
    </>
  )
}

function HiddenSolution({
  solution,
  placed,
}: {
  solution: Solution
  placed: Placed
}) {
  const [shown, setShown] = useState(false)
  const box = useRef<HTMLDivElement>(null)
  return (
    <div className="relative rounded-task border border-border">
      <div
        ref={box}
        tabIndex={-1}
        data-solution
        inert={!shown}
        aria-hidden={!shown}
        className={cn(
          "min-h-36 overflow-hidden rounded-task p-3.5 outline-none",
          !shown && "select-none blur-solution",
        )}
      >
        <Lines solution={solution} placed={placed} />
      </div>
      {!shown && (
        <div className="absolute inset-0 grid place-items-center">
          <button
            type="button"
            onClick={() => {
              setShown(true)
              solutionsShown([placed.element.id])
              requestAnimationFrame(() => box.current?.focus())
            }}
            className="min-h-12 rounded-button border border-brand bg-surface px-5 text-section text-brand-link active:text-brand-pressed"
          >
            إظهار الحل
          </button>
        </div>
      )}
    </div>
  )
}

/** The guide's words as they are, and the platform's apart from them (D98). */
function Lines({ solution, placed }: { solution: Solution; placed: Placed }) {
  const guide = solution.source === "teacher_guide"
  const original = (
    <PrintedRegion page={placed.page} box={placed.element.bbox} />
  )
  return (
    <div className="flex flex-col gap-2">
      <h3 className="text-section">
        {guide ? "جواب دليل المعلّم" : "شرح المنصة"}
      </h3>
      {solution.source_reference && (
        <p className="text-meta text-ink-secondary">
          {solution.source_reference}
        </p>
      )}
      {solution.result && (
        <RichText
          text={solution.result}
          fallback={original}
          className="text-question"
        />
      )}
      <Steps steps={solution.steps} original={original} />
      {solution.platform_explanation && (
        <>
          <h3 className="text-section">شرح المنصة</h3>
          <Steps steps={solution.platform_explanation} original={original} />
        </>
      )}
    </div>
  )
}

function Steps({
  steps,
  original,
}: {
  steps: SolutionStep[]
  original: React.ReactNode
}) {
  if (steps.length === 0) return null
  return (
    <div className="flex flex-col gap-4 py-1">
      {steps.map(({ index, text, reason }) => (
        <StepBlock key={index} reason={reason} fallback={original}>
          <RichText text={text} fallback={original} className="text-question" />
        </StepBlock>
      ))}
    </div>
  )
}
