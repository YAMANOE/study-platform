// Stands in for MathLab in the book page's tests: it shows what it was given,
// and changes the student's work when a test asks it to.
import { useState } from "react"

import type { SolutionSheetProps } from "@/components/mathlab"

export function SolutionSheet({
  picture,
  notes,
  hints,
  compare,
  ...props
}: SolutionSheetProps) {
  const { draft, onChange, saveState } = props
  const [typed, setTyped] = useState(draft?.typed.join("\n") ?? "")
  return (
    <>
      {picture}
      <section className="ex-slot">
        {notes}
        {hints}
      </section>
      <div
        data-double={JSON.stringify(props)}
        data-save={saveState}
        className="ex-board"
      >
        <textarea
          aria-label="double"
          value={typed}
          onChange={({ target: { value } }) => {
            setTyped(value)
            onChange({
              revision: draft?.revision ?? 0,
              strokes: draft?.strokes ?? [],
              typed: value.split("\n"),
            })
          }}
        />
      </div>
      <div className="ex-main">
        {compare && (
          <button type="button" className="app-key" onClick={compare.onPress}>
            {compare.name}
          </button>
        )}
      </div>
    </>
  )
}
