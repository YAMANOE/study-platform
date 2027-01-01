import { randomUUID } from "node:crypto"
import { expect, type Page, test } from "@playwright/test"

import { soloFaults } from "./solo"
import { call, makeAccount, subscribe } from "./student"

// No card of facts between the panel and the content (D271): the index of a
// book, the lesson's end, its summary and «اختبر نفسك», at each width, in both
// looks, with the panel open and folded.
test.skip(!!process.env.API_PROXY_TARGET, "needs the stub's synthetic book")
test.use({ reducedMotion: "reduce" } as object)

const END = "/book/TEST_SE1/lesson/1"
const SCREENS = [
  "/book/TEST_SE1",
  "/book/TEST_H11",
  END,
  `${END}/summary`,
  `${END}/summary?view=map`,
  `${END}/test`,
]

async function enter(page: Page) {
  await makeAccount(page, `s_${randomUUID().replaceAll("-", "").slice(0, 12)}`)
  await subscribe(page)
  await call(page, "PUT", "practice/book-place", {
    book_id: "TEST_SE1",
    page: 3,
    activity_id: null,
    view: null,
  })
}

test("the content begins beside the panel, and the filled key is over it", async ({
  page,
}) => {
  test.setTimeout(120_000)
  await enter(page)
  const phone = (page.viewportSize()?.width ?? 0) <= 860
  for (const width of phone ? [390, 360] : [1280, 1024, 1920])
    for (const look of ["light", "dark"])
      for (const panel of phone ? ["open"] : ["open", "folded"]) {
        await page.setViewportSize({ width, height: 820 })
        await page.evaluate(
          ([look, panel]) => {
            localStorage.setItem("look", look)
            localStorage.setItem("panel", panel)
          },
          [look, panel],
        )
        for (const path of SCREENS) {
          await page.goto(path)
          await expect(page.locator(".sj-solo > main")).toBeVisible()
          expect
            .soft(await soloFaults(page), `${path} ${width} ${look} ${panel}`)
            .toEqual([])
        }
      }
})

test("the rule notices a card that comes back", async ({ page }) => {
  await enter(page)
  await page.goto(END)
  await expect(page.locator(".sj-solo > main")).toBeVisible()
  expect(await soloFaults(page)).toEqual([])
  await page.evaluate(() => {
    const card = document.createElement("section")
    card.style.cssText = "width: 272px; height: 300px; float: inline-start"
    document.querySelector(".sj-solo > main")?.prepend(card)
  })
  expect(await soloFaults(page)).toContainEqual(
    expect.stringMatching(/^narrow: 272/),
  )
})

test("the keyboard goes through the line first, and then the content", async ({
  page,
}) => {
  await enter(page)
  const phone = (page.viewportSize()?.width ?? 0) <= 860
  /** The names of what Tab stops at, from the name of the screen on. */
  const stops = async (count: number) => {
    await page.locator("h1").focus()
    await page.locator("h1").press("Shift+Tab")
    const names: string[] = []
    for (let at = 0; at < count; at++) {
      names.push(
        await page.evaluate(() => {
          const one = document.activeElement
          return one?.getAttribute("aria-label") ?? one?.textContent ?? ""
        }),
      )
      await page.keyboard.press("Tab")
    }
    return names
  }
  await page.goto("/book/TEST_SE1")
  const other = "فهرس كتاب التمارين"
  const strip = [
    "كمّل من مكانكصفحة 13",
    "رقم الصفحة المطبوع على صفحة الكتاب",
    "افتحها",
  ]
  expect(await stops(6)).toEqual([
    "ارجع إلى الرياضيات",
    ...(phone ? [] : [other]),
    "ابحث في الكتابين",
    ...strip,
    ...(phone ? [other] : []),
  ])
  await page.goto(END)
  expect((await stops(3)).slice(0, 2)).toEqual([
    "ارجع إلى الكتاب",
    "الدرس التالي: درس تالٍ",
  ])
  await page.goto(`${END}/test`)
  expect(await stops(3)).toEqual([
    "ارجع إلى ختام الدرس",
    "ابدأ من صفحة 11",
    "صفحة 11",
  ])
})
