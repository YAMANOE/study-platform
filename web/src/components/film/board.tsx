import {
  memo,
  useEffect,
  useLayoutEffect,
  useMemo,
  useRef,
  useState,
} from "react"

import { PrintedRegion } from "@/components/book/page-image"
import { ShownWith, Unsettled } from "@/components/book/printed"
import { CutOut } from "@/components/explain/cut-out"
import { RichText } from "@/components/rich-text"
import type { Explanation, ExplanationStep } from "@/lib/api"
import type { Reading } from "@/lib/library"
import { currentStep, writtenShare } from "@/lib/practice"
import { cn } from "@/lib/utils"

const calm = () => matchMedia("(prefers-reduced-motion: reduce)").matches
/** Words and not only a formula: set smaller, and read from the right. */
const ARABIC = /\p{Script=Arabic}/u
const bare = (text: string) => text.replace(/[$\s]/g, "")

/**
 * The picture while nothing is recorded: the question from its page, and the
 * steps the book prints, written one after another at their times.
 */
export function WrittenBoard({
  id,
  name,
  explanation,
  position,
  reading,
}: {
  id: string
  name: string
  explanation: Explanation
  position: number
  reading: Reading
}) {
  const steps = explanation.steps ?? []
  const board = useRef<HTMLDivElement>(null)
  const [stillness] = useState(calm)
  const now = position > 0 ? currentStep(steps, position).index : 0

  const current = steps.find(({ index }) => index === now)
  /** How much of its time has passed, in twentieths. */
  const passed = current
    ? Math.round(
        (20 * (position - current.start_ms)) /
          (current.end_ms - current.start_ms),
      ) / 20
    : 0

  // The picture follows the pen: the line being written is whole in it. One that
  // is taller than the picture goes by as its time does.
  const follow = (behavior: ScrollBehavior) => {
    const node = board.current
    const row = node?.querySelector<HTMLElement>(`[data-step="${now}"]`)
    if (!node) return
    if (!row) {
      node.scrollTo({ top: 0, behavior: "instant" })
      return
    }
    const from = row.offsetTop
    const over = row.offsetHeight - node.clientHeight
    if (over > 0)
      node.scrollTo({
        top: from + Math.min(Math.max(passed, 0), 1) * over,
        behavior,
      })
    else if (from + over > node.scrollTop || from < node.scrollTop)
      node.scrollTo({ top: Math.max(0, from + over), behavior })
  }
  const latest = useRef(follow)
  latest.current = follow
  // biome-ignore lint/correctness/useExhaustiveDependencies: when the pen has gone on.
  useEffect(() => {
    latest.current(calm() ? "instant" : "smooth")
  }, [now, passed])
  // The question comes as a picture, the maths with its fonts, and a screen can
  // be turned: each moves the lines.
  useEffect(() => {
    const node = board.current
    if (!node) return
    const observer = new ResizeObserver(() => latest.current("instant"))
    observer.observe(node)
    if (node.firstElementChild) observer.observe(node.firstElementChild)
    return () => observer.disconnect()
  }, [])

  const several = (explanation.questions?.length ?? 0) > 1
  const ended = position >= (steps.at(-1)?.end_ms ?? 0)
  // It stays as it is while the steps are written sixty times a second.
  const question = useMemo(
    () => <CutOut id={id} name={name} reading={reading} />,
    [id, name, reading],
  )
  return (
    <div className="vf-board" data-board>
      {question}
      <div ref={board} className="vf-rows">
        <ol aria-label="سبورة الشرح">
          {steps.map((step, index) => {
            const { start_ms, question_id } = step
            const share = writtenShare(step, position)
            const branch = explanation.questions?.find(
              (one) => one.id === question_id,
            )
            const first = steps[index - 1]?.question_id !== question_id
            const last = steps[index + 1]?.question_id !== question_id
            const result = branch ? branch.result : explanation.result
            const begun = position > start_ms || (index === 0 && position > 0)
            return (
              <li
                key={step.id}
                data-step={step.index}
                data-begun={begun}
                data-written={share === 1}
                aria-current={!ended && now === step.index ? "step" : undefined}
                className={cn(
                  "vf-row",
                  begun && "vf-begun",
                  ARABIC.test(step.text) && "vf-words",
                )}
              >
                <div className="vf-why">
                  {several && first && branch?.number && (
                    <b className="app-strong block">السؤال {branch.number}</b>
                  )}
                  {step.reason && !step.unresolved && (
                    <div data-reason>
                      <RichText text={step.reason} fallback={null} />
                    </div>
                  )}
                </div>
                <div className="vf-maths">
                  <Writing share={share < 1 && stillness ? 0 : share}>
                    <Line step={step} reading={reading} />
                  </Writing>
                  {share === 1 && (
                    <div className="vf-paper empty:hidden">
                      <ShownWith id={step.id} reading={reading} />
                    </div>
                  )}
                  {share === 1 &&
                    last &&
                    result &&
                    !bare(step.text).endsWith(bare(result)) && (
                      <div data-result className="vf-result">
                        <b>الناتج</b>
                        <RichText
                          text={result}
                          fallback={
                            <StepPicture id={step.id} reading={reading} />
                          }
                        />
                      </div>
                    )}
                </div>
              </li>
            )
          })}
        </ol>
      </div>
    </div>
  )
}

const Line = memo(function Line({
  step,
  reading,
}: {
  step: ExplanationStep
  reading: Reading
}) {
  const picture = <StepPicture id={step.id} reading={reading} />
  if (!step.unresolved) return <RichText text={step.text} fallback={picture} />
  return (
    <>
      {picture}
      <Unsettled />
    </>
  )
})

/**
 * Shows a line up to where the pen is. A formula appears piece after piece as
 * KaTeX splits it, sign after sign, in the order it is read even over two lines;
 * a line of words comes up as a whole.
 */
function Writing({
  share,
  children,
}: {
  share: number
  children: React.ReactNode
}) {
  const line = useRef<HTMLDivElement>(null)
  const [words, setWords] = useState(true)
  useLayoutEffect(() => {
    const formula = line.current?.querySelector<HTMLElement>("[data-formula]")
    setWords(!formula)
    const pieces =
      formula?.querySelectorAll<HTMLElement>(
        ".katex-base > :not(.katex-strut)",
      ) ?? []
    // The last piece comes with the end: a line that looks whole is whole.
    const shown = Math.floor(share * pieces.length)
    for (const [index, piece] of pieces.entries())
      piece.style.visibility = index < shown ? "" : "hidden"
  }, [share])
  return (
    <div
      ref={line}
      className="min-w-0"
      // Pale until it is whole: «r = 6» of «r = 6 + x» reads like a full line.
      style={{ opacity: share === 1 ? undefined : words ? share / 2 : 0.5 }}
    >
      {children}
    </div>
  )
}

/** The step's own place on the page, when its text is not to be relied on. */
function StepPicture({ id, reading }: { id: string; reading: Reading }) {
  const placed = reading.get(id)
  return placed ? (
    <PrintedRegion page={placed.page} box={placed.element.bbox} />
  ) : (
    <Unsettled />
  )
}
