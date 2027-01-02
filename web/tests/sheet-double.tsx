// Stands in for MathLab in the book page's tests: it shows what it was given,
// and changes the student's work when a test asks it to.
import { useState } from "react"

import type { SolutionSheetProps } from "@/components/mathlab"

export function SolutionSheet({
  picture,
  drawings,
  notes,
  hints,
  compare,
  watermark,
  previous = [],
  onPrevious,
  onVideo,
  onClose,
  onCorrect,
  ...props
}: SolutionSheetProps) {
  const { draft, onChange, saveState, kind, place, backName, stopped } = props
  const [typed, setTyped] = useState(draft?.typed.join("\n") ?? "")
  const [said, setSaid] = useState("")
  return (
    <div className="ml-page" style={{ overflow: "auto" }}>
      <header>
        <button type="button" className="ex-out" onClick={onClose}>
          {backName}
        </button>
        <h2 tabIndex={-1}>
          MathLab، {kind}، {place}
        </h2>
      </header>
      <div>
        <div data-question>
          {picture}
          {drawings}
        </div>
        {notes}
        {hints}
        <textarea
          aria-label="double"
          data-double={JSON.stringify(props)}
          data-save={saveState}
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
        {previous.length > 0 && (
          <ul aria-label="أوراقك السابقة">
            {previous.map(({ id, name }) => (
              <li key={id}>
                <button type="button" onClick={() => onPrevious?.(id)}>
                  ورقة {name}
                </button>
              </li>
            ))}
          </ul>
        )}
        <button type="button" className="app-key" onClick={onVideo}>
          {stopped ? "ارجع إلى الشرح" : "فيديو الشرح"}
        </button>
        <button
          type="button"
          className="app-key"
          onClick={() =>
            onCorrect?.(new AbortController().signal).then(
              (came) => setSaid(JSON.stringify(came)),
              (error) => setSaid(error.code ?? String(error)),
            )
          }
        >
          صحّح حلّي
        </button>
        <output data-correction>{said}</output>
        {compare && (
          <button
            type="button"
            className="app-key"
            onClick={async () => {
              const closed = await compare.ask?.()
              if (closed) setSaid(closed)
              else if (compare.solution)
                setSaid(JSON.stringify(compare.solution))
              else compare.onPress?.()
            }}
          >
            {compare.name}
          </button>
        )}
        {watermark}
      </div>
    </div>
  )
}
