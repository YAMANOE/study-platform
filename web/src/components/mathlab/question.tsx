import { useMemo } from "react"

import { typeset } from "@/components/formula"
import { RichText } from "@/components/rich-text"

/** Letters and signs that only the script of the Quran uses, and its brackets. */
const SCRIPTURE = /[\ufd3e\ufd3f\u06dd\u0671\u06d6-\u06dc\u06de-\u06e8]|ﷺ/

/** Whether every formula of a text can be typeset. */
function isReadable(text: string) {
  const pieces = text.split("$")
  if (pieces.length % 2 === 0) return false
  try {
    for (const [index, piece] of pieces.entries()) if (index % 2) typeset(piece)
    return true
  } catch {
    return false
  }
}

/**
 * Whether the words of a question may be set in type. A verse or a hadith is
 * only ever shown as the book prints it, and so is what cannot be read for sure.
 */
export const canTypeset = (text: string) =>
  !!text.trim() && !SCRIPTURE.test(text) && isReadable(text)

/** The question like a line of a good book: its words, then its formula (D268). */
export function Question({ text, folded }: { text: string; folded: boolean }) {
  const lines = useMemo(() => text.split("\n").filter(Boolean), [text])
  return (
    <div data-typeset className="ml-question">
      {(folded ? lines.slice(-1) : lines).map((line, index) => (
        <RichText key={index} text={line} fallback={line} />
      ))}
    </div>
  )
}
