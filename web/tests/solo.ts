import type { Page } from "@playwright/test"

/**
 * The rule of D271, on a screen of `Solo` (components/subjects/title.tsx): the
 * content begins at the gutter of the panel, nothing narrow stands between the
 * two, and the filled key is in the line over it. Empty where all of it holds.
 */
export const soloFaults = (page: Page) =>
  page.evaluate(() => {
    const found: string[] = []
    const main = document.querySelector<HTMLElement>(".sj-solo > main")
    const root = document.querySelector<HTMLElement>(".app-root")
    if (!main || !root) return found
    const wide = innerWidth > 860
    const style = getComputedStyle(root)
    const side = Number.parseFloat(style.paddingInlineStart) || 0
    const gutter = Number.parseFloat(style.getPropertyValue("--m"))
    const room = innerWidth - side
    const edge = innerWidth - side - gutter - Math.max(0, (room - 1368) / 2)
    const near = (one: number, other: number) => Math.abs(one - other) <= 1.5

    // What is as tall as a card, and not a word or a key of the line over it.
    const blocks = [main, ...main.querySelectorAll(":scope > *")]
    for (const block of blocks) {
      const box = block.getBoundingClientRect()
      if (box.height === 0) continue
      if (!near(box.right, edge))
        found.push(
          `begins at ${box.right}, and not at ${edge}: ${block.className}`,
        )
      if (box.width < Math.min(360, innerWidth - 2 * gutter))
        found.push(`narrow: ${box.width} ${block.className}`)
    }
    if (document.querySelector(".app-panel, .app-lead"))
      found.push("a card of facts is back")

    const key = document.querySelector(".app-key-main")
    if (key) {
      const top = key.getBoundingClientRect().top + scrollY
      // The strip of the index is the line right under its name.
      const low = key.closest(".bk-strip") ? 140 : 84
      if (wide && top > low) found.push(`the filled key is at ${top}`)
      const body = main.querySelector(
        ".app-sheet, [data-contents], [data-leaf]",
      )
      if (body && !(key.compareDocumentPosition(body) & 4))
        found.push("the filled key comes after the content")
    }
    if (document.documentElement.scrollWidth > innerWidth)
      found.push("scrolls sideways")
    return found
  })
