/** One line of the consent: under a name that opens it, or plain. */
export type ConsentRow = { name?: string; says: string[] }

/** The one line of the text that has no name of its own in it. */
const NOT_SHOWN = /^هذه الصفحة لا تعرض/

/**
 * The words a guardian agrees to, as the API sends them, cut at their own
 * lines: «ماذا نجمع: …» becomes a name and what it says. No word is changed or
 * left out, since the record keeps the same text. A line in no known shape stays
 * in sight as it is.
 */
export function consentRows(text: string): ConsentRow[] {
  return text
    .split("\n")
    .map((line) => line.trim())
    .filter(Boolean)
    .map((line) => {
      const named = /^([^:.،]{2,40}):\s+(.+)$/.exec(line)
      if (named) return { name: named[1], says: sentences(named[2]) }
      if (NOT_SHOWN.test(line))
        return { name: "ماذا لن ترى؟", says: sentences(line) }
      return { says: [line] }
    })
}

const sentences = (words: string) => words.split(/(?<=[.؟!])\s+/)

/** The first parts and the last parts of names that are one name in two words. */
const BEGINS = /^(عبد|أبو|ابو|أم|ام|ابن|بنت)$/
const ENDS = /^(الله|الدين|الإسلام|الاسلام)$/

/** Nothing more of the name is for a page that anyone with the link opens (D272). */
export function firstName(name: string) {
  const [first = "", second] = name.trim().split(/\s+/)
  return second && (BEGINS.test(first) || ENDS.test(second))
    ? `${first} ${second}`
    : first
}
