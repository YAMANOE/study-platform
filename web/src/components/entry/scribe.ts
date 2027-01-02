import { calm } from "@/components/entry/motion"

/** Where the pen has to be for its nib to be at `length` of a stroke. */
function nib(
  stroke: SVGPathElement,
  length: number,
  pen: SVGSVGElement,
): [number, number] {
  const paper = stroke.closest<HTMLElement>("[data-ink]")
  const drawing = stroke.ownerSVGElement?.viewBox.baseVal
  const matrix = stroke.transform.baseVal.consolidate()?.matrix
  if (!paper || !drawing || !matrix) return [0, 0]
  const size = paper.offsetWidth / drawing.width
  const point = stroke.getPointAtLength(length)
  let x = (matrix.a * point.x + matrix.e - drawing.x) * size
  let y = (matrix.d * point.y + matrix.f - drawing.y) * size
  let box: HTMLElement | null = paper
  while (box && box !== pen.parentElement) {
    x += box.offsetLeft
    y += box.offsetTop
    box = box.offsetParent as HTMLElement | null
  }
  return [x, y]
}

/** `angle` is of the pen's body: 0 to the right, 90 straight down. */
export function hold(
  pen: SVGSVGElement,
  [x, y]: [number, number],
  angle: number,
) {
  pen.style.transform = `translate(${x.toFixed(1)}px,${y.toFixed(1)}px) rotate(${angle.toFixed(1)}deg)`
}

export function endOf(stroke: SVGPathElement, pen: SVGSVGElement) {
  return nib(stroke, stroke.getTotalLength(), pen)
}

const HIDDEN = "1.04"
/** Between two strokes the pen is up for this long. */
const LIFT_MS = 60

const setInk = (stroke: SVGPathElement, offset: string) => {
  stroke.style.strokeDashoffset = offset
}

export function eraseInk(strokes: SVGPathElement[]) {
  for (const stroke of strokes) setInk(stroke, HIDDEN)
}

/**
 * Writes the strokes one after the other with the nib on the line. `speed` is
 * in drawing units a second. `finish` shows it all at once, `cancel` only stops.
 */
export function scribe(
  strokes: SVGPathElement[],
  pen: SVGSVGElement,
  speed: number,
  done?: () => void,
) {
  let frame = 0
  let index = 0
  let began = 0
  let over = false
  const lengths = strokes.map((stroke) => stroke.getTotalLength())
  const cancel = () => {
    over = true
    cancelAnimationFrame(frame)
  }
  const finish = () => {
    if (over) return
    cancel()
    for (const stroke of strokes) setInk(stroke, "0")
    done?.()
  }
  if (strokes.length === 0 || calm()) {
    const last = strokes.at(-1)
    if (last) hold(pen, endOf(last, pen), 52)
    finish()
    return { finish, cancel }
  }

  eraseInk(strokes)
  const lasts = () => Math.max(130, ((lengths[index] ?? 0) / speed) * 1000)
  const write = (now: number) => {
    began ||= now
    let spent = now - began
    while (spent > lasts() + LIFT_MS) {
      setInk(strokes[index], "0")
      spent -= lasts() + LIFT_MS
      began = now - spent
      index += 1
      if (index === strokes.length) {
        finish()
        return
      }
    }
    const part = Math.min(1, spent / lasts())
    const eased = part < 0.5 ? 2 * part * part : 1 - 2 * (1 - part) * (1 - part)
    const stroke = strokes[index]
    setInk(stroke, part < 1 ? String(1.04 - 1.04 * eased) : "0")
    const [x, y] = nib(stroke, lengths[index] * eased, pen)
    const lifted = spent > lasts() ? 5 : 0
    hold(pen, [x, y - lifted], 52 + Math.sin(now / 90) * 1.6)
    frame = requestAnimationFrame(write)
  }
  frame = requestAnimationFrame(write)
  return { finish, cancel }
}
