import { randomUUID } from "node:crypto"
import { expect, type Page, test } from "@playwright/test"
import { smallTargets } from "./keys"
import { call, makeAccount, subscribe } from "./student"

// «خطتي» against the stub, before there is a plan. The plan itself is in
// planner.spec.ts.
test.skip(!!process.env.API_PROXY_TARGET, "needs the stub's book")

const heading = (page: Page) => page.getByRole("heading", { level: 1 })
const days = (page: Page) => page.locator("[data-day]")

async function signUp(page: Page) {
  await makeAccount(page, `l_${randomUUID().replaceAll("-", "").slice(0, 12)}`)
  await subscribe(page)
}

/** An example or a question of the page, the first one there is. */
async function stopAt(page: Page, number: number, view: string | null) {
  const { body } = await call(
    page,
    "GET",
    `library/books/TEST_SE1/pages/${number}`,
  )
  const found = body.elements.find(
    ({ type }: { type: string }) => type === "question",
  )
  const { status } = await call(page, "PUT", "practice/book-place", {
    book_id: "TEST_SE1",
    page: number,
    activity_id: view && found.id,
    view,
  })
  expect(status).toBe(200)
}

async function check(page: Page, name: string) {
  await page.evaluate(() => document.fonts.ready)
  const problems = await page.evaluate(() => {
    const found: string[] = []
    const root = document.documentElement
    if (root.scrollWidth > root.clientWidth) found.push("scrolls sideways")
    if (document.querySelectorAll("h1").length !== 1) found.push("not one h1")
    if (document.querySelectorAll(".app-key-main").length !== 1)
      found.push("not one main key")
    // Nothing on the screen may pass for a task or an hour of one.
    const words = document.querySelector("main")?.textContent ?? ""
    if (/\d\d:\d\d|دقيقة/.test(words)) found.push("an invented time")
    return found
  })
  problems.push(...(await smallTargets(page, "a, button, summary")))
  expect(problems).toEqual([])
  await page.screenshot({
    path: `.screenshots/plan-${name}-${test.info().project.name}.png`,
    fullPage: true,
  })
}

test("no plan: the day says so and the books stay open", async ({ page }) => {
  await signUp(page)
  await page.goto("/today")
  await expect(heading(page)).toHaveText("اليوم")
  await expect(page.locator("[data-no-plan]")).toContainText(
    "لا خطة بعد، وكتبك مفتوحة.",
  )
  // Both keys do what they say. What they lead to is in planner.spec.ts.
  await expect(page.getByRole("link", { name: "أنشئ خطتي" })).toHaveAttribute(
    "href",
    "/arrange",
  )
  await expect(
    page.getByRole("button", { name: "أضف مهمة بيدك" }),
  ).toBeEnabled()
  await check(page, "day-empty")
  await page.getByRole("link", { name: "افتح موادي" }).click()
  await expect(page).toHaveURL("/subjects")
})

test("a day of the week, the weeks beside it, and the way back", async ({
  page,
}) => {
  // Thursday. The stub's own clock is not asked.
  await page.clock.setFixedTime(new Date("2026-12-31T10:00:00+03:00"))
  await signUp(page)
  await page.goto("/today")
  await expect(page.getByText("الخميس 31 كانون الأول")).toBeVisible()
  await expect(days(page).locator("b")).toHaveText([
    "27",
    "28",
    "29",
    "30",
    "31",
    "1",
    "2",
  ])
  await days(page).last().click()
  await expect(page).toHaveURL("/today?day=2027-01-02")
  await expect(heading(page)).toHaveText("السبت")
  await expect(days(page).last()).toHaveAttribute("aria-current", "page")

  await expect(page.locator("[data-day][aria-current]")).toHaveCount(1)

  const view = page.getByRole("navigation", { name: "العرض" })
  await view.getByRole("link", { name: "أسبوع" }).click()
  await expect(page).toHaveURL("/week")
  await expect(view.locator("[aria-current=page]")).toHaveText("أسبوع")
  await check(page, "week-empty")
  await page.getByRole("link", { name: "الأسبوع التالي" }).click()
  await expect(days(page).locator("b")).toHaveText([
    "3",
    "4",
    "5",
    "6",
    "7",
    "8",
    "9",
  ])
  await days(page).first().click()
  await expect(heading(page)).toHaveText("الأحد")
  await page.goto("/today?day=2027-02-31")
  await expect(heading(page)).toHaveText("اليوم")
})

test("where the student stopped leads the day, on the real page", async ({
  page,
}) => {
  await signUp(page)
  await stopAt(page, 6, "question")
  await page.goto("/today")
  const panel = page.getByRole("region", { name: "التالي" })
  await expect(panel).toContainText("توقفت هنا")
  await check(page, "day-stopped")
  await page.getByRole("link", { name: "تفاصيل ما تركته" }).click()
  await expect(page).toHaveURL("/left/TEST_SE1")

  // A piece of the page itself, from the library (D255).
  const figure = page.locator("[data-left-page]")
  const picture = figure.locator("img")
  await expect(picture).toHaveAttribute("src", /\/library\/.+6/)
  await expect
    .poll(() => picture.evaluate((node: HTMLImageElement) => node.naturalWidth))
    .toBeGreaterThan(100)
  await expect(figure.locator("figcaption")).toContainText("من كتابك، صفحة")
  await expect(page.locator("main")).not.toContainText("رسم للتوضيح")
  await check(page, "left")
  await page.getByRole("link", { name: "كمّل من مكانك" }).click()
  await expect(page).toHaveURL(/\/book\/TEST_SE1\/6/)
})

test("a whole page when nothing was open on it, and no page without a place", async ({
  page,
}) => {
  await signUp(page)
  await stopAt(page, 6, null)
  await page.goto("/left/TEST_SE1")
  await expect(page.locator("[data-left-page] img")).toBeVisible()
  await check(page, "left-page")
  await page.goto("/left/TEST_WB1")
  await expect(page).toHaveURL("/today")
})

test("by keyboard: the tabs, the view, the blue key", async ({ page }) => {
  await signUp(page)
  await page.goto("/today")
  await expect(heading(page)).toBeVisible()
  const order: string[] = []
  for (let step = 0; step < 26; step++) {
    await page.keyboard.press("Tab")
    order.push(
      await page.evaluate(
        () => document.activeElement?.textContent?.trim() ?? "",
      ),
    )
  }
  const at = (name: string) => order.findIndex((one) => one.includes(name))
  // The panel comes first. On a phone its places are at the foot of the page.
  expect(order.indexOf("لوحتي")).toBeGreaterThanOrEqual(0)
  expect(order.indexOf("خطتي")).toBe(order.indexOf("لوحتي") + 1)
  if (test.info().project.name === "desktop")
    expect(at("أسبوع")).toBeGreaterThan(at("تقدّمي"))
  expect(at("افتح موادي")).toBeGreaterThan(at("أسبوع"))
})

test.describe("less motion", () => {
  test.use({ contextOptions: { reducedMotion: "reduce" } })

  test("nothing moves on its own", async ({ page }) => {
    await signUp(page)
    for (const path of ["/", "/today", "/week", "/progress"]) {
      await page.goto(path)
      await expect(heading(page)).toBeVisible()
      expect(await page.evaluate(() => document.getAnimations().length)).toBe(0)
    }
  })
})
