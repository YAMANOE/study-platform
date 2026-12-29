import { type Activity, type Band, bandAbove, bandBelow } from "@/lib/library"

/** The finger's 44px (DESIGN.md, fixed rule 4). */
const HEIGHT = 44
const BETWEEN = 4
/** The number, the video and MathLab: icons alone, and with their names. */
const ICONS = { number: 28, video: 44, sheet: 44 }
const NAMED = { number: 28, video: 118, sheet: 96 }
/** A question stays this tall for the finger between two rows of buttons. */
const LEAST_ROW = 24

type Sizes = typeof ICONS
type Placed = { activity: Activity; left: number; top: number; sizes: Sizes }

/** The buttons in one blank band, and the room to add when it is too thin. */
export type Strip = { band: Band; gap: number; pairs: Placed[] }

/**
 * Puts the two buttons of every activity in the blank paper beside it: under a
 * question, above an example (D253). Where the paper is too thin the page
 * opens by what is missing, so no button ever covers print or another button.
 */
export function layStrips(
  activities: Activity[],
  bands: Band[],
  width: number,
  height: number,
): Strip[] {
  const groups = new Map<Band, Activity[]>()
  for (const one of activities) {
    const band =
      one.kind === "example"
        ? bandAbove(bands, one.box[1])
        : bandBelow(bands, one.box[3])
    groups.set(band, [...(groups.get(band) ?? []), one])
  }

  const full = (sizes: Sizes, { number }: Activity) =>
    (number ? sizes.number : 0) + sizes.video + sizes.sheet
  const fits = (line: Activity[], sizes: Sizes) =>
    line.reduce((sum, one) => sum + full(sizes, one) + BETWEEN, BETWEEN) <=
    width
  // One look for the whole page: names wherever all of them have room.
  const named = [...groups.values()].every((group) =>
    fits(
      group.filter(({ kind }) => kind === "practice"),
      NAMED,
    ),
  )

  return [...groups].map(([band, group]) => {
    const questions = group.filter(({ kind }) => kind === "practice")
    const examples = group.filter(({ kind }) => kind === "example")
    const sizes = named ? NAMED : ICONS
    const lines: Activity[][] = []
    for (const one of questions) {
      const line = lines.at(-1)
      if (line && fits([...line, one], sizes)) line.push(one)
      else lines.push([one])
    }

    const blank = (band.bottom - band.top) * height
    const row = Math.min(
      ...questions.map(({ box }) => (box[3] - box[1]) * height),
      LEAST_ROW,
    )
    const spare = LEAST_ROW - row
    const need = (lines.length + examples.length) * HEIGHT + spare
    const gap = Math.max(need - blank, 0)
    // Measured from the cut, which is in the middle of the band.
    const under = -blank / 2 + spare / 2
    const above = gap + blank / 2 - examples.length * HEIGHT - spare / 2

    return {
      band,
      gap,
      pairs: [
        ...lines.flatMap((line, index) =>
          spread(line, (one) => full(sizes, one), width).map((place) => ({
            ...place,
            sizes,
            top: under + index * HEIGHT,
          })),
        ),
        ...examples.map((activity, index) => ({
          activity,
          sizes: NAMED,
          left: Math.max(
            activity.box[2] * width - full(NAMED, activity),
            BETWEEN,
          ),
          top: above + index * HEIGHT,
        })),
      ],
    }
  })
}

/** Each pair where its question starts, moved only to clear its neighbours. */
function spread(
  line: Activity[],
  size: (one: Activity) => number,
  width: number,
) {
  const places = line.map((activity) => {
    const [x0, , x1] = activity.box
    const left = activity.rtl ? x1 * width - size(activity) : x0 * width
    return { activity, left }
  })
  // Lines that start together keep the order of reading, from the right.
  const order = [...places].sort((a, b) =>
    a.activity.rtl && b.activity.rtl
      ? a.activity.box[2] - b.activity.box[2] ||
        line.indexOf(b.activity) - line.indexOf(a.activity)
      : a.left - b.left,
  )
  let from = BETWEEN
  for (const place of order) {
    place.left = Math.max(place.left, from)
    from = place.left + size(place.activity) + BETWEEN
  }
  let to = width - BETWEEN
  for (const place of order.reverse()) {
    place.left = Math.min(place.left, to - size(place.activity))
    to = place.left - BETWEEN
  }
  return places
}

export function ActivityButtons({
  strip,
  onVideo,
  onSheet,
}: {
  strip: Strip
  onVideo: (id: string) => void
  onSheet: (id: string) => void
}) {
  return (
    <div data-strip className="relative z-1" style={{ height: strip.gap }}>
      {strip.pairs.map(({ activity, left, top, sizes }) => {
        const { id, name, number, kind } = activity
        const named = sizes === NAMED
        return (
          <div
            key={id}
            data-pair={id}
            data-kind={kind}
            className="absolute flex items-center"
            style={{ left, top, height: HEIGHT }}
          >
            {/* What is seen is lower than what answers the finger. */}
            <span
              aria-hidden="true"
              data-chip
              className="absolute inset-x-0.5 inset-y-1.5 rounded-chip border border-brand-line bg-surface"
            />
            {number && (
              <span
                aria-hidden="true"
                className="relative ps-2 text-meta font-bold"
                style={{ width: sizes.number }}
              >
                <bdi>{number}</bdi>
              </span>
            )}
            <PairButton
              kind="video"
              named={named}
              width={sizes.video}
              of={name}
              onClick={() => onVideo(id)}
            />
            <PairButton
              kind="sheet"
              named={named}
              width={sizes.sheet}
              of={name}
              onClick={() => onSheet(id)}
            />
          </div>
        )
      })}
    </div>
  )
}

const BUTTONS = {
  video: { label: "فيديو الشرح", icon: "M4 5h16v14H4zM10 9v6l5-3z" },
  sheet: {
    label: "MathLab",
    icon: "M12 5H5v14h14v-7M10 14l1-3.500L18.500 3l2.500 2.500-7.500 7.500z",
  },
}

function PairButton({
  kind,
  named,
  width,
  of,
  onClick,
}: {
  kind: keyof typeof BUTTONS
  named: boolean
  width: number
  of: string
  onClick: () => void
}) {
  const { label, icon } = BUTTONS[kind]
  return (
    <button
      type="button"
      data-open={kind}
      aria-label={`${label}، ${of}`}
      title={label}
      onClick={onClick}
      style={{ width }}
      className="relative flex h-full flex-none items-center justify-center gap-1 rounded-chip text-meta font-bold whitespace-nowrap text-brand-link hover:text-brand-hover active:text-brand-pressed"
    >
      <svg
        aria-hidden="true"
        width="20"
        height="20"
        viewBox="0 0 24 24"
        fill="none"
        stroke="currentColor"
        strokeWidth="2"
        strokeLinecap="round"
        strokeLinejoin="round"
        className="flex-none"
      >
        <path d={icon} />
      </svg>
      {named && label}
    </button>
  )
}
