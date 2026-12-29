import { PrintedRegion } from "@/components/book/page-image"
import { RichText } from "@/components/rich-text"
import type { Placed, Reading } from "@/lib/library"

/** The question whole: the text it shares, its own words, and its figures. */
export function Statement({ id, reading }: { id: string; reading: Reading }) {
  const statement = reading.statement(id)
  const options = reading.childrenOf(id, "option")
  if (statement.length === 0) return null
  return (
    <div data-statement className="flex flex-col gap-2 text-question">
      {statement.map((placed) => (
        <Printed key={placed.element.id} placed={placed} />
      ))}
      {options.length > 0 && (
        <ul data-options className="flex flex-col gap-2">
          {options.map(({ element, page }) => (
            <li key={element.id} className="flex items-center gap-3">
              <span className="grid size-8 flex-none place-items-center rounded-chip bg-brand-tint text-section text-brand-link">
                {element.label}
              </span>
              <div className="min-w-0">
                <Printed placed={{ element, page }} />
              </div>
            </li>
          ))}
        </ul>
      )}
      {reading.figures(id).map(({ element, page }) => (
        <PrintedRegion key={element.id} page={page} box={element.bbox} />
      ))}
    </div>
  )
}

/** An element's text, or its picture when the text is not to be relied on. */
export function Printed({ placed: { element, page } }: { placed: Placed }) {
  const picture = <PrintedRegion page={page} box={element.bbox} />
  if (element.unresolved) {
    return (
      <div className="flex flex-col gap-1">
        {picture}
        <Unsettled />
      </div>
    )
  }
  return <RichText text={element.text ?? ""} fallback={picture} />
}

export function Unsettled() {
  return (
    <p data-unsettled className="text-meta text-ink-secondary">
      لم تتأكّد قراءة هذا الجزء بعد. اعتمد على صورته من الكتاب.
    </p>
  )
}
