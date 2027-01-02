import { useState, useSyncExternalStore } from "react"

import { Icon } from "@/components/app/icon"
import { Card } from "@/components/app/page"
import { Sign } from "@/components/exam/icon"
import type { ExamKeeper } from "@/lib/exam"
// By its file: the tests put a double in the place of MathLab as a whole.
import { InkSurface } from "../mathlab/ink-surface"

const HEIGHT = 240

/**
 * The scribble beside a question (D132). It is on this page alone: nothing
 * reads it, marks it or saves it, and it is there again when he comes back to
 * the question.
 */
export function Draft({
  keeper,
  question,
  open,
}: {
  keeper: ExamKeeper
  question: string
  /** Where there is room for it from the start. */
  open: boolean
}) {
  useSyncExternalStore(keeper.watch, keeper.snapshot)
  const [shown, setShown] = useState(open)
  const strokes = keeper.drafts.get(question) ?? []
  const points = strokes.reduce((sum, one) => sum + one.points.length, 0)
  return (
    <Card className="xm-draft">
      <button
        type="button"
        className="app-act"
        aria-expanded={shown}
        onClick={() => setShown(!shown)}
      >
        <Sign name="draft" />
        مسوّدة السؤال
        <Icon name={shown ? "up" : "down"} className="xm-end" />
      </button>
      {shown && (
        <>
          <InkSurface
            label="مسوّدة السؤال"
            className="xm-ink"
            strokes={strokes}
            tool="pen"
            points={points}
            blocked={false}
            height={HEIGHT}
            onStroke={(stroke) => keeper.draft(question, [...strokes, stroke])}
          />
          <div className="xm-draft-end">
            <p className="app-soft">
              لك وحدك، ولا تُصحّح. تبقى حتى تغلق هذه الصفحة.
            </p>
            <button
              type="button"
              className="app-quiet"
              aria-disabled={strokes.length === 0}
              onClick={() => keeper.draft(question, [])}
            >
              امسح المسوّدة
            </button>
          </div>
        </>
      )}
    </Card>
  )
}
