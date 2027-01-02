import { useMemo } from "react"

import { typeset } from "@/components/formula"
import type { Solution } from "@/lib/api"

/**
 * The first line of a solution, there and blurred (D253). It is a picture of
 * the solution and not the solution: nothing reads it out or presses it.
 */
export function Preview({
  solution,
  style,
}: {
  solution: Solution
  style?: React.CSSProperties
}) {
  const text = solution.result ?? solution.steps[0]?.text ?? ""
  const formula = text.split("$")[1]
  const html = useMemo(() => {
    if (!formula) return undefined
    try {
      return typeset(formula)
    } catch {
      return undefined
    }
  }, [formula])
  return (
    <span
      aria-hidden="true"
      inert
      data-blurred
      className="bk-blur"
      style={style}
    >
      {html ? (
        // biome-ignore lint/security/noDangerouslySetInnerHtml: KaTeX output; it escapes its input and `trust` is off.
        <span dir="ltr" dangerouslySetInnerHTML={{ __html: html }} />
      ) : (
        <span>{text.replaceAll("$", "")}</span>
      )}
    </span>
  )
}
