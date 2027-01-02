import { type RefObject, useEffect, useRef } from "react"

/** Whether the student asked their device for less motion. */
export function calm() {
  return matchMedia("(prefers-reduced-motion: reduce)").matches
}

/**
 * Turns the pointer's place into a slow, soft move: `move` gets both axes from
 * -1 to 1. Only a mouse does it, and never when less motion is asked for.
 */
export function usePointerLean(
  area: RefObject<HTMLElement | null>,
  move: (x: number, y: number) => void,
) {
  const latest = useRef(move)
  latest.current = move
  useEffect(() => {
    const element = area.current
    if (!element) return
    let frame = 0
    const target = { x: 0, y: 0 }
    const now = { x: 0, y: 0 }
    const step = () => {
      now.x += (target.x - now.x) * 0.08
      now.y += (target.y - now.y) * 0.08
      latest.current(now.x, now.y)
      const left = Math.abs(target.x - now.x) + Math.abs(target.y - now.y)
      frame = left > 0.004 ? requestAnimationFrame(step) : 0
    }
    const follow = (event: PointerEvent) => {
      if (event.pointerType !== "mouse" || calm()) return
      target.x = (event.clientX / innerWidth) * 2 - 1
      target.y = (event.clientY / innerHeight) * 2 - 1
      frame ||= requestAnimationFrame(step)
    }
    element.addEventListener("pointermove", follow)
    return () => {
      element.removeEventListener("pointermove", follow)
      cancelAnimationFrame(frame)
    }
  }, [area])
}

/** The drawing leans a little toward the mouse, up to these degrees. */
export function useLean(
  area: RefObject<HTMLElement | null>,
  sideways: number,
  upward: number,
) {
  const tilt = useRef<HTMLDivElement>(null)
  usePointerLean(area, (x, y) => {
    tilt.current?.style.setProperty("--ry", `${(x * sideways).toFixed(2)}deg`)
    tilt.current?.style.setProperty("--rx", `${(-y * upward).toFixed(2)}deg`)
  })
  return tilt
}

/** Timers that end with the component. */
export function useTimers() {
  const running = useRef(new Set<number>())
  useEffect(() => {
    const timers = running.current
    return () => {
      for (const timer of timers) clearTimeout(timer)
      timers.clear()
    }
  }, [])
  return {
    after(ms: number, work: () => void) {
      const timer = window.setTimeout(() => {
        running.current.delete(timer)
        work()
      }, ms)
      running.current.add(timer)
      return timer
    },
    stop(timer: number | undefined) {
      if (timer === undefined) return
      clearTimeout(timer)
      running.current.delete(timer)
    },
  }
}
