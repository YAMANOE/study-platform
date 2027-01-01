import { getStroke } from "perfect-freehand"

import type { SheetStroke } from "."

/**
 * The board has no edges (D268). A point is counted in columns of writing, so
 * that it reads the same on every screen: one column is this many pixels at
 * 100 %. Sheets from before the board were one column wide, and stay so.
 */
export const COLUMN = 640

/** The server refuses a whole save beyond these (docs/api-practice.md). */
export const MAX_STROKES = 2000
export const MAX_POINTS = 30_000
export const MAX_LINES = 200
/** In characters as the server counts them, with the dollars around a formula. */
export const MAX_LINE_LENGTH = 1000
/** Across and down, in columns. */
export const LIMITS = { x: [-20, 20], y: [-20, 100] } as const

export const COLOURS = ["blue", "green", "violet", "rose"] as const
export type Colour = (typeof COLOURS)[number]
export type Width = "thin" | "bold"

/** In pixels at 100 %. */
const WIDTHS: Record<Width, number> = { thin: 3.4, bold: 6.6 }
/** Of the strokes of sheets from before the board: shares of the column. */
const OLD_PEN = COLUMN / 150
const OLD_RUBBER = COLUMN / 16

/** Left, top, right and bottom. */
export type Box = [number, number, number, number]

/** The outline of a pen stroke: thicker where the pen pressed harder. */
export function outline(
  { points, width, color }: SheetStroke,
  last: boolean,
  from = 0,
) {
  // A mouse and most fingers report no pressure: the pace stands in for it.
  // Ink from before the board keeps the even line it was written with.
  const flat = !!color && points.every(({ p }) => p === points[0].p)
  const edge = getStroke(
    (from ? points.slice(from) : points).map(({ x, y, p }) => [
      x * COLUMN,
      y * COLUMN,
      p,
    ]),
    {
      size: width ? WIDTHS[width] : color ? WIDTHS.thin : OLD_PEN,
      thinning: 0.5,
      smoothing: 0.5,
      streamline: 0.38,
      simulatePressure: flat,
      last,
    },
  )
  const path = new Path2D()
  for (const [index, [x, y]] of edge.entries()) {
    const [nextX, nextY] = edge[(index + 1) % edge.length]
    if (index === 0) path.moveTo((x + nextX) / 2, (y + nextY) / 2)
    else path.quadraticCurveTo(x, y, (x + nextX) / 2, (y + nextY) / 2)
  }
  path.closePath()
  return path
}

/** A stroke never changes once it is written, so what is known of it stays. */
const shapes = new WeakMap<SheetStroke, Path2D>()
const boxes = new WeakMap<SheetStroke, Box>()

function shapeOf(stroke: SheetStroke) {
  let known = shapes.get(stroke)
  if (!known) {
    known = new Path2D()
    if (stroke.tool === "pen") known = outline(stroke, true)
    else {
      const [first, ...rest] = stroke.points
      known.moveTo(first.x * COLUMN, first.y * COLUMN)
      for (const { x, y } of rest.length ? rest : [first])
        known.lineTo(x * COLUMN, y * COLUMN)
    }
    shapes.set(stroke, known)
  }
  return known
}

/** Where a stroke is, in columns, without its thickness. */
export function boxOf(stroke: SheetStroke): Box {
  let known = boxes.get(stroke)
  if (!known) {
    known = [Infinity, Infinity, -Infinity, -Infinity]
    for (const { x, y } of stroke.points) {
      known[0] = Math.min(known[0], x)
      known[1] = Math.min(known[1], y)
      known[2] = Math.max(known[2], x)
      known[3] = Math.max(known[3], y)
    }
    boxes.set(stroke, known)
  }
  return known
}

export function boxAround(strokes: readonly SheetStroke[]): Box | undefined {
  if (strokes.length === 0) return undefined
  const all: Box = [Infinity, Infinity, -Infinity, -Infinity]
  for (const stroke of strokes) {
    const [left, top, right, bottom] = boxOf(stroke)
    all[0] = Math.min(all[0], left)
    all[1] = Math.min(all[1], top)
    all[2] = Math.max(all[2], right)
    all[3] = Math.max(all[3], bottom)
  }
  return all
}

/** The tones of the ink on this paper, light or dark. */
export type Tones = Record<Colour, string>

/** Draws one stroke. The context already stands at the origin of the ink. */
export function drawStroke(
  context: CanvasRenderingContext2D,
  stroke: SheetStroke,
  tones: Tones,
) {
  if (stroke.tool === "pen") {
    context.globalAlpha = stroke.draft ? 0.34 : 1
    context.fillStyle = tones[stroke.color ?? "blue"]
    context.fill(shapeOf(stroke))
    context.globalAlpha = 1
    return
  }
  context.globalCompositeOperation = "destination-out"
  context.lineWidth = OLD_RUBBER
  context.lineCap = context.lineJoin = "round"
  context.stroke(shapeOf(stroke))
  context.globalCompositeOperation = "source-over"
}

/** Whether a place on the board is on a stroke, or this near to it. */
export function touches(
  stroke: SheetStroke,
  x: number,
  y: number,
  near: number,
) {
  const [left, top, right, bottom] = boxOf(stroke)
  if (x < left - near || x > right + near) return false
  if (y < top - near || y > bottom + near) return false
  const { points } = stroke
  return points.some((one, index) => {
    const other = points[index + 1] ?? one
    const [dx, dy] = [other.x - one.x, other.y - one.y]
    const long = dx * dx + dy * dy
    const along = long
      ? Math.min(Math.max(((x - one.x) * dx + (y - one.y) * dy) / long, 0), 1)
      : 0
    return Math.hypot(x - one.x - along * dx, y - one.y - along * dy) <= near
  })
}

/** Whether most of a stroke is inside a loop drawn round it. */
export function within(stroke: SheetStroke, loop: [number, number][]) {
  const inside = stroke.points.filter(({ x, y }) => {
    let odd = false
    for (const [index, [ax, ay]] of loop.entries()) {
      const [bx, by] = loop[(index + 1) % loop.length]
      if (ay > y !== by > y && x < ((bx - ax) * (y - ay)) / (by - ay) + ax)
        odd = !odd
    }
    return odd
  })
  return inside.length > stroke.points.length * 0.6
}

const clamp = (value: number, [least, most]: readonly [number, number]) =>
  Math.min(Math.max(value, least), most)
const round = (value: number, digits: number) => Number(value.toFixed(digits))

/** A point as it is saved: inside what the server takes, and no longer than it needs. */
export const pointAt = (x: number, y: number, p: number) => ({
  x: round(clamp(x, LIMITS.x), 4),
  y: round(clamp(y, LIMITS.y), 4),
  p: round(p, 2),
})

export const moved = (stroke: SheetStroke, dx: number, dy: number) => ({
  ...stroke,
  points: stroke.points.map(({ x, y, p }) => pointAt(x + dx, y + dy, p)),
})
