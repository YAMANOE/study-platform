import { useEffect, useRef, useState } from "react"

import { PageRegion, PrintedRegion } from "@/components/book/page-image"
import { Statement, Unsettled } from "@/components/book/printed"
import { Solutions } from "@/components/book/solution"
import { RichText } from "@/components/rich-text"
import { Button } from "@/components/ui/button"
import type { Box } from "@/lib/api"
import { elementKey, partName, type Reading, type Spot } from "@/lib/library"
import { cn } from "@/lib/utils"

type PanelProps = {
  spot: Spot
  reading: Reading
  onOpen: (id: string) => void
}

/** What opens under a spot, in its place on the page. */
export function Panel({
  id,
  subject,
  onClose,
  ...props
}: PanelProps & { id: string; subject: string; onClose: () => void }) {
  const { spot, reading } = props
  const heading = useRef<HTMLHeadingElement>(null)
  // The keyboard and the screen reader follow the student into the panel.
  useEffect(() => heading.current?.focus({ preventScroll: true }), [])
  const element = reading.get(spot.id)?.element

  return (
    // biome-ignore lint/a11y/noStaticElementInteractions: Escape closes it from anywhere inside; the close button does the same.
    <div
      id={id}
      data-panel={spot.kind}
      onKeyDown={(event) => event.key === "Escape" && onClose()}
      className="overflow-hidden rounded-button border-2 border-brand bg-surface"
    >
      <div className="flex items-center gap-3 bg-brand-tint py-1.5 ps-4 pe-1.5">
        <h2
          ref={heading}
          tabIndex={-1}
          className="min-w-0 flex-1 text-section outline-none"
        >
          {spot.kind === "part" && element ? (
            <RichText text={partName(element)} fallback={spot.name} />
          ) : (
            <span className={cn("rounded-chip px-2.5 py-1", subject)}>
              {spot.name}
            </span>
          )}
        </h2>
        <button
          type="button"
          aria-label="إغلاق"
          onClick={onClose}
          className="grid size-11 flex-none place-items-center rounded-full text-brand-link active:text-brand-pressed"
        >
          <Chevron className="rotate-180" />
        </button>
      </div>
      <div className="flex flex-col gap-4 p-3.5 lg:p-5">
        {spot.kind === "part" ? (
          <PartPanel {...props} />
        ) : (
          <PracticePanel {...props} />
        )}
      </div>
    </div>
  )
}

function PracticePanel({ spot, reading }: PanelProps) {
  const placed = reading.get(spot.id)
  if (!placed) return null
  const { hints } = placed.element
  return (
    <>
      <Statement id={spot.id} reading={reading} />
      <Solutions id={spot.id} reading={reading} />
      {hints && hints.length > 0 && (
        <Hints
          hints={hints}
          original={
            <PrintedRegion page={placed.page} box={placed.element.bbox} />
          }
        />
      )}
    </>
  )
}

/** Two at most (D96), each one only when asked for. */
function Hints({
  hints,
  original,
}: {
  hints: string[]
  original: React.ReactNode
}) {
  const [shown, setShown] = useState(0)
  const all = hints.slice(0, 2)
  const titles = ["التلميح", "التلميح الثاني والأخير"]
  return (
    <div className="flex flex-col rounded-task bg-brand-tint px-3.5 py-1">
      <div aria-live="polite">
        {all.slice(0, shown).map((hint, index) => (
          <div key={index} data-hint className="py-2">
            <h3 className="text-section text-brand-link">{titles[index]}</h3>
            <RichText text={hint} fallback={original} className="text-body" />
          </div>
        ))}
      </div>
      {shown < all.length && (
        <Button variant="quiet" onClick={() => setShown(shown + 1)}>
          {titles[shown]}
        </Button>
      )}
    </div>
  )
}

/** The figure enlarged, so its small parts can be told apart and tapped. */
function PartPanel({ spot, reading, onOpen }: PanelProps) {
  const placed = reading.get(spot.id)
  const figure = reading.get(placed?.element.parent_id ?? "")
  if (!placed || !figure) return null
  const { element, page } = placed
  const [x0, y0, x1, y1] = figure.element.bbox
  const share = (part: Box) => ({
    left: `${(100 * (part[0] - x0)) / (x1 - x0)}%`,
    top: `${(100 * (part[1] - y0)) / (y1 - y0)}%`,
    width: `${(100 * (part[2] - part[0])) / (x1 - x0)}%`,
    height: `${(100 * (part[3] - part[1])) / (y1 - y0)}%`,
  })
  const others = reading.childrenOf(figure.element.id, "figure_part")

  return (
    <>
      <PageRegion
        page={page}
        box={figure.element.bbox}
        alt="الرسمة من صفحة الكتاب"
        className="w-full max-w-120 self-center rounded-chip"
      >
        <span
          aria-hidden="true"
          className="absolute rounded-chip border-2 border-brand bg-brand/12"
          style={share(element.bbox)}
        />
      </PageRegion>
      <div>
        <h3 className="text-section text-brand-link">شو هاي؟</h3>
        {element.unresolved ? (
          <Unsettled />
        ) : (
          <RichText
            text={partName(element)}
            fallback={<PrintedRegion page={page} box={element.bbox} />}
            className="text-question"
          />
        )}
        {element.meaning ? (
          <RichText
            text={element.meaning}
            fallback={<PrintedRegion page={page} box={element.bbox} />}
            className="text-body"
          />
        ) : (
          <p className="text-body text-ink-secondary">
            لم يُجهَّز شرح هذا الجزء بعد.
          </p>
        )}
      </div>
      {others.length > 1 && (
        <ul aria-label="أجزاء الرسمة" className="flex flex-wrap gap-2">
          {others.map(({ element: part }) => (
            <li key={part.id}>
              <button
                type="button"
                data-part={elementKey(part.id)}
                aria-current={part.id === spot.id || undefined}
                onClick={() => onOpen(part.id)}
                className="min-h-11 min-w-11 rounded-task bg-brand-tint px-3.5 text-body text-brand-link aria-current:bg-brand aria-current:text-on-brand"
              >
                <RichText text={partName(part)} fallback="جزء من الرسمة" />
              </button>
            </li>
          ))}
        </ul>
      )}
    </>
  )
}

function Chevron({ className }: { className?: string }) {
  return (
    <svg
      aria-hidden="true"
      width="24"
      height="24"
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="2"
      strokeLinecap="round"
      strokeLinejoin="round"
      className={className}
    >
      <path d="M7 10l5 5 5-5" />
    </svg>
  )
}
