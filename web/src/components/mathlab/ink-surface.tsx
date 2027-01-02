import {
  type PointerEvent,
  useEffect,
  useLayoutEffect,
  useRef,
  useState,
} from "react"

import { cn } from "@/lib/utils"
import type { SheetStroke } from "."
import {
  drawStroke,
  ERASER,
  MAX_HEIGHT,
  MAX_POINTS,
  scrollerOf,
  span,
} from "./paper"

/** Height of one canvas. A long sheet is many, and only the near ones exist. */
const TILE = 800
const MIN_HEIGHT = 420
/** Clean paper kept under the lowest line. */
const ROOM = 240
/** A second finger this soon means scrolling; later it is a resting hand. */
const SCROLL_GESTURE_MS = 150

type Live = SheetStroke & {
  pointerId: number
  pointerType: string
  began: number
  /** Points the eraser has already gone over. */
  drawn: number
}

const scale = () => Math.min(window.devicePixelRatio || 1, 2)

/**
 * The ruled paper of an exam's draft (components/exam/draft.tsx). MathLab had it
 * too, before it became a free board (surface.ts). The squared paper. A finger, a pen or a mouse writes; two fingers scroll.
 * Once a pen has touched it, fingers only scroll, so a resting hand is no ink.
 */
export function InkSurface({
  strokes,
  tool,
  blocked,
  points,
  label,
  className,
  height: fixed,
  least = MIN_HEIGHT,
  line,
  onSize,
  onStroke,
}: {
  strokes: SheetStroke[]
  tool: SheetStroke["tool"]
  blocked: boolean
  /** How many points the sheet holds already. */
  points: number
  label: string
  className?: string
  /** A small paper that never grows. */
  height?: number
  /** A paper that grows is never lower than this. */
  least?: number
  /** The height of a ruled line, as a share of the width: the paper ends on one. */
  line?: number
  /** Told the size of the paper, for what is ruled under it. */
  onSize?: (width: number, height: number) => void
  onStroke: (stroke: SheetStroke) => void
}) {
  const paper = useRef<HTMLDivElement>(null)
  const overlay = useRef<HTMLCanvasElement>(null)
  const live = useRef<Live>(undefined)
  const fingers = useRef(new Map<number, number>())
  const scrolling = useRef<Element>(undefined)
  const penSeen = useRef(false)
  const frame = useRef(0)
  const [width, setWidth] = useState(0)
  const [redraw, setRedraw] = useState(0)
  // Grows and never shrinks: the page must not jump under the pen.
  const tallest = useRef(least)

  useLayoutEffect(() => {
    const node = paper.current
    if (!node) return
    const measure = () => setWidth(node.clientWidth)
    measure()
    const observer = new ResizeObserver(measure)
    observer.observe(node)
    return () => {
      observer.disconnect()
      cancelAnimationFrame(frame.current)
    }
  }, [])

  const lowest = strokes.reduce((low, one) => Math.max(low, span(one)[1]), 0)
  const measured = useRef(width)
  if (measured.current !== width) {
    measured.current = width
    tallest.current = least
  }
  tallest.current = Math.min(
    Math.max(tallest.current, least, Math.ceil(lowest * width) + ROOM),
    Math.max(least, MAX_HEIGHT * width),
  )
  const step = (line ?? 0) * width
  const height =
    fixed ??
    (step > 0
      ? Math.ceil(tallest.current / step - 0.01) * step
      : tallest.current)
  useLayoutEffect(() => onSize?.(width, height), [onSize, width, height])

  const clearOverlay = () => {
    const context = overlay.current?.getContext("2d")
    context?.setTransform(1, 0, 0, 1, 0, 0)
    context?.clearRect(0, 0, context.canvas.width, context.canvas.height)
  }

  const paint = () => {
    frame.current = 0
    const stroke = live.current
    const node = paper.current
    if (!stroke || !node) return
    if (stroke.tool === "eraser") {
      for (const canvas of node.querySelectorAll<HTMLCanvasElement>(
        "canvas[data-tile]",
      )) {
        const context = canvas.getContext("2d")
        if (context && canvas.width > 0)
          drawStroke(context, stroke, width, { from: stroke.drawn })
      }
      stroke.drawn = stroke.points.length - 1
      return
    }
    clearOverlay()
    const context = overlay.current?.getContext("2d")
    if (!context || !overlay.current) return
    context.scale(scale(), scale())
    context.translate(0, -overlay.current.offsetTop)
    context.fillStyle = getComputedStyle(node).color
    drawStroke(context, stroke, width, { done: false })
  }

  const add = (event: PointerEvent) => {
    const stroke = live.current
    const node = paper.current
    if (!stroke || !node) return
    const box = node.getBoundingClientRect()
    const every = event.nativeEvent.getCoalescedEvents?.() ?? []
    for (const one of every.length > 0 ? every : [event.nativeEvent]) {
      if (points + stroke.points.length >= MAX_POINTS) break
      const x = (one.clientX - box.left) / width
      const y = (one.clientY - box.top) / width
      const last = stroke.points.at(-1)
      // Points closer than this add weight to the save and nothing to the eye.
      if (last && Math.hypot(x - last.x, y - last.y) < 1 / 400) continue
      stroke.points.push({
        x: round(Math.min(Math.max(x, 0), 1), 4),
        y: round(Math.min(Math.max(y, 0), height / width), 4),
        // A mouse and most fingers report no true pressure.
        p: one.pointerType === "pen" ? round(one.pressure, 2) : 0.5,
      })
    }
    frame.current ||= requestAnimationFrame(paint)
  }

  const finish = () => {
    const stroke = live.current
    live.current = undefined
    cancelAnimationFrame(frame.current)
    frame.current = 0
    if (!stroke) return
    if (stroke.points.length > 0)
      onStroke({ tool: stroke.tool, points: stroke.points })
  }

  const discard = () => {
    const erased = live.current?.tool === "eraser"
    live.current = undefined
    clearOverlay()
    if (erased) setRedraw((value) => value + 1)
  }

  // Writing stops the moment saving does. What was being written is kept.
  // biome-ignore lint/correctness/useExhaustiveDependencies: runs when `blocked` turns on.
  useEffect(() => {
    if (blocked) finish()
  }, [blocked])

  // The finished stroke is on the paper by now, so its preview can go.
  // biome-ignore lint/correctness/useExhaustiveDependencies: runs when the paper is drawn.
  useLayoutEffect(() => {
    if (!live.current) clearOverlay()
  }, [strokes, width])

  const down = (event: PointerEvent<HTMLDivElement>) => {
    const { pointerId, pointerType, button, timeStamp } = event
    const node = event.currentTarget
    const current = live.current
    if (pointerType === "touch") {
      const resting =
        current?.pointerType !== "touch" ||
        timeStamp - current.began > SCROLL_GESTURE_MS
      if (current && resting) return
      fingers.current.set(pointerId, event.clientY)
      if (penSeen.current || blocked || fingers.current.size > 1) {
        if (current) discard()
        scrolling.current = scrollerOf(node) ?? document.documentElement
        return
      }
    } else if (pointerType === "pen") {
      penSeen.current = true
      // The hand reached the paper before the pen did: it neither writes nor
      // scrolls until it is lifted.
      fingers.current.clear()
      if (current?.pointerType === "touch") discard()
    }
    // The far end of many pens is an eraser, reported as button 5.
    if (blocked || live.current || width === 0 || (button > 0 && button !== 5))
      return
    node.setPointerCapture(pointerId)
    placeOverlay(node, overlay.current, width, height)
    live.current = {
      tool: button === 5 ? "eraser" : tool,
      points: [],
      pointerId,
      pointerType,
      began: timeStamp,
      drawn: 0,
    }
    add(event)
  }

  const move = (event: PointerEvent<HTMLDivElement>) => {
    if (event.pointerId === live.current?.pointerId) return add(event)
    const last = fingers.current.get(event.pointerId)
    if (last === undefined) return
    fingers.current.set(event.pointerId, event.clientY)
    scrolling.current?.scrollBy({
      top: (last - event.clientY) / fingers.current.size,
      behavior: "instant",
    })
  }

  const up = (event: PointerEvent<HTMLDivElement>) => {
    fingers.current.delete(event.pointerId)
    if (fingers.current.size === 0) scrolling.current = undefined
    if (event.pointerId === live.current?.pointerId) finish()
  }

  return (
    <div
      ref={paper}
      role="img"
      aria-label={label}
      data-ink
      data-blocked={blocked || undefined}
      onPointerDown={down}
      onPointerMove={move}
      onPointerUp={up}
      onPointerCancel={up}
      style={{ height }}
      className={cn(
        "relative touch-none overflow-hidden select-none [-webkit-touch-callout:none]",
        className,
      )}
    >
      {width > 0 &&
        Array.from({ length: Math.ceil(height / TILE) }, (_, index) => (
          <Tile
            key={index}
            top={index * TILE}
            width={width}
            strokes={strokes}
            redraw={redraw}
          />
        ))}
      <canvas ref={overlay} aria-hidden className="absolute start-0 top-0" />
    </div>
  )
}

/** One slice of the paper. Far from the screen it holds no pixels. */
function Tile({
  top,
  width,
  strokes,
  redraw,
}: {
  top: number
  width: number
  strokes: SheetStroke[]
  redraw: number
}) {
  const canvas = useRef<HTMLCanvasElement>(null)
  const drawn = useRef<{
    strokes: SheetStroke[]
    width: number
    redraw: number
  }>(undefined)
  const [near, setNear] = useState(top === 0)

  useEffect(() => {
    const node = canvas.current
    if (!node) return
    const observer = new IntersectionObserver(
      ([entry]) => setNear(entry.isIntersecting),
      { root: scrollerOf(node), rootMargin: `${TILE}px 0px` },
    )
    observer.observe(node)
    return () => observer.disconnect()
  }, [])

  useLayoutEffect(() => {
    const node = canvas.current
    const context = node?.getContext("2d")
    if (!node || !context) return
    if (!near) {
      node.width = 0
      node.height = 0
      drawn.current = undefined
      return
    }
    const before = drawn.current
    const added = strokes.length - 1
    // The usual case is one stroke more: only that one is drawn.
    const next =
      before?.width === width &&
      before.redraw === redraw &&
      before.strokes.length === added &&
      before.strokes[added - 1] === strokes[added - 1]
        ? strokes.slice(-1)
        : strokes
    if (next === strokes) {
      // Setting the size also wipes the canvas.
      node.width = Math.round(width * scale())
      node.height = TILE * scale()
      context.scale(scale(), scale())
      context.translate(0, -top)
      context.fillStyle = getComputedStyle(node).color
    }
    for (const stroke of next) {
      const [from, to] = span(stroke)
      if (to * width >= top && from * width <= top + TILE)
        drawStroke(context, stroke, width)
    }
    drawn.current = { strokes, width, redraw }
  }, [near, redraw, strokes, top, width])

  return (
    <canvas
      ref={canvas}
      data-tile
      aria-hidden
      style={{ top, width, height: TILE }}
      className="absolute start-0"
    />
  )
}

/** Puts the preview over the part of the paper that is on the screen. */
function placeOverlay(
  paper: HTMLElement,
  canvas: HTMLCanvasElement | null,
  width: number,
  height: number,
) {
  if (!canvas) return
  const above = -paper.getBoundingClientRect().top
  const room = Math.ceil(ERASER * width)
  const top = Math.max(0, Math.floor(above) - room)
  const tall = Math.min(window.innerHeight + 2 * room, height - top)
  const [across, down] = [width * scale(), tall * scale()].map(Math.round)
  if (canvas.width !== across || canvas.height !== down) {
    canvas.width = across
    canvas.height = down
  }
  Object.assign(canvas.style, {
    top: `${top}px`,
    width: `${width}px`,
    height: `${tall}px`,
  })
}

const round = (value: number, digits: number) => Number(value.toFixed(digits))
