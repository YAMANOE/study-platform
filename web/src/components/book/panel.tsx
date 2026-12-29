import { useEffect, useRef } from "react"

import { Hints } from "@/components/book/hints"
import { PageRegion, PrintedRegion } from "@/components/book/page-image"
import { Statement, Unsettled } from "@/components/book/printed"
import { Solutions } from "@/components/book/solution"
import { HelpClosed } from "@/components/exam/help-closed"
import { RichText } from "@/components/rich-text"
import type { Box } from "@/lib/api"
import {
  elementKey,
  FIGURE_PARTS,
  partsOf,
  type Reading,
  type Spot,
  spoken,
} from "@/lib/library"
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
  const { spot } = props
  const heading = useRef<HTMLHeadingElement>(null)
  // The keyboard and the screen reader follow the student into the panel.
  useEffect(() => heading.current?.focus({ preventScroll: true }), [])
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
          <RichText
            text={spot.name}
            fallback={spoken(spot.name)}
            className={cn(
              spot.kind === "practice" && "w-fit rounded-chip px-2.5 py-1",
              spot.kind === "practice" && subject,
            )}
          />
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
        {spot.kind === "practice" ? (
          <PracticePanel {...props} />
        ) : (
          <FigurePanel {...props} />
        )}
      </div>
    </div>
  )
}

function PracticePanel({ spot, reading }: PanelProps) {
  const placed = reading.get(spot.id)
  if (!placed) return null
  const { help_closed } = placed.page
  if (help_closed)
    return (
      <>
        <Statement id={spot.id} reading={reading} />
        <HelpClosed exam={help_closed} />
      </>
    )
  return (
    <>
      <Statement id={spot.id} reading={reading} />
      <Hints
        key={spot.id}
        id={spot.id}
        original={
          <PrintedRegion page={placed.page} box={placed.element.bbox} />
        }
      />
      <Solutions id={spot.id} reading={reading} />
    </>
  )
}

/** A figure enlarged, with its parts by name; and what one of them is. */
function FigurePanel({ spot, reading, onOpen }: PanelProps) {
  const placed = reading.get(spot.id)
  const figure =
    spot.kind === "figure"
      ? placed
      : reading.get(placed?.element.parent_id ?? "")
  if (!placed || !figure) return null
  const { element, page } = placed
  const [x0, y0, x1, y1] = figure.element.bbox
  const share = (part: Box) => ({
    left: `${(100 * (part[0] - x0)) / (x1 - x0)}%`,
    top: `${(100 * (part[1] - y0)) / (y1 - y0)}%`,
    width: `${(100 * (part[2] - part[0])) / (x1 - x0)}%`,
    height: `${(100 * (part[3] - part[1])) / (y1 - y0)}%`,
  })
  const parts = partsOf(reading, figure.element.id)
  const part = parts.find(({ element: one }) => one.id === spot.id)

  return (
    <>
      <PageRegion
        page={page}
        box={figure.element.bbox}
        alt="الرسمة من صفحة الكتاب"
        className="w-full max-w-120 self-center rounded-chip"
      >
        {part && (
          <span
            aria-hidden="true"
            className="absolute rounded-chip border-2 border-brand bg-brand/12"
            style={share(element.bbox)}
          />
        )}
      </PageRegion>
      {part ? (
        <div>
          <h3 className="text-section text-brand-link">شو هاي؟</h3>
          {element.unresolved ? (
            <Unsettled />
          ) : (
            <RichText
              text={part.name}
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
      ) : (
        <p className="text-body">اختر جزءًا باسمه لتراه على الرسمة.</p>
      )}
      {parts.length > 1 && (
        <ul aria-label={FIGURE_PARTS} className="flex flex-wrap gap-2">
          {parts.map(({ element: { id }, name }) => (
            <li key={id}>
              <button
                type="button"
                data-part={elementKey(id)}
                aria-current={id === spot.id || undefined}
                onClick={() => onOpen(id)}
                className="min-h-11 min-w-11 rounded-task bg-brand-tint px-3.5 text-body text-brand-link aria-current:bg-brand aria-current:text-on-brand"
              >
                <RichText text={name} fallback="جزء من الرسمة" />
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
