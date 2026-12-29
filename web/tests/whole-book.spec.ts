import { randomUUID } from "node:crypto"
import { expect, type Page, test } from "@playwright/test"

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
  await openAs(page, "/book/TEST_H11/3")
  const button = page.getByRole("button", {
    name: "أجزاء الرسمة، خريطة تجريبية",
  })
  // The one crowded figure. The plain drawings beside it have no button.
  await expect(page.locator("[data-open=parts]")).toHaveCount(1)
  expect((await button.boundingBox())?.height).toBeGreaterThanOrEqual(44)
  await button.click()
  await expect(button).toHaveAttribute("aria-expanded", "true")
  await expect(page).toHaveURL(/open=f1$/)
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
  await expect(panel(page).getByRole("heading", { level: 2 })).toHaveText(
    "بلدة 7",
  )
  await expect(parts(page)).toHaveCount(14)
  await expect(
    page.locator('[data-spot-box$="/f1.t7"] button'),
  ).toHaveAttribute("aria-expanded", "true")
  expect(await sideways(page)).toBeLessThanOrEqual(0)

  await page.goto("/book/TEST_H11/3?open=f1")
  await button.click()
  await expect(panel(page)).toHaveCount(0)
})

test("a question with a table shows it as a table, a wide one in its own box", async ({
  page,
}) => {
  await openAs(page, "/book/TEST_H11/3?open=q1")
  const table = panel(page).getByRole("table")
  await expect(table).toBeVisible()
  await expect(table).toHaveCSS("direction", "rtl")
  await expect(table.getByRole("columnheader")).toHaveCount(4)
  await expect(table.getByRole("rowheader")).toHaveText("أول")
  await expect(table.locator(".katex").first()).toBeVisible()
  expect(await sideways(page)).toBeLessThanOrEqual(0)
  const hint = panel(page).getByText(
    "الجدول أعرض من الشاشة. اسحبه لتشوف باقيه.",
  )
  await expect(hint).toHaveCount(test.info().project.name === "phone" ? 1 : 0)
  await picture(page, "table")
})

test("options that are drawings show them, beside their letters", async ({
  page,
}) => {
  await openAs(page, "/book/TEST_H11/3?open=q2")
  const options = panel(page).locator("[data-options] > li")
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

test("a test in two columns: buttons under their own question, letters once", async ({
  page,
}) => {
  await openAs(page, "/book/TEST_H11/4")
  await expect(title(page)).toHaveText("اختبار الوحدة")
  await expect(page.locator("[data-split]")).toHaveCount(1)
  const far = await page.evaluate(() => {
    const height = document.querySelector("img")?.offsetHeight ?? 1
    return [...document.querySelectorAll<HTMLElement>("[data-pair]")].map(
      (pair) => {
        const print = document
          .querySelector(`[data-spot-box="${pair.dataset.pair}"]`)
          ?.getBoundingClientRect()
        const own = pair.getBoundingClientRect()
        return {
          id: pair.dataset.pair,
          under: ((own.top - (print?.bottom ?? 0)) / height) * 100,
          beside:
            own.left < (print?.right ?? 0) && own.right > (print?.left ?? 0),
        }
      },
    )
  })
  expect(far).toHaveLength(7)
  for (const { id, under, beside } of far) {
    expect(under, id).toBeLessThan(4)
    expect(beside, id).toBe(true)
  }
  // Every marker is whole: none is cut at the edge of its column.
  for (const marker of await page.locator("[data-spot-box] > svg").all()) {
    const whole = await marker.evaluate((node) => {
      const own = node.getBoundingClientRect()
      const piece = node.closest("[data-spots]")?.getBoundingClientRect()
      return !!piece && own.left >= piece.left && own.right <= piece.right
    })
    expect(whole).toBe(true)
  }
  await picture(page, "test")

  await page.goto("/book/TEST_H11/4?open=pr1.q1")
  await expect(panel(page).locator("[data-options] > li")).toHaveText([
    "أجواب 1",
    "بجواب 2",
  ])
  // Maths in the heading a question stands under is typeset, and said plainly.
  await page.goto("/book/TEST_H11/4?open=q7")
  const name = panel(page).getByRole("heading", { level: 2 })
  await expect(name.locator(".katex")).toBeVisible()
  await expect(
    page.getByRole("button", { name: "MathLab، الصورة: x^2+1=0، السؤال 7" }),
  ).toBeVisible()
})

test("pages in no lesson have a name, and an appendix is only to be read", async ({
  page,
}) => {
  await openAs(page, "/book/TEST_H11/5")
  await expect(title(page)).toHaveText("ملحقات")
  await expect(page.locator("[data-stage] img").first()).toBeVisible()
  await expect(page.locator("[data-spot], [data-open]")).toHaveCount(0)
  await page.goto("/book/TEST_H11/2")
  await expect(title(page)).toHaveText("الوحدة 1 · وحدة الخرائط")
})

test("words over branches are no question, and a box goes on behind the buttons", async ({
  page,
}) => {
  await openAs(page, "/book/TEST_H11/2")
  const ids = () =>
    page
      .locator("[data-pair]")
      .evaluateAll((all) =>
        all.map((one) => (one as HTMLElement).dataset.pair?.split("/")[2]),
      )
  await expect(page.locator("[data-pair]")).toHaveCount(2)
  expect(await ids()).toEqual(["q1.a", "q1.b"])
  // Each has a row of its own, straight under it.
  await expect(page.locator("[data-strip]")).toHaveCount(2)
  const dark = () =>
    page.locator("[data-strip-paper]").evaluateAll((all) =>
      all.map((one) => {
        const canvas = one as HTMLCanvasElement
        const pen = canvas.getContext("2d")
        const at = (x: number) =>
          pen?.getImageData(Math.round(x * canvas.width), 0, 1, 1).data[0]
        return [at(0.925), at(0.5)]
      }),
    )
  // The side of the box, and white where the words were.
  await expect.poll(dark).toEqual([
    [60, 255],
    [60, 255],
  ])
  await page.goto("/book/TEST_H11/2?open=q1.b")
  await expect(panel(page).locator("[data-statement]")).toHaveText(
    /أفسّر ما يأتي:\s*فرع ثانٍ/,
  )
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
