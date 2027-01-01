import type { SheetStroke } from "."
import {
  type Box,
  boxAround,
  boxOf,
  COLUMN,
  type Colour,
  drawStroke,
  MAX_POINTS,
  moved,
  outline,
  pointAt,
  type Tones,
  touches,
  type Width,
  within,
} from "./ink"

export type ToolName = "pen" | "rubber" | "lasso"

/** Where the board stands: on the screen, a place is `place * z + (x, y)`. */
export type Camera = { x: number; y: number; z: number }

const ZOOM = [0.35, 3] as const
/** The dots, in pixels at 100 %. Near and far they are thinned or doubled. */
const DOTS = 20
/** A second finger this soon means moving; later it is a resting hand. */
const GESTURE_MS = 150
/** A touch wider than this, in pixels, is the side of a hand. */
const PALM = 64
/** The reach of the rubber, in pixels of the screen. */
const RUBBER = 11
/** Points closer than this on the screen add weight and nothing to the eye. */
const STEP = 0.9
/** A longer line is drawn for good this many points at a time. */
const CHUNK = 48
/** The pieces of a long line lie over each other by this much. */
const LAP = 16

type Live = {
  id: number
  type: string
  began: number
  tool: ToolName | "move"
  stroke?: SheetStroke
  /** Up to where the line is already drawn for good. */
  drawn: number
  loop: [number, number][]
  /** What the rubber has met. */
  rubbed: Set<SheetStroke>
  from: [number, number]
  by: [number, number]
}

export type SurfaceState = {
  strokes: SheetStroke[]
  tool: ToolName
  colour: Colour
  width: Width
  /** Nothing is written, and the board is still moved. */
  closed: boolean
  /** How many points the sheet holds already. */
  points: number
  /** What stands typeset above the ink, in pixels at 100 %. */
  top: number
  tones: Tones
}

type Told = {
  /** The pen is down, or up again with nothing written. */
  onWriting: (writing: boolean) => void
  onChange: (strokes: SheetStroke[]) => void
  onPick: (picked: SheetStroke[]) => void
  onCamera: (camera: Camera) => void
  /** The rubber is over what the explanation wrote, which it cannot reach. */
  onPrintRubbed: () => void
}

/**
 * The free board: what is under the pen. React says what is on it, and nothing
 * here waits for React, so that the line stays under the hand: while he writes,
 * one canvas changes, and no style or layout is read.
 */
export class Surface {
  camera: Camera = { x: 0, y: 8, z: 1 }
  picked: SheetStroke[] = []
  private state: SurfaceState
  private live?: Live
  private drag?: { id: number; x: number; y: number; camera: Camera }
  private pinch?: { apart: number; x: number; y: number; camera: Camera }
  private readonly fingers = new Map<number, [number, number]>()
  private penSeen = false
  private space = false
  private frame = 0
  private gliding = 0
  private stale = { ink: true, live: true, camera: true }
  /** What the ink canvas shows now, to add one line to it and not draw all. */
  private shown?: { strokes: SheetStroke[]; key: string }
  /** What of the upper canvas is not clean, in its own pixels. */
  private soiled?: Box
  private box = { left: 0, top: 0, width: 0, height: 0 }
  private ratio = 1
  private readonly leave: (() => void)[] = []

  constructor(
    private readonly pad: HTMLElement,
    private readonly ink: HTMLCanvasElement,
    private readonly over: HTMLCanvasElement,
    state: SurfaceState,
    private readonly told: Told,
  ) {
    this.state = state
    const on = (
      node: EventTarget,
      name: string,
      handler: (event: never) => void,
      options?: AddEventListenerOptions,
    ) => {
      node.addEventListener(name, handler as EventListener, options)
      this.leave.push(() =>
        node.removeEventListener(name, handler as EventListener, options),
      )
    }
    on(over, "pointerdown", this.down)
    on(over, "pointermove", this.move)
    on(over, "pointerup", this.up)
    on(over, "pointercancel", this.cancel)
    on(over, "wheel", this.wheel, { passive: false })
    on(window, "keydown", (event: KeyboardEvent) => {
      const on = event.target as Element | null
      if (event.code === "Space" && !on?.closest?.("button, a, input"))
        this.space = true
    })
    on(window, "keyup", (event: KeyboardEvent) => {
      if (event.code === "Space") this.space = false
    })
    const observer = new ResizeObserver(() => this.measure())
    observer.observe(pad)
    this.leave.push(() => observer.disconnect())
    this.measure()
  }

  destroy() {
    for (const one of this.leave) one()
    cancelAnimationFrame(this.frame)
    cancelAnimationFrame(this.gliding)
  }

  /** What React knows now. */
  set(state: SurfaceState) {
    const before = this.state
    this.state = state
    if (before.closed !== state.closed && state.closed) this.finish()
    if (
      before.strokes !== state.strokes ||
      before.tones !== state.tones ||
      before.top !== state.top
    )
      this.draw("ink")
    if (before.tool !== state.tool && state.tool !== "lasso") this.pick([])
    else if (before.strokes !== state.strokes)
      this.pick(this.picked.filter((one) => state.strokes.includes(one)))
  }

  /** The size is read here, and never while he writes. */
  private measure() {
    const { left, top } = this.pad.getBoundingClientRect()
    const { clientWidth: width, clientHeight: height } = this.pad
    this.ratio = Math.min(window.devicePixelRatio || 1, 2)
    this.box = { left, top, width, height }
    for (const canvas of [this.ink, this.over]) {
      const [across, down] = [width, height].map((one) =>
        Math.round(one * this.ratio),
      )
      if (canvas.width === across && canvas.height === down) continue
      canvas.width = across
      canvas.height = down
      this.shown = undefined
    }
    this.draw("ink", "live", "camera")
  }

  private draw(...what: (keyof typeof this.stale)[]) {
    for (const one of what) this.stale[one] = true
    this.frame ||= requestAnimationFrame(this.paint)
  }

  private readonly paint = () => {
    this.frame = 0
    const { stale } = this
    this.stale = { ink: false, live: false, camera: false }
    if (stale.camera) this.place()
    if (stale.ink || stale.camera) this.paintInk()
    if (stale.live || stale.camera || this.stale.live) {
      this.stale.live = false
      this.paintLive()
    }
  }

  /** The dots and everything typeset follow the board. */
  private place() {
    const { x, y, z } = this.camera
    let dots = DOTS * z
    while (dots < DOTS * 0.85) dots *= 2
    while (dots > DOTS * 2.3) dots /= 2
    const set = (name: string, value: string) =>
      this.pad.style.setProperty(name, value)
    set("--x", `${x.toFixed(1)}px`)
    set("--y", `${y.toFixed(1)}px`)
    set("--z", z.toFixed(4))
    set("--dots", `${dots.toFixed(2)}px`)
    this.told.onCamera(this.camera)
  }

  private at(canvas: HTMLCanvasElement) {
    const context = canvas.getContext("2d") as CanvasRenderingContext2D
    const { x, y, z } = this.camera
    const scale = this.ratio * z
    context.setTransform(
      scale,
      0,
      0,
      scale,
      this.ratio * x,
      this.ratio * (y + this.state.top * z),
    )
    return context
  }

  private wipe(canvas: HTMLCanvasElement, only?: Box) {
    const context = canvas.getContext("2d") as CanvasRenderingContext2D
    context.setTransform(1, 0, 0, 1, 0, 0)
    const [left, top, right, bottom] = only ?? [
      0,
      0,
      canvas.width,
      canvas.height,
    ]
    context.clearRect(left, top, right - left, bottom - top)
  }

  /** Where the end of the line that is being written is, with its thickness. */
  private soil({ points }: SheetStroke, from: number) {
    const { x, y, z } = this.camera
    const size = COLUMN * z
    const down = y + this.state.top * z
    const air = 12 * Math.max(z, 1)
    const box: Box = [Infinity, Infinity, -Infinity, -Infinity]
    for (let index = from; index < points.length; index++) {
      const [across, along] = [
        points[index].x * size + x,
        points[index].y * size + down,
      ]
      box[0] = Math.min(box[0], across - air)
      box[1] = Math.min(box[1], along - air)
      box[2] = Math.max(box[2], across + air)
      box[3] = Math.max(box[3], along + air)
    }
    this.soiled = box.map((one) => one * this.ratio) as Box
  }

  /** Whether any of a stroke is on the screen now. */
  private inSight([left, top, right, bottom]: Box) {
    const { x, y, z } = this.camera
    const air = 48
    const down = y + this.state.top * z
    const size = COLUMN * z
    return (
      right * size + x > -air &&
      left * size + x < this.box.width + air &&
      bottom * size + down > -air &&
      top * size + down < this.box.height + air
    )
  }

  private paintInk() {
    const { strokes, tones, top } = this.state
    const { x, y, z } = this.camera
    const { live } = this
    const held = live?.tool === "move" || !!live?.rubbed.size
    const key = [x, y, z, top, tones.blue, held].join()
    const { shown } = this
    // The usual case is one line more: only that one is drawn.
    const added = strokes.length - 1
    const grown =
      !held &&
      shown?.key === key &&
      shown.strokes.length === added &&
      shown.strokes[added - 1] === strokes[added - 1]
    if (!grown) {
      this.wipe(this.ink)
      // The far end of the line being written went with it: it is drawn again.
      if (live?.stroke && live.drawn) {
        live.drawn = 0
        this.stale.live = true
      }
    }
    const context = this.at(this.ink)
    for (const stroke of grown ? strokes.slice(-1) : strokes) {
      if (live?.rubbed.has(stroke)) continue
      if (live?.tool === "move" && this.picked.includes(stroke)) continue
      if (this.inSight(boxOf(stroke))) drawStroke(context, stroke, tones)
    }
    this.shown = held ? undefined : { strokes, key }
  }

  private paintLive() {
    const { live, soiled } = this
    // A large canvas costs by what of it is touched, sixty times a second.
    this.wipe(this.over, soiled)
    this.soiled = undefined
    if (!live) return
    const context = this.at(this.over)
    if (live.tool === "move") {
      context.translate(live.by[0] * COLUMN, live.by[1] * COLUMN)
      for (const one of this.picked) drawStroke(context, one, this.state.tones)
      return
    }
    if (live.tool === "lasso") {
      context.beginPath()
      for (const [x, y] of live.loop) context.lineTo(x * COLUMN, y * COLUMN)
      context.closePath()
      context.lineWidth = 1.5 / this.camera.z
      context.setLineDash([5 / this.camera.z, 5 / this.camera.z])
      context.strokeStyle = this.state.tones.blue
      context.stroke()
      context.setLineDash([])
      return
    }
    const { stroke } = live
    if (!stroke) return
    context.fillStyle = this.state.tones[stroke.color ?? "blue"]
    // The far end of a long line is drawn for good, so that its thousandth
    // point costs what its hundredth did. The whole of it is drawn once at the end.
    while (stroke.points.length - live.drawn > CHUNK + 2 * LAP) {
      const end = live.drawn + CHUNK + LAP
      const piece = { ...stroke, points: stroke.points.slice(0, end) }
      const ink = this.at(this.ink)
      ink.fillStyle = context.fillStyle
      ink.fill(outline(piece, true, live.drawn))
      this.shown = undefined
      live.drawn += CHUNK
    }
    this.soil(stroke, live.drawn)
    context.fill(outline(stroke, false, live.drawn))
  }

  /** A place of the screen as a place of the ink, in columns. */
  private where(x: number, y: number): [number, number] {
    const { camera, state } = this
    return [
      (x - camera.x) / camera.z / COLUMN,
      ((y - camera.y) / camera.z - state.top) / COLUMN,
    ]
  }
  private local = (event: PointerEvent | WheelEvent): [number, number] => [
    event.clientX - this.box.left,
    event.clientY - this.box.top,
  ]

  private readonly down = (event: PointerEvent) => {
    const { pointerId: id, pointerType: type, timeStamp } = event
    // The page may have moved under the board since it was measured.
    const { left, top } = this.pad.getBoundingClientRect()
    Object.assign(this.box, { left, top })
    cancelAnimationFrame(this.gliding)
    const [x, y] = this.local(event)
    const { live } = this
    if (type === "pen") {
      this.penSeen = true
      // The hand reached the paper before the pen did: it neither writes nor
      // moves the board until it is lifted.
      this.fingers.clear()
      this.pinch = this.drag = undefined
      if (live?.type === "touch") this.discard()
    }
    if (type === "touch") {
      if (Math.max(event.width, event.height) > PALM) return
      const resting =
        live &&
        (live.type !== "touch" ||
          (timeStamp - live.began > GESTURE_MS &&
            (live.stroke?.points.length ?? 9) > 3))
      if (resting) return
      this.fingers.set(id, [x, y])
    }
    try {
      this.over.setPointerCapture(id)
    } catch {
      // The pointer is gone already.
    }
    if (this.fingers.size >= 2) {
      if (live) this.discard()
      this.drag = undefined
      this.beginPinch()
      return
    }
    if (this.live || this.drag) return
    const rubber = event.button === 5 || event.buttons === 32
    const looks =
      this.state.closed ||
      event.button === 1 ||
      this.space ||
      (this.penSeen && type === "touch")
    if (looks) {
      this.drag = { id, x, y, camera: this.camera }
      return
    }
    if (event.button > 0 && !rubber) return
    event.preventDefault()
    const from = this.where(x, y)
    const { tool, colour, width } = this.state
    const held = tool === "lasso" && !rubber && this.isOnPicked(from)
    if (this.picked.length && !held) this.pick([])
    this.live = {
      id,
      type,
      began: timeStamp,
      tool: held ? "move" : rubber ? "rubber" : tool,
      drawn: 0,
      loop: [from],
      rubbed: new Set(),
      from,
      by: [0, 0],
    }
    if (this.live.tool === "pen") {
      this.live.stroke = { tool: "pen", points: [], color: colour, width }
      this.told.onWriting(true)
    }
    if (held) this.draw("ink")
    this.add(event)
  }

  private add(event: PointerEvent) {
    const { live } = this
    if (!live) return
    const every = event.getCoalescedEvents?.() ?? []
    for (const one of every.length > 0 ? every : [event]) {
      const [x, y] = this.local(one)
      const at = this.where(x, y)
      if (live.stroke) {
        const { points } = live.stroke
        if (this.state.points + points.length >= MAX_POINTS) break
        const last = points.at(-1)
        const size = COLUMN * this.camera.z
        if (last && Math.hypot(at[0] - last.x, at[1] - last.y) * size < STEP)
          continue
        // A mouse and most fingers report no true pressure.
        points.push(
          pointAt(...at, one.pointerType === "pen" ? one.pressure : 0.5),
        )
      } else if (live.tool === "lasso") live.loop.push(at)
      else if (live.tool === "move")
        live.by = [at[0] - live.from[0], at[1] - live.from[1]]
      else this.rub(at)
    }
    this.draw("live")
  }

  private rub([x, y]: [number, number]) {
    const { live } = this
    if (!live) return
    const near = RUBBER / this.camera.z / COLUMN
    const before = live.rubbed.size
    for (const stroke of this.state.strokes)
      if (stroke.tool === "pen" && !live.rubbed.has(stroke))
        if (touches(stroke, x, y, near)) live.rubbed.add(stroke)
    if (live.rubbed.size > before) this.draw("ink")
    else if (!live.rubbed.size && y < 0 && this.state.top > 0 && x > 0.05)
      this.told.onPrintRubbed()
  }

  private readonly move = (event: PointerEvent) => {
    if (event.pointerId === this.live?.id) return this.add(event)
    if (this.fingers.has(event.pointerId))
      this.fingers.set(event.pointerId, this.local(event))
    if (this.pinch) {
      const { apart, x, y } = this.fingersNow()
      const { pinch } = this
      const z = zoomed((pinch.camera.z * apart) / pinch.apart)
      const by = z / pinch.camera.z
      this.look({
        z,
        x: x - (pinch.x - pinch.camera.x) * by,
        y: y - (pinch.y - pinch.camera.y) * by,
      })
    } else if (event.pointerId === this.drag?.id) {
      const [x, y] = this.local(event)
      const { camera, ...from } = this.drag
      this.look({
        ...camera,
        x: camera.x + x - from.x,
        y: camera.y + y - from.y,
      })
    }
  }

  private fingersNow() {
    const [a, b] = [...this.fingers.values()]
    return {
      apart: Math.max(Math.hypot(a[0] - b[0], a[1] - b[1]), 1),
      x: (a[0] + b[0]) / 2,
      y: (a[1] + b[1]) / 2,
    }
  }
  private beginPinch() {
    this.pinch = { ...this.fingersNow(), camera: this.camera }
  }

  private readonly up = (event: PointerEvent) => {
    this.fingers.delete(event.pointerId)
    if (this.pinch) {
      if (this.fingers.size >= 2) this.beginPinch()
      else if (this.fingers.size === 0) this.pinch = undefined
      return
    }
    if (event.pointerId === this.drag?.id) this.drag = undefined
    if (event.pointerId === this.live?.id) this.finish()
  }
  /** The system took the pointer: a line it cut is no line he meant. */
  private readonly cancel = (event: PointerEvent) => {
    if (event.pointerId === this.live?.id) this.discard()
    this.up(event)
  }

  private finish() {
    const { live } = this
    if (!live) return
    this.live = undefined
    const { strokes } = this.state
    if (live.stroke) {
      const { points } = live.stroke
      if (points.length === 0) return this.told.onWriting(false)
      this.told.onWriting(false)
      if (live.drawn) this.shown = undefined
      this.told.onChange([...strokes, live.stroke])
    } else if (live.tool === "lasso")
      this.pick(
        strokes.filter((one) => one.tool === "pen" && within(one, live.loop)),
      )
    else if (live.tool === "move") {
      if (Math.hypot(...live.by) > 0) {
        const after = new Map(
          this.picked.map((one) => [one, moved(one, ...live.by)]),
        )
        this.picked = [...after.values()]
        this.told.onChange(strokes.map((one) => after.get(one) ?? one))
        this.told.onPick(this.picked)
      }
    } else if (live.rubbed.size)
      this.told.onChange(strokes.filter((one) => !live.rubbed.has(one)))
    this.draw("ink", "live")
  }

  private discard() {
    this.live = undefined
    this.shown = undefined
    this.told.onWriting(false)
    this.draw("ink", "live")
  }

  pick(strokes: SheetStroke[]) {
    if (strokes.length === 0 && this.picked.length === 0) return
    this.picked = strokes
    this.told.onPick(strokes)
  }

  private isOnPicked([x, y]: [number, number]) {
    const box = boxAround(this.picked)
    const air = 12 / COLUMN / this.camera.z
    return (
      !!box &&
      x > box[0] - air &&
      y > box[1] - air &&
      x < box[2] + air &&
      y < box[3] + air
    )
  }

  private readonly wheel = (event: WheelEvent) => {
    event.preventDefault()
    const [x, y] = this.local(event)
    const { camera } = this
    if (event.ctrlKey || event.metaKey)
      return this.look(
        around(camera, camera.z * Math.exp(-event.deltaY * 0.0022), x, y),
      )
    // Lines and not pixels, from a wheel of steps.
    const by = event.deltaMode === 1 ? 24 : 1
    const [across, down] = event.shiftKey
      ? [event.deltaY, event.deltaX]
      : [event.deltaX, event.deltaY]
    this.look({
      ...camera,
      x: camera.x - across * by,
      y: camera.y - down * by,
    })
  }

  /** Puts the board somewhere, and never so far that nothing could be saved there. */
  look(camera: Camera) {
    const { width, height } = this.box
    const reach = 18 * COLUMN * camera.z
    this.camera = {
      z: camera.z,
      x: Math.min(Math.max(camera.x, width - reach), reach),
      y: Math.min(Math.max(camera.y, height - 90 * COLUMN * camera.z), reach),
    }
    this.draw("camera")
  }

  /** The same with a short glide, where he asked by a key. */
  glide(to: Camera) {
    cancelAnimationFrame(this.gliding)
    if (matchMedia("(prefers-reduced-motion: reduce)").matches)
      return this.look(to)
    const from = this.camera
    const began = performance.now()
    const step = (now: number) => {
      const share = Math.min(Math.max((now - began) / 240, 0), 1)
      const eased = 1 - (1 - share) ** 3
      const mid = (a: number, b: number) => a + (b - a) * eased
      this.look({
        x: mid(from.x, to.x),
        y: mid(from.y, to.y),
        z: mid(from.z, to.z),
      })
      if (share < 1) this.gliding = requestAnimationFrame(step)
    }
    this.gliding = requestAnimationFrame(step)
  }

  zoom(by: number) {
    const { width, height } = this.box
    this.glide(around(this.camera, this.camera.z * by, width / 2, height / 3))
  }

  /**
   * All that is on the board, across, and never larger than it was written.
   * `printed`: how wide what stands typeset is, in pixels at 100 %. `room`:
   * how much of the height is free for it, where it should fit downwards too.
   */
  whole(printed: number, room?: number): Camera {
    const { width, height } = this.box
    const box = boxAround(this.state.strokes)
    const margin = width <= 700 ? 16 : 0
    const left = Math.min(margin ? 64 : 0, (box?.[0] ?? 1) * COLUMN - 16)
    const right = Math.max(printed, (box?.[2] ?? 0) * COLUMN + 16)
    const top = box ? Math.min(0, box[1] * COLUMN + this.state.top - 16) : 0
    const bottom = (box?.[3] ?? 0) * COLUMN + this.state.top + 24
    const z = Math.max(
      ZOOM[0],
      Math.min(
        1,
        (width - 2 * margin) / Math.max(right - left, 1),
        room ? room / Math.max(bottom - top, 1) : 1,
      ),
    )
    // After a long explanation his own place comes into sight, and not its start.
    const under = this.state.top * z
    const low = !room && under > height * 0.6
    return {
      z,
      x: margin - left * z,
      y: low ? height * 0.4 - under : (margin ? 0 : 8) - top * z,
    }
  }
}

const zoomed = (z: number) => Math.min(Math.max(z, ZOOM[0]), ZOOM[1])

/** Nearer or further, with one place of the screen staying where it is. */
function around(camera: Camera, wanted: number, x: number, y: number): Camera {
  const z = zoomed(wanted)
  const by = z / camera.z
  return { z, x: x - (x - camera.x) * by, y: y - (y - camera.y) * by }
}
