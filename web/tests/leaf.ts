import { expect, type Page } from "@playwright/test"

// What must hold on a page of the book with its layer (D253, D257), read from
// the screen and from what the made-up page prints where.

export const small = (page: Page) => (page.viewportSize()?.width ?? 0) <= 860
export const leaf = (page: Page) => page.locator("[data-leaf]")

/** The picture is here, and the fonts. */
export async function drawn(page: Page) {
  await expect(page.locator("[data-page-image]")).toBeAttached()
  await page.evaluate(async () => {
    const source = document.querySelector("[data-page-image]")
    const image = new Image()
    image.src = source?.getAttribute("href") ?? ""
    await image.decode()
    await document.fonts.ready
  })
}

/** Ours over the print, over each other, and further from its question than it should be. */
export async function layer(page: Page, book: string, sheet: number) {
  await drawn(page)
  const url = `/api/v1/library/books/${book}/pages/${sheet}`
  return page.evaluate(async (url) => {
    const { elements } = await (await fetch(url)).json()
    type Element = {
      id: string
      parent_id: string | null
      type: string
      bbox: [number, number, number, number]
    }
    const parents = new Set(elements.map((one: Element) => one.parent_id))
    const print = (elements as Element[]).filter(
      ({ id, type }) => !parents.has(id) || type === "figure",
    )
    const root = document.querySelector("[data-leaf]") as HTMLElement
    const edge = root.getBoundingClientRect()
    const seen = (query: string) =>
      [...root.querySelectorAll<HTMLElement>(query)]
        .filter((one) => getComputedStyle(one).visibility !== "hidden")
        .map((node) => ({ node, box: node.getBoundingClientRect() }))
    const meet = (a: DOMRect, b: DOMRect) =>
      Math.min(a.right, b.right) - Math.max(a.left, b.left) > 0.5 &&
      Math.min(a.bottom, b.bottom) - Math.max(a.top, b.top) > 0.5

    const tall = Number(
      root.querySelector("[data-page-image]")?.getAttribute("height"),
    )
    const slices = [
      ...root.querySelectorAll<SVGSVGElement>("svg.bk-slice"),
    ].map((one) => ({
      box: one.getBoundingClientRect(),
      view: one.viewBox.baseVal,
    }))
    /** The part of the page under something of ours, if there is any. */
    const under = (box: DOMRect) =>
      slices.flatMap(({ box: slice, view }) => {
        if (!meet(box, slice)) return []
        const x = (at: number) =>
          (view.x + ((at - slice.left) / slice.width) * view.width) / 1000
        const y = (at: number) =>
          (view.y + ((at - slice.top) / slice.height) * view.height) / tall
        return [
          {
            left: x(Math.max(box.left, slice.left)),
            right: x(Math.min(box.right, slice.right)),
            top: y(Math.max(box.top, slice.top)),
            bottom: y(Math.min(box.bottom, slice.bottom)),
          },
        ]
      })
    const inked = (box: DOMRect) =>
      under(box).some((part) =>
        print.some(
          ({ bbox: [x0, y0, x1, y1] }) =>
            Math.min(part.right, x1) - Math.max(part.left, x0) > 0.001 &&
            Math.min(part.bottom, y1) - Math.max(part.top, y0) > 0.001,
        ),
      )
    /** Where a row of the page is on the screen, in the column of `x`. */
    const screenY = (x: number, y: number) => {
      const found = slices.find(
        ({ view }) =>
          x * 1000 >= view.x &&
          x * 1000 <= view.x + view.width &&
          y * tall >= view.y - 0.5 &&
          y * tall <= view.y + view.height + 0.5,
      )
      return found
        ? found.box.top +
            ((y * tall - found.view.y) / found.view.height) * found.box.height
        : Number.NaN
    }

    const doors = seen("[data-open]")
    const ours = [
      ...doors,
      ...seen("[data-show], [data-more], [data-all], [data-stay], [data-name]"),
      ...seen("[data-leaf=whole] [data-blurred]"),
    ]
    const pairs = [...root.querySelectorAll<HTMLElement>("[data-pair]")]
    return {
      ids: pairs.map(({ dataset }) => dataset.pair?.split("/")[2]),
      doors: doors.length,
      least: Math.min(
        ...doors.map(({ box }) => Math.min(box.width, box.height)),
      ),
      onPrint: ours
        .filter(({ box }) => inked(box))
        .map(({ node }) => node.ariaLabel ?? node.textContent),
      overlapping: ours.filter((one, at) =>
        ours.some((other, index) => index !== at && meet(one.box, other.box)),
      ).length,
      outside: ours.filter(
        ({ box }) => box.left < edge.left || box.right > edge.right,
      ).length,
      // From the bottom of the buttons to the top of their print, in pixels.
      away: pairs.map((pair) => {
        const own = elements.find(
          ({ id }: Element) => id === pair.dataset.pair,
        ) as Element
        const [x0, , x1] = own.bbox
        // A box made up here can begin over the first line printed in it.
        const inside = ({ id }: Element): boolean =>
          id === own.id || id.startsWith(`${own.id}.`)
        const y0 = Math.min(...print.filter(inside).map(({ bbox }) => bbox[1]))
        const button = pair.firstElementChild?.getBoundingClientRect()
        return screenY((x0 + x1) / 2, y0) - (button?.bottom ?? 0)
      }),
      sideways: document.documentElement.scrollWidth - innerWidth,
    }
  }, url)
}
