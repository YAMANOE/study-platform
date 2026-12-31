import { ExamText } from "@/components/exam/question"
import type { ExamQuestion } from "@/lib/api"
import { LETTERS } from "@/lib/exam"
import { cn } from "@/lib/utils"

export type ChoiceLook = {
  /** The ring is drawn around its letter. */
  circled: boolean
  /** Shown once the answer is: the right one. */
  right?: boolean
  /** Beside it: «إجابتك», «الإجابة الصحيحة». */
  tag?: string
}

/** «ضع دائرة»: pressing a choice draws the ring around its letter. */
export function Choices({
  options,
  look,
  onChoose,
}: {
  options: ExamQuestion["options"]
  look: (id: string) => ChoiceLook
  /** Left out where nothing can be chosen any more. */
  onChoose?: (id: string) => void
}) {
  return (
    <fieldset aria-label="الخيارات" className="xm-choices">
      {options.map(({ id, text }, index) => {
        const { circled, right, tag } = look(id)
        return (
          <button
            key={id}
            type="button"
            data-option={id}
            data-right={right || undefined}
            aria-pressed={circled}
            aria-disabled={!onChoose || undefined}
            onClick={() => onChoose?.(id)}
            className={cn("xm-choice", right && "xm-right")}
          >
            <span className="xm-letter">
              <svg aria-hidden="true" viewBox="0 0 32 32">
                <path pathLength="1" d="M16 2a14 14 0 1 0 .01 0" />
              </svg>
              <b>{LETTERS[index]}</b>
            </span>
            <ExamText text={text} className="min-w-0" />
            {tag && <span className="xm-tag">{tag}</span>}
          </button>
        )
      })}
    </fieldset>
  )
}

/** Short facts, one topic each, with a rule between. */
export function Facts({
  rows,
  wide,
}: {
  rows: [name: React.ReactNode, text: React.ReactNode][]
  /** The name in a column of its own. */
  wide?: boolean
}) {
  return (
    <ul className={cn("xm-facts", wide && "xm-facts-wide")}>
      {rows.map(([name, text], index) => (
        <li key={index}>
          <h3 className="app-strong">{name}</h3>
          <p className="app-soft">{text}</p>
        </li>
      ))}
    </ul>
  )
}
