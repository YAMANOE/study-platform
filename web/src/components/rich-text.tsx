import katex from "katex"
import type * as React from "react"

import { cn } from "@/lib/utils"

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
  const pieces = text.split("$")
  let html: string[]
  try {
    // An even count means an unclosed formula.
    if (pieces.length % 2 === 0) throw new Error("unclosed formula")
    html = pieces.map((piece, index) => (index % 2 ? typeset(piece) : ""))
  } catch {
    return (
      <div data-math-error className={className}>
        {fallback}
      </div>
    )
  }

  if (pieces.length === 3 && !pieces[0].trim() && !pieces[2].trim()) {
    return (
      <div
        ref={fit}
        dir="ltr"
        className={cn("overflow-x-auto overflow-y-hidden py-1", className)}
        // biome-ignore lint/security/noDangerouslySetInnerHtml: KaTeX output; it escapes its input and `trust` is off.
        dangerouslySetInnerHTML={{ __html: html[1] }}
      />
    )
  }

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
            <bdi
              dir="ltr"
              // The padding keeps fractions on neighbouring lines apart.
              className="inline-block max-w-full py-1 whitespace-normal"
              // biome-ignore lint/security/noDangerouslySetInnerHtml: KaTeX output, as above.
              dangerouslySetInnerHTML={{ __html: html[index] }}
            />
            {trail}
          </span>
          {words[index + 1]}
        </span>
      ))}
    </div>
  )
}

/**
 * A formula with one wide fraction cannot wrap. It shrinks to the width of the
 * panel, to 60% at the least (over 14px still), and scrolls beyond that.
 */
function fit(node: HTMLDivElement | null) {
  if (!node) return
  const measure = () => {
    node.style.fontSize = ""
    const ratio = node.clientWidth / node.scrollWidth
    if (ratio < 1) node.style.fontSize = `${Math.max(ratio * 0.98, 0.6)}em`
  }
  measure()
  // The maths fonts arrive with the first formula and change its width.
  document.fonts.ready.then(measure)
  const observer = new ResizeObserver(measure)
  observer.observe(node)
  return () => observer.disconnect()
}

function typeset(latex: string) {
  return katex.renderToString(`\\displaystyle ${latex}`, {
    throwOnError: true,
    strict: "ignore",
  })
}
