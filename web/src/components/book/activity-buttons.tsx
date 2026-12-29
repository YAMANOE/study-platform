import { StripPaper } from "@/components/book/strip-paper"
import {
  type Activity,
  type Band,
  FIGURE_PARTS,
  placeOf,
  type Split,
  spoken,
} from "@/lib/library"

/** The finger's 44px (DESIGN.md, fixed rule 4). */
const HEIGHT = 44
const BETWEEN = 4
/** The number, the video and MathLab: icons alone, and with their names. */
const ICONS = { number: 28, video: 44, sheet: 44 }
const NAMED = { number: 28, video: 118, sheet: 96 }
/** The one button under a crowded figure. */
const PARTS_WIDTH = 128
/** A question stays this tall for the finger between two rows of buttons. */
const LEAST_ROW = 24

type Sizes = typeof ICONS
type Placed = { activity: Activity; left: number; top: number; sizes: Sizes }

/** Where the page opens, by how much, and the buttons in the opening. */
export type Strip = { cut: number; gap: number; pairs: Placed[] }

/** A column of the page: the whole width, or one side of a split. */
export type Column = { left: number; right: number; strips: Strip[] }

export type Layout = {
  strips: Strip[]
  splits: (Band & { columns: Column[] })[]
}

const full = (sizes: Sizes, { number, kind }: Activity) =>
  kind === "figure"
    ? PARTS_WIDTH
    : (number ? sizes.number : 0) + sizes.video + sizes.sheet
const fits = (line: Activity[], sizes: Sizes, width: number) =>
  line.reduce((sum, one) => sum + full(sizes, one) + BETWEEN, BETWEEN) <= width

/**
 * Opens the page beside every activity for its two buttons: under a question,
 * above an example (D253). They stand on nothing but the white of the opening,
 * so they cover neither print nor a frame that no element records.
 */
export function layPage(
  activities: Activity[],
  bands: Band[],
  splits: Split[],
  width: number,
  height: number,
): Layout {
  const split = new Set(
    splits.flatMap(({ columns }) => columns.flatMap(({ ids }) => [...ids])),
  )
  const page = {
    left: 0,
    right: 1,
    openings: openings(
      activities.filter(({ id }) => !split.has(id)),
      bands,
    ),
  }
  const parts = splits.map(({ top, bottom, columns }) => ({
    top,
    bottom,
    columns: columns.map(({ left, right, bands: own, ids }) => ({
      left,
      right,
      openings: openings(
        activities.filter(({ id }) => ids.has(id)),
        own,
        { top, bottom },
      ),
    })),
  }))
  // One look for the whole page: names wherever all of them have room.
  const named = [page, ...parts.flatMap(({ columns }) => columns)].every(
    ({ left, right, openings }) =>
      openings.every(({ questions }) =>
        fits(questions, NAMED, (right - left) * width),
      ),
  )
  const lay = ({ left, right, openings }: typeof page): Column => ({
    left,
    right,
    strips: openings.map((one) =>
      strip(one, named ? NAMED : ICONS, { left, right }, width, height),
    ),
  })
  return {
    strips: lay(page).strips,
    splits: parts.map(({ columns, ...part }) => ({
      ...part,
      columns: columns.map(lay),
    })),
  }
}

type Opening = {
  cut: number
  band: Band
  questions: Activity[]
  examples: Activity[]
}

/** The activities that share an opening, from the top. */
function openings(activities: Activity[], bands: Band[], within?: Band) {
  const found = new Map<number, Opening>()
  for (const one of activities) {
    const { band, cut: at } = placeOf(one, bands)
    const cut = within ? Math.min(Math.max(at, within.top), within.bottom) : at
    const opening = found.get(cut) ?? { cut, band, questions: [], examples: [] }
    opening[one.kind === "example" ? "examples" : "questions"].push(one)
    found.set(cut, opening)
  }
  return [...found.values()].sort((a, b) => a.cut - b.cut)
}

function strip(
  { cut, band, questions, examples }: Opening,
  sizes: Sizes,
  column: { left: number; right: number },
  width: number,
  height: number,
): Strip {
  const room = (column.right - column.left) * width
  const beside = ({ box: [x0, , x1] }: Activity) => ({
    start: (x0 - column.left) * width,
    end: (x1 - column.left) * width,
  })
  const lines = rowsOf(questions, sizes, room)
  const row = Math.min(
    LEAST_ROW,
    ...questions.map(({ box }) => (box[3] - box[1]) * height),
  )
  const blank = (band.bottom - band.top) * height
  const spare = Math.max(LEAST_ROW - row - blank, 0)

  return {
    cut,
    gap: spare + (lines.length + examples.length) * HEIGHT,
    pairs: [
      ...lines.flatMap((line, index) =>
        spread(line, (one) => full(sizes, one), beside, room).map((place) => ({
          ...place,
          sizes,
          top: spare + index * HEIGHT,
        })),
      ),
      ...examples.map((activity, index) => {
        const own = fits([activity], NAMED, room) ? NAMED : ICONS
        return {
          activity,
          sizes: own,
          left: Math.max(beside(activity).end - full(own, activity), BETWEEN),
          top: spare + (lines.length + index) * HEIGHT,
        }
      }),
    ],
  }
}

/** As few rows as they fit in, and rows of like length: two and two of four. */
function rowsOf(questions: Activity[], sizes: Sizes, room: number) {
  const count = questions.length
  if (count === 0) return []
  const rows = (each: number) =>
    Array.from({ length: Math.ceil(count / each) }, (_, row) =>
      questions.slice(row * each, (row + 1) * each),
    )
  const fit = (each: number) =>
    rows(each).every((row) => fits(row, sizes, room))
  let most = count
  while (most > 1 && !fit(most)) most--
  const alike = Math.ceil(count / Math.ceil(count / most))
  return rows(fit(alike) ? alike : most)
}

/** Each pair where its question starts, moved only to clear its neighbours. */
function spread(
  line: Activity[],
  size: (one: Activity) => number,
  beside: (one: Activity) => { start: number; end: number },
  width: number,
) {
  const places = line.map((activity) => {
    const { start, end } = beside(activity)
    const left = activity.rtl ? end - size(activity) : start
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
  onParts,
  openId,
  scan,
  column = { left: 0, right: 1 },
}: {
  strip: Strip
  /** The page's image, whose paper goes on behind the buttons. */
  scan?: HTMLImageElement
  column?: { left: number; right: number }
  onParts: (id: string) => void
  /** What is open on the page: a figure's button says so. */
  openId?: string
  onVideo: (id: string) => void
  onSheet: (id: string) => void
}) {
  return (
    <div data-strip className="relative z-1" style={{ height: strip.gap }}>
      <StripPaper
        scan={scan}
        cut={strip.cut}
        left={column.left}
        right={column.right}
      />
      {strip.pairs.map(({ activity, left, top, sizes }) => {
        const { id, name, number, kind } = activity
        const named = sizes === NAMED
        const place = { left, top, height: HEIGHT }
        if (kind === "figure")
          return (
            <div
              key={id}
              data-parts-of={id}
              className="absolute flex items-center"
              style={place}
            >
              <span
                aria-hidden="true"
                data-chip
                className="absolute inset-x-0.5 inset-y-1.5 rounded-chip border border-brand-line bg-surface"
              />
              <button
                type="button"
                id={`spot-${id}`}
                data-open="parts"
                aria-label={spoken(name)}
                aria-expanded={openId === id}
                onClick={() => onParts(id)}
                style={{ width: PARTS_WIDTH }}
                className="relative flex h-full flex-none items-center justify-center gap-1 rounded-chip text-meta font-bold whitespace-nowrap text-brand-link hover:text-brand-hover active:text-brand-pressed"
              >
                <ButtonIcon d="M9 6h11M9 12h11M9 18h11M4 6h.01M4 12h.01M4 18h.01" />
                {FIGURE_PARTS}
              </button>
            </div>
          )
        return (
          <div
            key={id}
            data-pair={id}
            data-kind={kind}
            className="absolute flex items-center"
            style={place}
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
      aria-label={`${label}، ${spoken(of)}`}
      title={label}
      onClick={onClick}
      style={{ width }}
      className="relative flex h-full flex-none items-center justify-center gap-1 rounded-chip text-meta font-bold whitespace-nowrap text-brand-link hover:text-brand-hover active:text-brand-pressed"
    >
      <ButtonIcon d={icon} />
      {named && label}
    </button>
  )
}

function ButtonIcon({ d }: { d: string }) {
  return (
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
      <path d={d} />
    </svg>
  )
}
