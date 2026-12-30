import { randomUUID } from "node:crypto"
import { expect, type Page, test } from "@playwright/test"

import { drawn, layer } from "./leaf"
import { subscribe } from "./student"

// What whole books bring that one lesson does not: maps, tables, options that
// are drawings, tests in two columns, appendices. All of it on the made-up
// history book in synthetic-book.mjs.
test.skip(!!process.env.API_PROXY_TARGET, "needs the stub's synthetic book")

const panel = (page: Page) => page.locator("[data-panel]")
const parts = (page: Page) => panel(page).locator("[data-part]")
const title = (page: Page) => page.getByRole("heading", { level: 1 })

async function openAs(page: Page, path: string) {
  await page.goto("/signup")
  await page.getByLabel("اسمك").fill("أحمد")
  await page.getByRole("radio", { name: "الحادي عشر" }).check()
  await page
    .getByLabel("اسم المستخدم")
    .fill(`w_${randomUUID().replaceAll("-", "").slice(0, 12)}`)
  await page.getByLabel("كلمة المرور", { exact: true }).fill("sunflower")
  await page.getByRole("button", { name: "أنشئ الحساب" }).click()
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
  await openAs(page, "/book/TEST_H11/3?view=larger")
  const button = page.getByRole("button", {
    name: "أجزاء الرسمة، خريطة تجريبية",
  })
  // The one figure whose parts have names. The plain drawings answer no press.
  await expect(page.locator("[data-spot]")).toHaveCount(1)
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
  await button.click()
  await expect(panel(page)).toHaveCount(0)
})

test("a question without a video shows its table as a table, a wide one in its own box", async ({
  page,
}) => {
  await openAs(page, "/book/TEST_H11/3?video=q1")
  const shown = page.locator("dialog [data-statement]")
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
  const options = page.locator("dialog [data-options] > li")
  await expect(options).toHaveCount(2)
  for (const [index, letter] of ["a", "b"].entries()) {
    await expect(options.nth(index)).toHaveText(letter)
    await expect(options.nth(index).getByRole("img")).toBeVisible()
  }
  await page.goto("/book/TEST_H11/3?mathlab=q2")
  await expect(page.locator("[data-figures] img")).toHaveCount(2)
})

test("the board shows the table and the figure a step points at", async ({
  page,
}) => {
  await openAs(page, "/book/TEST_H11/3?video=ex1")
  const slider = page.getByRole("slider")
  await slider.focus()
  await page.keyboard.press("End")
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

test("a test in two columns: each one opens on its own, beside its questions", async ({
  page,
}) => {
  await openAs(page, "/book/TEST_H11/4")
  await expect(title(page)).toHaveText("اختبار الوحدة")
  await expect(page.locator("[data-split]")).toHaveCount(1)
  const { ids, onPrint, overlapping } = await layer(page, "TEST_H11", 4)
  // The right column is read first, from its top.
  expect(ids.slice(0, 3)).toEqual(["pr1.q1", "pr1.q2", "pr1.q3"])
  expect({ onPrint, overlapping }).toEqual({ onPrint: [], overlapping: 0 })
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
  await expect(page.locator("[data-page-image]")).toBeAttached()
  await expect(page.locator("[data-spot], [data-open]")).toHaveCount(0)
  await expect(
    page.getByRole("navigation", { name: "صفحات هذا الجزء" }),
  ).toBeVisible()
  await page.goto("/book/TEST_H11/2")
  await expect(title(page)).toHaveText("الوحدة 1 · وحدة الخرائط")
})

test("the side of a box goes on through the openings", async ({ page }) => {
  await openAs(page, "/book/TEST_H11/2")
  await drawn(page)
  // What is stretched is one blank row of the page, across all of it.
  const papers = await page.locator(".bk-paper").evaluateAll((all) =>
    (all as SVGSVGElement[]).map(({ viewBox: { baseVal } }) => ({
      from: baseVal.x,
      width: baseVal.width,
      row: baseVal.y / 1400,
    })),
  )
  expect(papers).toHaveLength(2)
  for (const { from, width, row } of papers) {
    expect([from, width]).toEqual([0, 1000])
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
  // The cover has the book's own tile.
  await expect(page.locator("[data-other-part]")).toHaveText([
    /^بداية الوحدةصفحة 12$/,
    /^اختبار الوحدةصفحة 14$/,
    /^ملحقاتصفحة 15$/,
  ])
  await expect(page.getByRole("heading", { level: 3 })).toHaveText([
    "الوحدة 1 · وحدة الخرائط",
    "آخر الكتاب",
  ])
  await picture(page, "index")
  await page.goto("/book/TEST_H11/lesson/3")
  await page.getByRole("link", { name: "التالي: اختبار الوحدة" }).click()
  await expect(page).toHaveURL("/book/TEST_H11/4")
})
