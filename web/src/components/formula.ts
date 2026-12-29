import katex from "katex"

/**
 * A formula as HTML that may go on to another line only before a relation, or
 * before a plus or a minus between two terms. KaTeX alone breaks after any
 * sign, also inside brackets and in the middle of `2 × (−1)`.
 */
export function typeset(latex: string) {
  const html = katex.renderToString(`\\displaystyle ${latex}`, {
    throwOnError: true,
    strict: "ignore",
  })
  const holder = document.createElement("template")
  holder.innerHTML = html
  for (const formula of holder.content.querySelectorAll(".katex-html"))
    regroup(formula)
  return holder.innerHTML
}

/** Where a piece of the formula may begin on a new line. */
type Break = "relation" | "term"

function regroup(formula: Element) {
  const bases = [...formula.children].filter((one) =>
    one.classList.contains("katex-base"),
  )
  // A formula with lines of its own is left as it is.
  if (bases.length === 0 || bases.length < formula.children.length) return

  const pieces: { after: Break; nodes: Element[]; struts: Set<Element> }[] = [
    { after: "relation", nodes: [], struts: new Set() },
  ]
  let depth = 0
  for (const base of bases) {
    const strut = base.querySelector(":scope > .katex-strut")
    for (const node of [...base.children]) {
      if (node === strut) continue
      const at = depth === 0 ? breakBefore(node) : undefined
      if (at && pieces[pieces.length - 1].nodes.some(isInk))
        pieces.push({ after: at, nodes: [], struts: new Set() })
      if (node.classList.contains("mopen")) depth += 1
      if (node.classList.contains("mclose")) depth = Math.max(depth - 1, 0)
      const piece = pieces[pieces.length - 1]
      piece.nodes.push(node)
      // It holds the line as high as the tallest thing in the piece.
      if (strut) piece.struts.add(strut)
    }
  }

  const relations: Element[] = []
  for (const { after, nodes, struts } of pieces) {
    if (after === "relation" || relations.length === 0) {
      const relation = document.createElement("span")
      relation.className = "formula-relation"
      relations.push(relation)
    }
    const piece = document.createElement("span")
    piece.className = "katex-base"
    piece.append(...[...struts].map((one) => one.cloneNode()), ...nodes)
    relations[relations.length - 1].append(piece)
  }
  bases[0].before(...relations)
  for (const base of bases) base.remove()
}

const isInk = (node: Element) => !node.classList.contains("mspace")

function breakBefore(node: Element): Break | undefined {
  if (node.classList.contains("mrel")) return "relation"
  if (
    node.classList.contains("mbin") &&
    /^[+−±∓]$/.test(node.textContent ?? "")
  )
    return "term"
  return undefined
}
