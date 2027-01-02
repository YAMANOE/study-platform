import { PrintedRegion } from "@/components/book/page-image"
import { PrintedTable } from "@/components/book/printed-table"
import { RichText } from "@/components/rich-text"
import type { BookElement } from "@/lib/api"
import { optionText, type Placed, type Reading } from "@/lib/library"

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
              <div className="min-w-0 flex-1">
                {element.text && (
                  <Printed
                    placed={{
                      element: { ...element, text: optionText(element) },
                      page,
                    }}
                  />
                )}
                <ShownWith id={element.id} reading={reading} />
              </div>
            </li>
          ))}
        </ul>
      )}
      <Drawings of={[...reading.tables(id), ...reading.figures(id)]} />
    </div>
  )
}

/** The tables and figures one printed line or option points at. */
export function ShownWith({
  id,
  reading,
  except = [],
}: {
  id: string
  reading: Reading
  /** What is in sight already. */
  except?: BookElement[]
}) {
  return (
    <Drawings
      of={reading
        .shownWith(id)
        .filter(({ element }) => !except.includes(element))}
    />
  )
}

/** A table as a table, to be read at the size of the text; a figure as is. */
function Drawings({ of }: { of: Placed[] }) {
  return of.map((placed) =>
    placed.element.type === "table" ? (
      <PrintedTable key={placed.element.id} placed={placed} />
    ) : (
      <PrintedRegion
        key={placed.element.id}
        page={placed.page}
        box={placed.element.bbox}
      />
    ),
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
