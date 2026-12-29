import { getStroke } from "perfect-freehand"

import type { SheetStroke } from "."

type Point = SheetStroke["points"][number]

// Shares of the sheet's width, so that writing keeps its look at every size.
const PEN = 1 / 150
export const ERASER = 1 / 16

/** The server refuses a whole save beyond these (docs/api-practice.md). */
export const MAX_STROKES = 2000
export const MAX_POINTS = 30_000
export const MAX_LINES = 200
/** In characters as the server counts them, with the dollars around a formula. */
export const MAX_LINE_LENGTH = 1000
/** In sheet widths. The server's limit is 100. */
export const MAX_HEIGHT = 90

/** The outline of a pen stroke: thicker where the pen pressed harder. */
function outline(points: Point[], width: number, done: boolean) {
  const edge = getStroke(
    points.map(({ x, y, p }) => [x * width, y * width, p]),
    {
      size: PEN * width,
      thinning: 0.5,
      smoothing: 0.5,
      streamline: 0.3,
      simulatePressure: false,
      last: done,
    },
  )
  const path = new Path2D()
  edge.forEach(([x, y], index) => {
    const [nextX, nextY] = edge[(index + 1) % edge.length]
    if (index === 0) path.moveTo((x + nextX) / 2, (y + nextY) / 2)
    else path.quadraticCurveTo(x, y, (x + nextX) / 2, (y + nextY) / 2)
  })
  path.closePath()
  return path
}

/** Draws in CSS pixels. `from` skips what an eraser has already gone over. */
export function drawStroke(
  context: CanvasRenderingContext2D,
  { tool, points }: SheetStroke,
  width: number,
  { done = true, from = 0 } = {},
) {
  if (tool === "pen") {
    context.fill(outline(points, width, done))
    return
  }
  context.save()
  context.globalCompositeOperation = "destination-out"
  context.lineWidth = ERASER * width
  context.lineCap = context.lineJoin = "round"
  context.beginPath()
  const start = points[from]
  context.moveTo(start.x * width, start.y * width)
  for (const { x, y } of points.slice(from))
    context.lineTo(x * width, y * width)
  context.stroke()
  context.restore()
}

const spans = new WeakMap<SheetStroke, [number, number]>()

/** The top and bottom of a stroke, in sheet widths, its thickness included. */
export function span(stroke: SheetStroke): [number, number] {
  let known = spans.get(stroke)
  if (!known) {
    const ys = stroke.points.map(({ y }) => y)
    known = [
      ys.reduce((a, b) => Math.min(a, b)) - ERASER,
      ys.reduce((a, b) => Math.max(a, b)) + ERASER,
    ]
    spans.set(stroke, known)
  }
  return known
}

/** The nearest box around an element that may scroll, or null for the page. */
export function scrollerOf(node: Element): Element | null {
  let at = node.parentElement
  while (at && !/auto|scroll/.test(getComputedStyle(at).overflowY))
    at = at.parentElement
  return at
}
