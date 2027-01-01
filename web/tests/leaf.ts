import { expect, type Page } from "@playwright/test"

// What must hold on a page of the open book (D255, D257, D267): the keys of
// everything on it, and where the made-up page is printed under them.

export const small = (page: Page) => (page.viewportSize()?.width ?? 0) <= 860
/** The page the address names. Another can lie open beside it. */
export const leaf = (page: Page) => page.locator("[data-leaf]")
export const sheet = (page: Page, number: number) =>
  page.locator(`[data-shown] [data-page="${number}"]`)
/** «2,3» */
export const openPages = (page: Page) =>
  page.locator("[data-spread]").getAttribute("data-open-pages")
export const expectOpen = (page: Page, pages: string) =>
  expect(page.locator("[data-spread]:not([data-turning])")).toHaveAttribute(
    "data-open-pages",
    pages,
  )

/** The pictures are here with their keys, the fonts too, and nothing is turning. */
export async function drawn(page: Page) {
  await expect(page.locator("[data-shown] [data-page]").first()).toBeAttached()
  await expect(
    page.locator("[data-shown] [data-page]:not([data-settled])"),
  ).toHaveCount(0)
  await expect(page.locator("[data-turning]")).toHaveCount(0)
  await page.evaluate(() => document.fonts.ready)
}

/** The keys of one page: over print, over each other, or off the page. */
export async function layer(page: Page, number: number) {
  await drawn(page)
  return page.evaluate((number) => {
    const root = document.querySelector(
      `[data-shown] [data-page="${number}"]`,
    ) as HTMLElement
    const edge = root.getBoundingClientRect()
    const image = root.querySelector("[data-page-image]") as HTMLImageElement
    const canvas = document.createElement("canvas")
    canvas.width = image.naturalWidth
    canvas.height = image.naturalHeight
    const drawing = canvas.getContext("2d", { willReadFrequently: true })
    if (!drawing) throw new Error("no canvas")
    drawing.drawImage(image, 0, 0)
    const { data } = drawing.getImageData(0, 0, canvas.width, canvas.height)

    /** The pieces of the picture on the screen, and what each shows of it. */
    const whole = { x: 0, y: 0, width: edge.width, height: edge.height }
    const pieces = root.querySelectorAll<SVGSVGElement>("svg.rd-slice")
    const slices = pieces.length
      ? [...pieces].map((one) => ({
          box: one.getBoundingClientRect(),
          view: one.viewBox.baseVal as unknown as typeof whole,
        }))
      : [{ box: edge, view: whole }]
    const tall =
      (edge.width * image.naturalHeight) / image.naturalWidth / edge.width
    /** How many dark pixels of the page lie under a box on the screen. */
    const inked = (box: DOMRect) => {
      let found = 0
      for (let y = box.top + 0.5; y < box.bottom; y += 1)
        for (let x = box.left + 0.5; x < box.right; x += 1) {
          const slice = [...slices]
            .reverse()
            .find(
              ({ box: one }) =>
                x >= one.left &&
                x < one.right &&
                y >= one.top &&
                y < one.bottom,
            )
          if (!slice) continue
          const { box: one, view } = slice
          const at = (from: number, size: number, part: number) =>
            from + size * part
          const across =
            at(view.x, view.width, (x - one.left) / one.width) / edge.width
          const down =
            at(view.y, view.height, (y - one.top) / one.height) /
            (edge.width * tall)
          const pixel =
            (Math.floor(down * canvas.height) * canvas.width +
              Math.floor(across * canvas.width)) *
            4
          if (data[pixel] < 205) found += 1
        }
      return found
    }
    const meet = (a: DOMRect, b: DOMRect) =>
      Math.min(a.right, b.right) - Math.max(a.left, b.left) > 0.5 &&
      Math.min(a.bottom, b.bottom) - Math.max(a.top, b.top) > 0.5
    const ours = [
      ...root.querySelectorAll<HTMLElement>(
        ".rd-key, .rd-link, .rd-keys b, .rd-across b, [data-stay]",
      ),
    ].map((node) => ({ node, box: node.getBoundingClientRect() }))
    const keys = ours.filter(({ node }) => node.matches(".rd-key"))
    const few = (query: string) =>
      [...root.querySelectorAll<HTMLElement>(query)].map(
        ({ dataset }) =>
          (dataset.pair ?? dataset.rest ?? "").split("/").at(-1) as string,
      )
    return {
      pairs: few("[data-pair]"),
      helped: few("[data-rest]"),
      keys: keys.length,
      least: [
        Math.min(...keys.map(({ box }) => box.width)),
        Math.min(...keys.map(({ box }) => box.height)),
      ],
      onPrint: ours
        .filter(({ box }) => inked(box) > 0)
        .map(({ node }) => node.ariaLabel ?? node.textContent),
      overlapping: ours
        .filter((one, at) =>
          ours.some((other, index) => index > at && meet(one.box, other.box)),
        )
        .map(({ node }) => node.ariaLabel ?? node.textContent),
      outside: ours.filter(
        ({ box }) =>
          box.left < edge.left - 0.5 ||
          box.right > edge.right + 0.5 ||
          box.top < edge.top - 0.5 ||
          box.bottom > edge.bottom + 0.5,
      ).length,
      sideways: document.documentElement.scrollWidth - innerWidth,
    }
  }, number)
}
