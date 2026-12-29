import type { Box } from "@/lib/api"
import { type Spot, spoken } from "@/lib/library"
import { cn } from "@/lib/utils"

/** The tappable places over one region of a page. `within` is that region. */
export function Spots({
  spots,
  within,
  openId,
  panelId,
  onOpen,
}: {
  spots: Spot[]
  within: Box
  openId?: string
  panelId: string
  onOpen: (id: string) => void
}) {
  return (
    <div data-spots className="absolute inset-0">
      {spots.map((spot) => (
        <SpotButton
          key={spot.id}
          spot={spot}
          within={within}
          open={spot.id === openId}
          panelId={panelId}
          onOpen={onOpen}
        />
      ))}
    </div>
  )
}

function SpotButton({
  spot,
  within: [left, top, right, bottom],
  open,
  panelId,
  onOpen,
}: {
  spot: Spot
  within: Box
  open: boolean
  panelId: string
  onOpen: (id: string) => void
}) {
  const { box, kind } = spot
  const x0 = Math.max(box[0], left)
  const y0 = Math.max(box[1], top)
  const x1 = Math.min(box[2], right)
  const y1 = Math.min(box[3], bottom)
  const percent = (part: number, whole: number) => `${(100 * part) / whole}%`
  const area = (box[2] - box[0]) * (box[3] - box[1])

  return (
    <div
      data-spot-box={spot.id}
      data-kind={kind}
      className="group pointer-events-none absolute"
      style={{
        left: percent(x0 - left, right - left),
        top: percent(y0 - top, bottom - top),
        width: percent(x1 - x0, right - left),
        height: percent(y1 - y0, bottom - top),
        // The small ones stay above the large ones they sit in.
        zIndex: Math.round(100 * (1 - area)),
      }}
    >
      {/* The tint keeps a few pixels away from the print it surrounds. */}
      <span
        aria-hidden="true"
        className={cn(
          "absolute -inset-x-1 -inset-y-0.75 rounded-chip border transition-colors group-has-hover:bg-brand/12",
          kind === "part"
            ? "border-dashed border-brand/35"
            : "border-brand/25 bg-brand/5",
          open && "border-2 border-solid border-brand bg-brand/12",
        )}
      />
      <button
        type="button"
        id={`spot-${spot.id}`}
        data-spot={spot.id}
        aria-label={spoken(spot.name)}
        aria-expanded={open}
        aria-controls={open ? panelId : undefined}
        onClick={(event) =>
          // `detail` is 0 for the keyboard, which means this very spot.
          onOpen(event.detail ? nearest(event, spot.id) : spot.id)
        }
        // At least 44px each way, after rounding, however small the print is.
        className="pointer-events-auto absolute inset-x-[min(0px,(100%-45px)/2)] inset-y-[min(0px,(100%-45px)/2)] rounded-chip"
      />
      {kind !== "part" && (
        <svg
          aria-hidden="true"
          width="16"
          height="16"
          viewBox="0 0 16 16"
          fill="none"
          stroke="currentColor"
          strokeWidth="2"
          strokeLinecap="round"
          strokeLinejoin="round"
          className={cn(
            "absolute rounded-full bg-brand-tint text-brand-link",
            spot.marker === "left" ? "start-full ms-1.5" : "end-full me-1.5",
            spot.marker === "low"
              ? "bottom-0"
              : "top-[min(50%,12px)] -translate-y-1/2",
            open && "rotate-180 bg-brand text-on-brand",
          )}
        >
          <path d="M5 7l3 3 3-3" />
        </svg>
      )}
    </div>
  )
}

/**
 * On a small page the 44px areas overlap. The tap goes to the print under the
 * finger, or else to the closest one.
 */
function nearest(
  { clientX: x, clientY: y, currentTarget }: React.MouseEvent<HTMLElement>,
  fallback: string,
) {
  const layer = currentTarget.closest("[data-spots]")
  let best = { id: fallback, distance: Number.POSITIVE_INFINITY, area: 0 }
  for (const node of layer?.querySelectorAll<HTMLElement>("[data-spot-box]") ??
    []) {
    const box = node.getBoundingClientRect()
    const distance = Math.hypot(
      Math.max(box.left - x, 0, x - box.right),
      Math.max(box.top - y, 0, y - box.bottom),
    )
    const area = box.width * box.height
    if (
      distance < best.distance ||
      (distance === best.distance && area < best.area)
    )
      best = { id: node.dataset.spotBox ?? fallback, distance, area }
  }
  return best.id
}
