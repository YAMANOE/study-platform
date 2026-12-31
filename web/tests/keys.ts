import type { Page } from "@playwright/test"

/**
 * What is too small to press (the keys of styles/app-system.css). The thumb gets 44 on a
 * phone and on every touch screen; with a mouse the keys inside the app are 40.
 * Before the log-in it is 44 everywhere. The invisible `::after` of a chip
 * counts, because it is what the thumb meets (tests/keys.spec.ts presses it).
 */
export const smallTargets = (page: Page, targets: string, except = "") =>
  page.evaluate(
    ([targets, except]) => {
      const thumb = matchMedia("(max-width: 860px), (pointer: coarse)").matches
      const found: string[] = []
      for (const node of document.querySelectorAll(targets)) {
        if (except && node.closest(except)) continue
        const box = node.getBoundingClientRect()
        if (box.width === 0) continue
        const after = getComputedStyle(node, "::after")
        const more = after.position === "absolute" && after.content !== "none"
        const width = Math.max(
          box.width,
          more ? Number.parseFloat(after.width) : 0,
        )
        const height = Math.max(
          box.height,
          more ? Number.parseFloat(after.height) : 0,
        )
        const inside = node.closest(".app-root, .app-inside")
        const least = inside && !thumb ? 40 : 44
        // Heights such as 43.99 are 44 to the eye and to the thumb.
        if (width < least - 0.1 || height < least - 0.1)
          found.push(`small target ${width}x${height}: ${node.outerHTML}`)
      }
      return found
    },
    [targets, except],
  )
