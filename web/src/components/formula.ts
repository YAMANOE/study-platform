import katex from "katex"

/**
 * A formula as HTML that may go on to another line only after a comma between
 * two formulas, before a relation, or before a plus or a minus between two terms. KaTeX alone breaks after any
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
type Break = "item" | "relation" | "term"

function regroup(formula: Element) {
  const bases = [...formula.children].filter((one) =>
    one.classList.contains("katex-base"),
  )
  // A formula with lines of its own is left as it is.
  if (bases.length === 0 || bases.length < formula.children.length) return

  const pieces: { after: Break; nodes: Element[]; struts: Set<Element> }[] = [
    { after: "item", nodes: [], struts: new Set() },
  ]
  let depth = 0
  let listed = false
  for (const base of bases) {
    const strut = base.querySelector(":scope > .katex-strut")
    for (const node of [...base.children]) {
      if (node === strut) continue
      const at =
        depth > 0 || !isInk(node)
          ? undefined
          : listed
            ? "item"
            : breakBefore(node)
      if (isInk(node)) listed = depth === 0 && node.classList.contains("mpunct")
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

  // `a = 1, b = 2` goes on after its comma, and not before its second sign.
  const items: Element[] = []
  let relation: Element | undefined
  for (const { after, nodes, struts } of pieces) {
    if (after === "item") {
      items.push(document.createElement("span"))
      items[items.length - 1].className = "formula-relation"
    }
    if (after !== "term" || !relation) {
      relation = document.createElement("span")
      relation.className = "formula-relation"
      items[items.length - 1].append(relation)
    }
    const piece = document.createElement("span")
    piece.className = "katex-base"
    piece.append(...[...struts].map((one) => one.cloneNode()), ...nodes)
    relation.append(piece)
  }
  bases[0].before(...items)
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
