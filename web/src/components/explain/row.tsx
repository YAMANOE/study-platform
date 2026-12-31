import { useLayoutEffect, useRef, useState } from "react"

import { PrintedRegion } from "@/components/book/page-image"
import { Unsettled } from "@/components/book/printed"
import { RichText } from "@/components/rich-text"
import type { Reading } from "@/lib/library"
import { cn } from "@/lib/utils"

/**
 * One line of the board, the same in the explanation and in MathLab: its number
 * and its reason at the right, the writing at the left, how much of it has
 * passed along the edge.
 */
export function Row({
  number,
  reason,
  over,
  passed,
  current,
  begun,
  onPress,
  children,
  ...rest
}: {
  number: number
  reason?: string | null
  /** The question it belongs to, where one explanation has several. */
  over?: string
  /** From 0 to 1. */
  passed: number
  current?: boolean
  begun: boolean
  /** Left out where pressing it does nothing. */
  onPress?: () => void
} & Omit<React.ComponentProps<"li">, "onClick">) {
  const name = (
    <>
      <span className="ex-number">{number}</span>
      <span className="ex-reason">
        {over && <b className="app-strong block">{over}</b>}
        {reason && (
          <span data-reason>
            <RichText text={reason} fallback={null} />
          </span>
        )}
      </span>
    </>
  )
  return (
    <li
      {...rest}
      data-begun={begun}
      aria-current={current ? "step" : undefined}
      className={cn("ex-row", begun && "ex-begun")}
    >
      <i aria-hidden="true" className="ex-passed">
        <b style={{ height: `${passed * 100}%` }} />
      </i>
      {onPress ? (
        <button type="button" className="ex-name" onClick={onPress}>
          <span className="sr-only">الخطوة </span>
          {name}
        </button>
      ) : (
        <div className="ex-name">{name}</div>
      )}
      <div
        className="ex-writing"
        aria-hidden={!begun || undefined}
        style={{ visibility: begun ? undefined : "hidden" }}
      >
        {children}
      </div>
    </li>
  )
}

/**
 * Shows a line up to where the pen is. A formula appears piece after piece as
 * KaTeX splits it, sign after sign, in the order it is read even over two lines;
 * a line of words comes up as a whole.
 */
export function Writing({
  share,
  children,
}: {
  share: number
  children: React.ReactNode
}) {
  const line = useRef<HTMLDivElement>(null)
  const [words, setWords] = useState(true)
  useLayoutEffect(() => {
    const formula = line.current?.querySelector<HTMLElement>("[data-formula]")
    setWords(!formula)
    const pieces =
      formula?.querySelectorAll<HTMLElement>(
        ".katex-base > :not(.katex-strut)",
      ) ?? []
    // The last piece comes with the end: a line that looks whole is whole.
    const shown = Math.floor(share * pieces.length)
    for (const [index, piece] of pieces.entries())
      piece.style.visibility = index < shown ? "" : "hidden"
  }, [share])
  return (
    <div
      ref={line}
      className="min-w-0"
      // Pale until it is whole: «r = 6» of «r = 6 + x» reads like a full line.
      style={{ opacity: share === 1 ? undefined : words ? share / 2 : 0.5 }}
    >
      {children}
    </div>
  )
}

/** The step's own place on the page, when its text is not to be relied on. */
export function StepPicture({ id, reading }: { id: string; reading: Reading }) {
  const placed = reading.get(id)
  return placed ? (
    <PrintedRegion page={placed.page} box={placed.element.bbox} />
  ) : (
    <Unsettled />
  )
}
