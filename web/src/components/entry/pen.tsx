import type { Ref } from "react"

import { SIGNS } from "@/components/entry/pen-signs"

/** How wide a line of writing is, in the units of its drawing. */
export function inkWidth(text: string) {
  return [...text].reduce((width, sign) => width + (SIGNS[sign]?.[0] ?? 0), 0)
}

/**
 * A line of handwriting, as strokes inside an `<svg>`. `cell` gives every sign
 * the same width, as in a code. From `later` on the signs are not written yet.
 */
export function Ink({
  text,
  x = 0,
  y = 0,
  scale = 1,
  cell,
  later = Number.POSITIVE_INFINITY,
}: {
  text: string
  x?: number
  y?: number
  scale?: number
  cell?: number
  later?: number
}) {
  let at = x
  return [...text].map((sign, index) => {
    const [advance, path] = SIGNS[sign] ?? [0, ""]
    const left = at + (cell ? (cell - advance) / 2 + 1 : 0) * scale
    at += (cell ?? advance) * scale
    if (!path) return null
    return (
      <path
        key={index}
        className={index >= later ? "hw later" : "hw"}
        pathLength={1}
        transform={`translate(${left.toFixed(2)} ${y}) scale(${scale})`}
        d={path}
      />
    )
  })
}

/** The pen. Its nib is at 0,0, and `scribe` moves it. */
export function Pen({ ref }: { ref: Ref<SVGSVGElement> }) {
  return (
    <svg
      ref={ref}
      className="pen"
      aria-hidden="true"
      width="210"
      height="60"
      viewBox="0 -30 210 60"
    >
      <path d="M0 0L10-4.500V4.500Z" fill="#072B5E" />
      <path d="M10-4.500L34-10V10L10 4.500Z" fill="#BFDBFD" />
      <path d="M34-10H168V10H34Z" fill="#146EE2" />
      <path d="M34 3H168V10H34Z" fill="#0C4A9C" />
      <path
        d="M168-10H198A6 6 0 0 1 204-4V4A6 6 0 0 1 198 10H168Z"
        fill="#FFFFFF"
      />
      <path d="M168 3H204V4A6 6 0 0 1 198 10H168Z" fill="#BFDBFD" />
    </svg>
  )
}
