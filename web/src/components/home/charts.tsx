import { useEffect, useState } from "react"

import { curve } from "@/components/app/waves"
import type { AnswersOfDays } from "@/lib/api"
import { answersText, axisOf, type Stretch } from "@/lib/home"
import { cn } from "@/lib/utils"

const calm = () => matchMedia("(prefers-reduced-motion: reduce)").matches

/** A number that counts up once, when the screen opens. */
export function CountUp({ value }: { value: number }) {
  const [shown, setShown] = useState(() => (calm() ? value : 0))
  useEffect(() => {
    if (calm()) return setShown(value)
    const began = performance.now()
    let frame = requestAnimationFrame(function next(now) {
      const share = Math.min(1, Math.max(0, (now - began) / 800))
      setShown(Math.round(value * (1 - (1 - share) ** 3)))
      if (share < 1) frame = requestAnimationFrame(next)
    })
    return () => cancelAnimationFrame(frame)
  }, [value])
  return shown
}

/** Where a label stands so that it is not cut at the edge of the card. */
const edge = (index: number, count: number) =>
  index === 0 ? "hm-tip-first" : index === count - 1 ? "hm-tip-last" : ""

/**
 * Right answers, a point for each stretch. Time runs from left to right with
 * today at the right end, as on the axes of the maths book.
 */
export function AnswersLine({
  points,
  words,
  onOpen,
}: {
  points: AnswersOfDays[]
  words: Stretch[]
  onOpen: (index: number) => void
}) {
  const count = points.length
  const { max, step, count: steps } = axisOf(points.map(({ right }) => right))
  const ticks = Array.from({ length: steps + 1 }, (_, index) => index * step)
  const at = points.map(
    ({ right }, index) =>
      [((index + 0.5) / count) * 100, 100 - (right / max) * 100] as [
        number,
        number,
      ],
  )
  const line = curve(at)
  return (
    <div className="hm-line">
      <div aria-hidden="true" className="hm-axis">
        {ticks.map((tick) => (
          <span key={tick} style={{ bottom: `${(tick / max) * 100}%` }}>
            {tick}
          </span>
        ))}
      </div>
      <div className="hm-plot">
        {ticks.map((tick) => (
          <i
            key={tick}
            aria-hidden="true"
            className="hm-grid"
            style={{ bottom: `${(tick / max) * 100}%` }}
          />
        ))}
        <svg
          aria-hidden="true"
          viewBox="0 0 100 100"
          preserveAspectRatio="none"
        >
          <defs>
            <linearGradient id="hm-area" x1="0" y1="0" x2="0" y2="1">
              <stop offset="0" stopColor="var(--area)" stopOpacity="0.32" />
              <stop offset="1" stopColor="var(--area)" stopOpacity="0" />
            </linearGradient>
          </defs>
          <path
            d={`${line}L${at[count - 1][0]} 100L${at[0][0]} 100Z`}
            fill="url(#hm-area)"
          />
          <path d={line} className="hm-stroke" />
        </svg>
        {points.map((point, index) => (
          <button
            key={point.first}
            type="button"
            data-point={index}
            aria-haspopup="dialog"
            aria-label={`${words[index].name}: ${answersText(point)}`}
            onClick={() => onOpen(index)}
            className={cn("hm-column", index === count - 1 && "hm-now")}
            style={{
              left: `${(index / count) * 100}%`,
              width: `${100 / count}%`,
            }}
          >
            <i className="hm-guide" />
            <i className="hm-dot" style={{ top: `${at[index][1]}%` }} />
            <span
              className={cn("hm-tip", edge(index, count))}
              style={{ top: `${at[index][1]}%` }}
            >
              <b>{point.right} صحيحة</b>، {point.wrong} خطأ
            </span>
          </button>
        ))}
      </div>
      <div aria-hidden="true" className="hm-under">
        {words.map(({ under }, index) => (
          <span key={under} className={cn(index === count - 1 && "hm-now")}>
            {under}
          </span>
        ))}
      </div>
    </div>
  )
}

/** The tasks of each day: those done, inside those planned. */
export function TaskBars({
  days,
  words,
  onOpen,
}: {
  days: { day: string; planned: number; done: number }[]
  words: Stretch[]
  onOpen: (index: number) => void
}) {
  const most = Math.max(...days.map(({ planned }) => planned), 1)
  return (
    <div className="hm-bars">
      {days.map(({ day, planned, done }, index) => (
        <button
          key={day}
          type="button"
          data-bar={index}
          aria-haspopup="dialog"
          aria-label={
            planned
              ? `${words[index].name}: أنجزت ${done} من ${planned}`
              : `${words[index].name}: لا مهام`
          }
          onClick={() => onOpen(index)}
          className={cn("hm-bar", index === days.length - 1 && "hm-now")}
        >
          <span>
            <i
              className="hm-planned"
              style={{ height: `${(planned / most) * 100}%` }}
            />
            <i
              className="hm-done"
              style={
                {
                  height: `${(done / most) * 100}%`,
                  "--i": index,
                } as React.CSSProperties
              }
            />
            <span
              className={cn("hm-tip", edge(index, days.length))}
              style={{ top: `${100 - (planned / most) * 100}%` }}
            >
              <b>{planned ? `${done} من ${planned}` : "لا مهام"}</b>
            </span>
          </span>
          <em>{words[index].under}</em>
        </button>
      ))}
    </div>
  )
}

const RADIUS = 34
const AROUND = 2 * Math.PI * RADIUS

/** A place in a book, and the number of its page in the middle. */
export function Ring({
  share,
  index,
  children,
}: {
  share: number
  index: number
  children: React.ReactNode
}) {
  return (
    <span className="hm-ring">
      <svg aria-hidden="true" viewBox="0 0 80 80">
        <circle cx="40" cy="40" r={RADIUS} />
        <circle
          cx="40"
          cy="40"
          r={RADIUS}
          strokeDasharray={`${share * AROUND} ${AROUND}`}
          className="hm-ring-on"
          style={{ "--i": index } as React.CSSProperties}
        />
      </svg>
      <b>{children}</b>
    </span>
  )
}

/** More marks than `pieces` are one bar, and not a piece for each. */
export function Marks({
  score,
  total,
  pieces = 12,
}: {
  score: number
  total: number
  pieces?: number
}) {
  if (total > pieces || total < 1)
    return (
      <span aria-hidden="true" className="hm-marks">
        <i className="hm-marks-rest">
          <i style={{ width: `${total ? (score / total) * 100 : 0}%` }} />
        </i>
      </span>
    )
  return (
    <span aria-hidden="true" className="hm-marks">
      {Array.from({ length: total }, (_, index) => (
        <i
          key={index}
          className={cn(index < score && "hm-mark-on")}
          style={{ "--i": index } as React.CSSProperties}
        />
      ))}
    </span>
  )
}

/** Right and wrong in one bar, as long as its share of the longest. */
export function TwoBar({
  right,
  wrong,
  most,
}: {
  right: number
  wrong: number
  most: number
}) {
  return (
    <span
      aria-hidden="true"
      className="hm-two"
      style={{ width: `${((right + wrong) / Math.max(most, 1)) * 100}%` }}
    >
      {right > 0 && <i className="hm-right" style={{ flex: right }} />}
      {wrong > 0 && <i className="hm-wrong" style={{ flex: wrong }} />}
    </span>
  )
}
