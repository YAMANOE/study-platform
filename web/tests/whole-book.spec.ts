import { randomUUID } from "node:crypto"
import { expect, type Page, test } from "@playwright/test"
import { expectPlayer } from "./explain"

import { drawn, layer, small } from "./leaf"
import { makeAccount, subscribe } from "./student"

// What whole books bring that one lesson does not: maps, tables, options that
// are drawings, tests in two columns, appendices. All of it on the made-up
// history book in synthetic-book.mjs.
test.skip(!!process.env.API_PROXY_TARGET, "needs the stub's synthetic book")

const panel = (page: Page) => page.locator("[data-panel]")
const parts = (page: Page) => panel(page).locator("[data-part]")
const title = (page: Page) => page.getByRole("heading", { level: 1 })

async function openAs(page: Page, path: string) {
  await makeAccount(
    page,
    `w_${randomUUID().replaceAll("-", "").slice(0, 12)}`,
    { grade: 11 },
  )
  await expect(page).toHaveURL("/")
  await subscribe(page)
  await page.goto(path)
}

const sideways = (page: Page) =>
  page.evaluate(() => document.documentElement.scrollWidth - innerWidth)

async function picture(page: Page, name: string) {
  await page.evaluate(() => document.fonts.ready)
  await page.screenshot({
    path: `.screenshots/whole-${name}-${test.info().project.name}.png`,
    fullPage: true,
  })
}

test("a crowded map: its parts by name, no two alike, each shown on it", async ({
  page,
}) => {
  await openAs(page, "/book/TEST_H11/3")
  const button = page.getByRole("button", {
    name: "أجزاء الرسمة، خريطة تجريبية",
  })
  // The one figure whose parts have names. The plain drawings answer no press.
  await expect(page.locator("[data-shown] [data-spot]")).toHaveCount(1)
  expect((await button.boundingBox())?.height).toBeGreaterThanOrEqual(44)
  await button.click()
  await expect(button).toHaveAttribute("aria-expanded", "true")
  await expect(page).toHaveURL(/open=f1\b/)
  await expect(parts(page)).toHaveCount(14)
  const names = await parts(page).allTextContents()
  expect(new Set(names).size).toBe(14)
  expect(names).toContain("بلدة 1 (1)")
  expect(names).toContain("بلدة 1 (2)")
  // A way on a map is not a straight line, and an axis is known by its letter.
  expect(names).toContain("الخط طريق الجيش")
  expect(names.find((name) => name.startsWith("المحور"))).toContain("x")
  await picture(page, "map")

  await parts(page).filter({ hasText: "بلدة 7" }).click()
  await expect(panel(page).getByRole("heading", { level: 4 })).toHaveText(
    "بلدة 7",
  )
  await expect(parts(page)).toHaveCount(14)
  await expect(parts(page).filter({ hasText: "بلدة 7" })).toHaveAttribute(
    "aria-pressed",
    "true",
  )
  expect(await sideways(page)).toBeLessThanOrEqual(0)

  await page.goto("/book/TEST_H11/3?open=f1")
  await drawn(page)
  await expect(panel(page)).toBeVisible()
  await page.keyboard.press("Escape")
  await expect(panel(page)).toHaveCount(0)
  await expect(button).toBeFocused()
})

test("a question without a video shows its table as a table, a wide one in its own box", async ({
  page,
}) => {
  await openAs(page, "/book/TEST_H11/3?video=q1")
  const shown = page.locator("dialog [data-question]")
  const table = shown.getByRole("table")
  await expect(table).toBeVisible()
  await expect(table).toHaveCSS("direction", "rtl")
  await expect(table.getByRole("columnheader")).toHaveCount(4)
  await expect(table.getByRole("rowheader")).toHaveText("أول")
  await expect(table.locator(".katex").first()).toBeVisible()
  expect(await sideways(page)).toBeLessThanOrEqual(0)
  await expect(
    shown.getByText("الجدول أعرض من الشاشة. اسحبه لتشوف باقيه."),
  ).toHaveCount(test.info().project.name === "phone" ? 1 : 0)
  await picture(page, "table")
})

test("options that are drawings show them, beside their letters", async ({
  page,
}) => {
  await openAs(page, "/book/TEST_H11/3?video=q2")
  const options = page.locator("dialog [data-choice]")
  for (const face of ["video", "mathlab"]) {
    await page.goto(`/book/TEST_H11/3?${face}=q2`)
    await expect(options).toHaveText(["a", "b"])
    for (const index of [0, 1])
      await expect(options.nth(index).locator("img")).toBeVisible()
  }
})

test("the board shows the table and the figure a step points at", async ({
  page,
}) => {
  await openAs(page, "/book/TEST_H11/3?video=ex1")
  await page.getByRole("button", { name: "شغّل الشرح" }).click()
  await expectPlayer(page, "done", 40_000)
  const step = (index: number) => page.locator(`[data-step="${index}"]`)
  await expect(step(1).getByRole("table")).toHaveCSS("direction", "ltr")
  await expect(step(1).getByRole("cell")).toHaveText([/7/, /8/])
  await expect(step(2).getByRole("img")).toBeVisible()

  // A list of formulas goes on to a new line after a comma, never before `=`.
  const starts = await page
    .locator("[data-result] .katex-html")
    .evaluate((formula) => {
      const box = formula.getBoundingClientRect()
      return [...formula.children]
        .filter((item) => item.getBoundingClientRect().left - box.left < 3)
        .map((item) => item.textContent?.trim()[0])
    })
  expect(starts.length).toBeGreaterThan(0)
  expect(starts).not.toContain("=")
  await picture(page, "board")
})

test("a test in two columns: the keys stand with their own questions", async ({
  page,
}) => {
  await openAs(page, "/book/TEST_H11/4")
  await expect(title(page)).toHaveText("اختبار الوحدة")
  const { pairs, onPrint, overlapping } = await layer(page, 4)
  if (!small(page))
    // The right column is read first, from its top.
    expect(pairs.slice(0, 3)).toEqual(["pr1.q1", "pr1.q2", "pr1.q3"])
  expect({ onPrint, overlapping }).toEqual({ onPrint: [], overlapping: [] })
  const sides = await page
    .locator("[data-shown] [data-page='4'] [data-pair]")
    .evaluateAll((all) =>
      all.map((one) => {
        const key = one.firstElementChild?.getBoundingClientRect()
        const page = one.closest("[data-page]")?.getBoundingClientRect()
        if (!key || !page) return ""
        const right = (key.x - page.x) / page.width > 0.5
        return `${(one as HTMLElement).dataset.pair?.split(".").at(-1)} ${right ? "right" : "left"}`
      }),
    )
  expect(sides.filter((one) => /q[1-6] /.test(one)).sort()).toEqual([
    "q1 right",
    "q2 right",
    "q3 right",
    "q4 left",
    "q5 left",
    "q6 left",
  ])
  // Maths in the heading a question stands under is said plainly.
  await expect(
    page.getByRole("button", { name: "MathLab، الصورة: x^2+1=0، السؤال 7" }),
  ).toBeVisible()
  await picture(page, "test")
})

test("pages in no lesson have a name, and an appendix is only to be read", async ({
  page,
}) => {
  await openAs(page, "/book/TEST_H11/5")
  await expect(title(page)).toHaveText("ملحقات")
  await drawn(page)
  await expect(
    page.locator("[data-leaf] [data-spot], [data-leaf] [data-open]"),
  ).toHaveCount(0)
  await page.goto("/book/TEST_H11/2")
  await expect(title(page)).toHaveText("الوحدة 1 · وحدة الخرائط")
})

test("a phone: the side of a box goes on through the openings", async ({
  page,
}) => {
  test.skip(!small(page), "a computer shows the page as it is")
  await openAs(page, "/book/TEST_H11/2")
  await drawn(page)
  // What is stretched is one blank row of the page, across all of it.
  const papers = await page
    .locator("[data-leaf] svg.rd-slice")
    .evaluateAll((all) =>
      (all as SVGSVGElement[])
        .map(({ viewBox: { baseVal } }) => baseVal)
        .filter(({ height }) => height < 1)
        .map(({ x, y, width }) => ({
          from: x,
          width: width / innerWidth,
          row: y / (innerWidth * 1.4),
        })),
    )
  expect(papers).toHaveLength(2)
  for (const { from, width, row } of papers) {
    expect([from, width]).toEqual([0, 1])
    // Beside the box and over neither of the two lines.
    expect(row).toBeGreaterThan(0.4)
    expect(row > 0.56 && row < 0.58).toBe(false)
    expect(row > 0.64 && row < 0.66).toBe(false)
  }
})

test("the index and the lesson's end lead to what is between the lessons", async ({
  page,
}) => {
  await openAs(page, "/subjects/11/تاريخ الأردن")
  await page.getByRole("link", { name: "فهرس كتاب الطالب" }).click()
  await expect(page).toHaveURL("/book/TEST_H11")
  await expect(page.getByText("اختبار الوحدة").first()).toBeVisible()
  await page.goto("/book/TEST_H11/lesson/3")
  await page.getByRole("link", { name: "التالي: اختبار الوحدة" }).click()
  await expect(page).toHaveURL("/book/TEST_H11/4")
})
