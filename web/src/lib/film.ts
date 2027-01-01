import type { Explanation, ExplanationStep } from "@/lib/api"
import { spoken } from "@/lib/library"

/**
 * What a stop of the explanation does (D269). «offer»: the picture dims and
 * offers MathLab beside going on. «jump»: MathLab opens at once. The owner has
 * not said which, so this one word is the whole of the choice.
 */
export const ON_PAUSE: "offer" | "jump" = "offer"

export const SPEEDS = [1, 1.25, 1.5, 0.75]

/** «0:25». */
export function clockTime(ms: number) {
  const seconds = Math.floor(ms / 1000)
  return `${Math.floor(seconds / 60)}:${String(seconds % 60).padStart(2, "0")}`
}

/** «الخطوة 2: مشتقة $\ln g(x)$», or its number alone where the book gives no reason. */
export const stepName = ({ index, reason, unresolved }: ExplanationStep) =>
  `الخطوة ${index}${reason && !unresolved ? `: ${reason}` : ""}`

export const spokenStep = (step: ExplanationStep) => spoken(stepName(step))

/** What the step says, in words: shown with «النص» while nothing is recorded. */
export const captionOf = ({ reason, text, unresolved }: ExplanationStep) =>
  unresolved ? null : [reason, text].filter(Boolean).join(": ")

export const stepsInWords = (count: number) =>
  count === 1
    ? "خطوة واحدة"
    : count === 2
      ? "خطوتان"
      : `${count} ${count % 100 >= 3 && count % 100 <= 10 ? "خطوات" : "خطوة"}`

/** Whether there is anything to play: a recording, or steps to write. */
export const isFilm = ({ steps, duration_ms }: Explanation) =>
  !!steps?.length && !!duration_ms
