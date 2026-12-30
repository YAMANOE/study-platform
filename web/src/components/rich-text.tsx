import type * as React from "react"
import { useLayoutEffect, useMemo, useRef, useState } from "react"

import { typeset } from "@/components/formula"

/**
 * Book text with its maths typeset. Each formula runs left to right and is
 * isolated from the Arabic around it (DESIGN.md section 2). A formula KaTeX
 * cannot read is never shown broken: `fallback` takes the place of the text.
 */
export function RichText({
  text,
  fallback,
  className,
}: {
  text: string
  fallback: React.ReactNode
  className?: string
}) {
  const pieces = useMemo(() => text.split("$"), [text])
  const html = useMemo(() => {
    // An even count means an unclosed formula.
    if (pieces.length % 2 === 0) return undefined
    try {
      return pieces.map((piece, index) => (index % 2 ? typeset(piece) : ""))
    } catch {
      return undefined
    }
  }, [pieces])
  if (!html)
    return (
      <div data-math-error className={className}>
        {fallback}
      </div>
    )

  if (pieces.length === 3 && !pieces[0].trim() && !pieces[2].trim())
    return (
      <div className={className}>
        <Line html={html[1]} />
      </div>
    )

  // The signs touching a formula stay on its line: «و$x$»، «($x$)».
  const words = [...pieces]
  const formulas = pieces.flatMap((_, index) => {
    if (index % 2 === 0) return []
    const lead = words[index - 1].match(/(?:^|\s)(\S{1,2})$/)?.[1] ?? ""
    const trail = words[index + 1].match(/^[^\s\p{L}\d]{1,3}/u)?.[0] ?? ""
    words[index - 1] = words[index - 1].slice(0, -lead.length || undefined)
    words[index + 1] = words[index + 1].slice(trail.length)
    return [{ index, lead, trail }]
  })
  return (
    <div className={className}>
      {words[0]}
      {formulas.map(({ index, lead, trail }) => (
        <span key={index}>
          <span className="whitespace-nowrap">
            {lead}
            <Inline html={html[index]} />
            {trail}
          </span>
          {words[index + 1]}
        </span>
      ))}
    </div>
  )
}

/** A formula among words. One wider than the line gets a line of its own. */
function Inline({ html }: { html: string }) {
  const node = useRef<HTMLElement>(null)
  const [wide, setWide] = useState(false)
  // biome-ignore lint/correctness/useExhaustiveDependencies: measured anew for another formula.
  useLayoutEffect(() => {
    const formula = node.current
    if (!formula) return
    // Against the line and not against itself: until the maths fonts arrive a
    // short one sticks out of its own box, and would stay on its own line.
    const line = formula.closest("div")
    const measure = () => {
      if (line?.clientWidth && formula.scrollWidth > line.clientWidth + 1)
        setWide(true)
    }
    return onSize(formula, measure)
  }, [html, wide])
  if (wide)
    return (
      <span className="block whitespace-normal">
        <Line html={html} />
      </span>
    )
  return (
    <bdi
      ref={node}
      dir="ltr"
      // The padding keeps fractions on neighbouring lines apart.
      className="inline-block max-w-full py-1 whitespace-normal"
      // biome-ignore lint/security/noDangerouslySetInnerHtml: KaTeX output; it escapes its input and `trust` is off.
      dangerouslySetInnerHTML={{ __html: html }}
    />
  )
}

/** A long piece shrinks this much and no more: past it the formula scrolls. */
const SMALLEST = 0.8
/** In pixels: never smaller than the smallest text of the app. */
const LEAST = 14

/**
 * A formula on a line of its own. What cannot break and still does not fit
 * scrolls sideways in its own box, and a line under it says so.
 */
function Line({ html }: { html: string }) {
  const node = useRef<HTMLElement>(null)
  const [more, setMore] = useState(false)
  // biome-ignore lint/correctness/useExhaustiveDependencies: measured anew for another formula.
  useLayoutEffect(() => {
    const box = node.current
    if (!box) return
    return onSize(box, () => {
      const over = () => box.scrollWidth > box.clientWidth + 1
      box.style.fontSize = ""
      const ratio = box.clientWidth / box.scrollWidth
      const size = Number.parseFloat(getComputedStyle(box).fontSize)
      const smallest = Math.min(1, Math.max(SMALLEST, LEAST / size))
      if (over()) box.style.fontSize = `${Math.max(ratio * 0.98, smallest)}em`
      // A smaller size can move the breaks, so the first guess may not do.
      if (over()) box.style.fontSize = `${smallest}em`
      setMore(over())
    })
  }, [html])
  return (
    <>
      <bdi
        ref={node}
        dir="ltr"
        data-formula
        data-scrolls={more || undefined}
        // Reached by the keyboard, whose arrows then scroll it.
        tabIndex={more ? 0 : undefined}
        className="block overflow-x-auto overflow-y-hidden py-1 whitespace-normal"
        // biome-ignore lint/security/noDangerouslySetInnerHtml: KaTeX output, as above.
        dangerouslySetInnerHTML={{ __html: html }}
      />
      {more && (
        <ScrollHint>المعادلة أطول من الشاشة. اسحبها لتشوف باقيها.</ScrollHint>
      )}
    </>
  )
}

export function ScrollHint({ children }: { children: string }) {
  return (
    <span
      data-scroll-hint
      className="flex items-center gap-1.5 pb-1 text-meta text-ink-secondary"
    >
      <svg
        aria-hidden="true"
        width="20"
        height="20"
        viewBox="0 0 24 24"
        fill="none"
        stroke="currentColor"
        strokeWidth="2"
        strokeLinecap="round"
        strokeLinejoin="round"
        className="flex-none"
      >
        <path d="M7 8l-4 4 4 4M17 8l4 4-4 4M3 12h18" />
      </svg>
      {children}
    </span>
  )
}

/** Runs now, when the maths fonts arrive, and at every change of width. */
export function onSize(node: HTMLElement, measure: () => void) {
  let width = -1
  const observer = new ResizeObserver(() => {
    if (node.clientWidth === width) return
    width = node.clientWidth
    measure()
  })
  measure()
  // The fonts come with the first formula and change its width.
  document.fonts.ready.then(measure)
  observer.observe(node)
  return () => observer.disconnect()
}
