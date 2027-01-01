import { randomUUID } from "node:crypto"
import { expect, type Page, test } from "@playwright/test"

import { fillHome } from "./home"
import { call, makeAccount, subscribe } from "./student"

// D271: no card of facts between the side panel and the page. What the page is
// about begins right beside the panel, and its blue key is in the top line.
test.skip(!!process.env.API_PROXY_TARGET, "needs the stub's book and exams")

const MATHS = encodeURIComponent("الرياضيات")

/** An hour with a task in it, so that no screen here is an empty one. */
async function enter(page: Page) {
  await makeAccount(page, `g_${randomUUID().replaceAll("-", "").slice(0, 12)}`)
  await subscribe(page, "pro")
  await fillHome(page)
  const { body: home } = await call(page, "GET", "progress/home")
  const { body: book } = await call(
    page,
    "GET",
    "progress/mistakes?state=active",
  )
  return {
    task: home.today_tasks[1].id as string,
    attempt: home.exams[0].attempt_id as string,
    card: book.mistakes[0].id as string,
  }
}

/** Each screen, what it is about, and where its blue key stands. */
const screens = (ids: Awaited<ReturnType<typeof enter>>) =>
  [
    ["/today", ".pl-hours", ".pl-band"],
    ["/week", ".pl-hours", ".pl-band"],
    [`/task/${ids.task}`, ".pg-card:has([data-left-page])", ".pl-lead"],
    ["/left/TEST_SE1", ".pg-card:has([data-left-page])", ".pl-lead"],
    ["/arrange", ".pl-setup", ".pg-top"],
    ["/progress", ".pg-card:has([data-subject])", ".pg-top"],
    [`/progress/12/${MATHS}`, ".pl-map", ".pg-top"],
    ["/progress/mistakes", ".pg-card:has([data-mistake])", ".pg-top"],
    [
      `/progress/mistakes/${ids.card}`,
      ".pg-card:has([data-exam-figure], .pl-question)",
      ".pg-top",
    ],
    ["/exams", ".pg-card:has([data-exam])", ".pg-top"],
    ["/exams/TEST-UNIT", ".pg-card:has(.xm-facts)", ".pg-top"],
    [`/result/${ids.attempt}`, ".pg-card:has([data-review])", ".pg-top"],
  ] as const

const places = (page: Page, main: string, top: string) =>
  page.evaluate(
    ([main, top]) => {
      const content = document.querySelector(main)
      const keys = [...document.querySelectorAll(".app-key-main")]
      const page = document.querySelector("main")
      if (!content || !page) return { missing: main }
      const box = content.getBoundingClientRect()
      const root = document.querySelector(".app-root") as HTMLElement
      const style = getComputedStyle(root)
      const side = Number.parseFloat(style.getPropertyValue("--side")) || 0
      const gutter = Number.parseFloat(style.getPropertyValue("--m"))
      const found: string[] = []
      for (const one of page.querySelectorAll("*")) {
        const its = one.getBoundingClientRect()
        if (its.width === 0 || content.contains(one) || one.contains(content))
          continue
        // Beside what the page is about, at its height, toward the panel.
        if (
          its.left >= box.right - 1 &&
          its.bottom > box.top + 1 &&
          its.top < box.bottom - 1
        )
          found.push(`beside it: ${one.outerHTML.slice(0, 120)}`)
      }
      return {
        beside: found,
        edge: Math.round(window.innerWidth - side - gutter - box.right),
        width: box.width,
        keys: keys.length,
        keyInTop: !!keys[0]?.closest(top),
        keyBefore: !!(
          keys[0] &&
          keys[0].compareDocumentPosition(content) &
            Node.DOCUMENT_POSITION_FOLLOWING
        ),
        keyAt: keys[0]?.getBoundingClientRect().bottom,
        sideways:
          document.documentElement.scrollWidth -
          document.documentElement.clientWidth,
      }
    },
    [main, top],
  )

test("every screen begins beside the panel, with its key in the top line", async ({
  page,
}) => {
  test.setTimeout(300_000)
  const ids = await enter(page)
  const wide = test.info().project.name === "desktop"
  // At a phone's width there is no panel to fold.
  const looks = wide
    ? ([
        [1280, "open", "light"],
        [1280, "folded", "dark"],
        [1024, "open", "light"],
      ] as const)
    : ([
        [390, "open", "light"],
        [390, "open", "dark"],
      ] as const)
  for (const [width, panel, look] of looks) {
    await page.setViewportSize({ width, height: wide ? 820 : 844 })
    await page.evaluate(
      ([panel, look]) => {
        localStorage.setItem("panel", panel)
        localStorage.setItem("look", look)
      },
      [panel, look],
    )
    for (const [path, main, top] of screens(ids)) {
      const name = `${path} at ${width}, ${panel}, ${look}`
      await page.goto(path)
      await expect(page.locator(main).first(), name).toBeVisible()
      const at = await places(page, main, top)
      expect.soft(at, name).toMatchObject({
        beside: [],
        edge: 0,
        keys: 1,
        keyInTop: true,
        keyBefore: true,
        sideways: 0,
      })
      expect.soft(at.width, name).toBeGreaterThan(wide ? 600 : 340)
      // In sight without a scroll, and above what the page is about.
      expect.soft(at.keyAt, name).toBeLessThan(wide ? 230 : 320)
    }
  }
})

test("from a day to its week only the hours change", async ({ page }) => {
  await enter(page)
  const row = async (path: string) => {
    await page.goto(path)
    const band = page.locator(".pl-band")
    await expect(band.locator(".app-key-main")).toBeVisible()
    return band.evaluate((node) =>
      [node, ...node.querySelectorAll(".pl-lead, .pl-stopped, a")].map(
        (one) => {
          const { x, y, width, height } = one.getBoundingClientRect()
          return [one.textContent, x, y, width, height]
        },
      ),
    )
  }
  expect(await row("/week")).toEqual(await row("/today"))
})
