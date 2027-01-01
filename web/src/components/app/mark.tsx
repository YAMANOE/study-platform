import { useEffect, useId, useRef } from "react"

/**
 * The living mark of the assistant. Which of the three marks it is may still
 * change: every key of the assistant draws this component, so the next one
 * only takes the place of `Mouj` here.
 */
export function AssistantMark(props: MarkProps) {
  return <Mouj {...props} />
}

type State = "rest" | "listen" | "think" | "answer"
type MarkProps = { size: number; state?: State }

/** Mark 1, «موج», after the board J98 (marks/button-mouj.md). */
function Mouj({ size, state = "rest" }: MarkProps) {
  const node = useRef<SVGSVGElement>(null)
  const now = useRef<State>(state)
  now.current = state
  const id = useId().replace(/\W/g, "")
  const fill = (name: string) => `url(#${id}${name})`

  useEffect(() => live(node.current, now), [])

  return (
    <svg
      ref={node}
      aria-hidden="true"
      data-mark="mouj"
      width={size}
      height={size}
      viewBox="0 0 100 100"
      style={{ display: "block", borderRadius: "50%", overflow: "hidden" }}
    >
      <defs>
        <Fade id={`${id}sky`} stops={["#bfe3ff", "#5ab5fd", "#146ee2"]} />
        <Glow id={`${id}green`} colour="#4fd9a0" />
        <Glow id={`${id}violet`} colour="#a884ff" />
        <Glow id={`${id}light`} colour="#ffffff" />
        <Fade id={`${id}far`} stops={["#5ab5fd", "#146ee2"]} />
        <Fade id={`${id}middle`} stops={["#2b86f0", "#105dc2"]} />
        <Fade id={`${id}near`} stops={["#0f57b8", "#072b5e"]} />
      </defs>
      <rect width="100" height="100" fill={fill("sky")} />
      <circle data-moves r="46" fill={fill("green")} />
      <circle data-moves r="44" fill={fill("violet")} />
      <path
        data-moves
        fill={fill("far")}
        opacity=".8"
        stroke="#ddf1ff"
        strokeOpacity=".5"
        strokeWidth="1.2"
      />
      <path data-moves fill={fill("middle")} opacity=".85" />
      <path data-moves fill={fill("near")} opacity=".9" />
      <ellipse
        cx="62"
        cy="17"
        rx="30"
        ry="17"
        fill={fill("light")}
        opacity=".75"
      />
      <circle
        cx="50"
        cy="50"
        r="49.2"
        fill="none"
        stroke="#ffffff"
        strokeOpacity=".4"
        strokeWidth="1.6"
      />
    </svg>
  )
}

function Fade({ id, stops }: { id: string; stops: string[] }) {
  return (
    <linearGradient id={id} x1="0" y1="0" x2="0" y2="1">
      {stops.map((colour, at) => (
        <stop
          key={colour}
          offset={at / (stops.length - 1)}
          stopColor={colour}
        />
      ))}
    </linearGradient>
  )
}

function Glow({ id, colour }: { id: string; colour: string }) {
  return (
    <radialGradient id={id}>
      <stop offset="0" stopColor={colour} />
      <stop offset="0.45" stopColor={colour} stopOpacity="0.55" />
      <stop offset="1" stopColor={colour} stopOpacity="0" />
    </radialGradient>
  )
}

const TAU = Math.PI * 2
const { sin, cos } = Math
const round = (n: number) => Math.round(n * 10) / 10

/** How fast it goes, how high its waves are, and what it does, in each state. */
const FORMS = {
  rest: { speed: 1, spin: 0, height: 0.45, voice: 0, up: 0 },
  listen: { speed: 1.6, spin: 0, height: 0.6, voice: 1, up: 0 },
  think: { speed: 2, spin: 2.6, height: 0.3, voice: 0, up: 0 },
  answer: { speed: 3.4, spin: 0, height: 0.9, voice: 0, up: 1 },
}
const STILL = { phase: 0.9, clock: 0, turn: 0, ...FORMS.rest }

/** It has three arrangements, and passes from one to the next. */
function arrangement(clock: number) {
  const at = Math.floor(clock / 3) % 3
  const part = Math.max(0, (clock % 3) / 3 - 0.7) / 0.3
  const eased = part * part * (3 - 2 * part)
  const weights = [0, 0, 0]
  weights[at] = 1 - eased
  weights[(at + 1) % 3] = eased
  return (a: number, b: number, c: number) =>
    weights[0] * a + weights[1] * b + weights[2] * c
}

function wave(y: number, k: number, shift: number, height: number) {
  const f = (x: number) =>
    y +
    height * sin(x * k + shift) +
    height * 0.35 * sin(x * k * 1.7 - shift * 2)
  const slope = (x: number) => f(x + 0.5) - f(x - 0.5)
  let d = `M-50 ${round(f(-50))}`
  for (let x = -50; x < 150; x += 20)
    d += `C${round(x + 6.7)} ${round(f(x) + slope(x) * 6.7)} ${round(x + 13.3)} ${round(f(x + 20) - slope(x + 20) * 6.7)} ${x + 20} ${round(f(x + 20))}`
  return `${d}L150 190L-50 190Z`
}

/** What each of the five moving parts is at this moment. */
function drawing({ phase, clock, turn, height, voice, up }: typeof STILL) {
  const mix = arrangement(clock)
  const level = mix(56, 47, 60) - up * 7
  const high = 3 + height * 8 + voice * 12
  const angle = ((turn + mix(-0.42, 0.34, -0.12)) * 180) / Math.PI
  const transform = `rotate(${round(angle)} 50 50)`
  return [
    {
      cx: round(50 + 26 * cos(phase)),
      cy: round(30 + 12 * sin(phase * 2)),
      opacity: round(mix(0.9, 0.2, 0.5)),
    },
    {
      cx: round(50 - 28 * cos(phase + 1)),
      cy: round(34 + 10 * sin(phase)),
      opacity: round(mix(0.1, 1, 0.5)),
    },
    { transform, d: wave(level - 10, 0.05, phase * 2, high) },
    { transform, d: wave(level + 4, 0.042, 2 - phase * 3, high * 0.9) },
    { transform, d: wave(level + 20, 0.052, phase * 4 + 4, high * 0.7) },
  ]
}

const FRAME_MS = 1000 / 20
/** How often it looks whether something lies over it, or has gone from there. */
const LOOK_MS = 400

/**
 * Draws it twenty times a second, and only while somebody can see it: not in a
 * tab that is hidden, not out of sight, not under a sheet. With less motion it
 * is one still picture. Gives back what stops it.
 */
function live(svg: SVGSVGElement | null, state: { current: State }) {
  if (!svg) return
  const parts = [...svg.querySelectorAll("[data-moves]")]
  const less = matchMedia("(prefers-reduced-motion: reduce)")
  const at = { ...STILL }
  let inSight = true
  let covered = false
  let looked = 0
  let last = 0
  let timer = 0
  let frame = 0

  const put = () =>
    drawing(at).forEach((one, index) => {
      for (const [name, value] of Object.entries(one))
        parts[index].setAttribute(name, String(value))
    })
  const isCovered = () => {
    const { x, y, width, height } = svg.getBoundingClientRect()
    const top = document.elementFromPoint(x + width / 2, y + height / 2)
    return !svg.contains(top) && !top?.contains(svg)
  }

  const step = (now: number) => {
    if (now - looked >= LOOK_MS) {
      looked = now
      covered = isCovered()
    }
    const passed = Math.min(0.1, (now - last) / 1000)
    last = now
    if (!covered) {
      const form = FORMS[state.current]
      const near = 1 - Math.exp(-passed * 5)
      for (const key of ["speed", "spin", "height", "up"] as const)
        at[key] += (form[key] - at[key]) * near
      const voice = form.voice && 0.42 + 0.34 * sin(now / 196) * sin(now / 588)
      at.voice += (voice - at.voice) * near
      at.phase += (passed * at.speed * TAU) / 9
      at.turn += passed * at.spin
      if (!form.spin)
        at.turn +=
          (Math.round(at.turn / TAU) * TAU - at.turn) *
          (1 - Math.exp(-passed * 2))
      at.clock += passed
      put()
    }
    next()
  }
  const next = () => {
    const wait = covered ? LOOK_MS : FRAME_MS - 8
    timer = window.setTimeout(() => {
      frame = requestAnimationFrame(step)
    }, wait)
  }
  const stop = () => {
    clearTimeout(timer)
    cancelAnimationFrame(frame)
  }
  const go = () => {
    stop()
    if (less.matches) {
      Object.assign(at, STILL)
      put()
    } else if (!document.hidden && inSight) {
      last = performance.now()
      next()
    }
  }
  const sight = new IntersectionObserver(([entry]) => {
    if (entry.isIntersecting === inSight) return
    inSight = entry.isIntersecting
    go()
  })

  put()
  go()
  sight.observe(svg)
  document.addEventListener("visibilitychange", go)
  less.addEventListener("change", go)
  return () => {
    stop()
    sight.disconnect()
    document.removeEventListener("visibilitychange", go)
    less.removeEventListener("change", go)
  }
}
