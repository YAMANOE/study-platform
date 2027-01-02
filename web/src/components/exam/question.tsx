import type * as React from "react"

import { RichText } from "@/components/rich-text"
import type { ExamQuestion } from "@/lib/api"
import { withUnits } from "@/lib/exam"
import { cn } from "@/lib/utils"

const UNREADABLE = "تعذّر عرض هذه المعادلة."

/** Words with maths, where there is no printed page to fall back on. */
export function ExamText({
  text,
  className,
}: {
  text: string
  className?: string
}) {
  return (
    <RichText
      text={withUnits(text)}
      fallback={<span className="text-warning">{UNREADABLE}</span>}
      className={className}
    />
  )
}

/**
 * The drawing of a question, fixed (D20). As an image it can neither run
 * anything nor fetch anything, and it comes and goes with the paper.
 */
export function ExamFigure({
  figure,
  className = "mx-auto w-90 max-w-full",
}: Pick<ExamQuestion, "figure"> & { className?: string }) {
  if (!figure) return null
  return (
    <img
      data-exam-figure
      src={`data:image/svg+xml;charset=utf-8,${encodeURIComponent(figure.svg)}`}
      alt={figure.description ?? "رسم السؤال"}
      draggable={false}
      className={cn("select-none", className)}
    />
  )
}

/** The answer button of DESIGN.md, in its four states. */
export function OptionButton({
  letter,
  text,
  state,
  className,
  ...props
}: {
  letter: string
  text: string
  state: "idle" | "selected" | "correct" | "wrong"
} & Omit<React.ComponentProps<"button">, "children">) {
  const word = { correct: "الإجابة الصحيحة", wrong: "إجابتك" }[state as string]
  return (
    <button
      type="button"
      data-state={state}
      className={cn(
        "answer-button flex min-h-15 w-full items-center gap-3 rounded-answer px-3.5 py-2.5 text-start text-ink aria-disabled:cursor-default",
        {
          idle: "[--edge:var(--color-brand-line)] bg-surface",
          selected: "[--edge:var(--color-brand)] bg-brand-tint",
          correct: "[--edge:var(--color-correct)] bg-correct-tint",
          wrong: "[--edge:var(--color-wrong)] bg-wrong-tint",
        }[state],
        className,
      )}
      {...props}
    >
      <span
        className={cn(
          "grid size-8 flex-none place-items-center rounded-chip text-section font-bold",
          {
            idle: "bg-brand-tint text-brand-link",
            selected: "bg-brand text-on-brand",
            correct: "bg-correct text-on-brand",
            wrong: "bg-wrong text-on-brand",
          }[state],
        )}
      >
        {letter}
      </span>
      {word && (
        <span
          className={cn(
            "flex flex-none items-center gap-1.5 text-meta font-bold",
            state === "correct" ? "text-correct" : "text-wrong",
          )}
        >
          <Verdict right={state === "correct"} />
          {word}
        </span>
      )}
      {/* A formula alone stands on the left; words begin beside the letter. */}
      <ExamText
        text={text}
        className="min-w-0 flex-1 text-question font-semibold"
      />
    </button>
  )
}

export function Verdict({ right }: { right: boolean }) {
  return (
    <svg
      aria-hidden="true"
      width="22"
      height="22"
      viewBox="0 0 22 22"
      fill="none"
      strokeWidth="2.2"
      strokeLinecap="round"
      strokeLinejoin="round"
      className="flex-none stroke-on-brand"
    >
      <circle
        cx="11"
        cy="11"
        r="11"
        className={cn("stroke-none", right ? "fill-correct" : "fill-wrong")}
      />
      <path
        d={
          right
            ? "M6.500 11.400l3 3 6-6.300"
            : "M7.500 7.500l7 7M14.500 7.500l-7 7"
        }
      />
    </svg>
  )
}

export function UnreviewedNote() {
  return (
    <p
      role="note"
      className="rounded-chip bg-info-tint px-3 py-1.5 text-meta text-info"
    >
      لم يراجع معلّم هذا المحتوى بعد.
    </p>
  )
}
