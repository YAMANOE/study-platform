import { randomUUID } from "node:crypto"
import { expect, type Page, test } from "@playwright/test"

import { fillHome } from "./home"
import { smallTargets } from "./keys"
import { small } from "./leaf"
import { makeAccount, subscribe } from "./student"

// «لوحتي»: the first page after the log-in, its cards and their sheets.
test.skip(!!process.env.API_PROXY_TARGET, "needs the stub's own answers")

const PASSWORD = "sunflower"
const newName = () => `h_${randomUUID().replaceAll("-", "").slice(0, 12)}`
const card = (page: Page, name: string) => page.locator(`[data-card=${name}]`)
const sheet = (page: Page) => page.getByRole("dialog")

async function enter(page: Page, plan?: "basic" | "plus" | "pro") {
  const username = newName()
  await makeAccount(page, username)
  if (plan) await subscribe(page, plan)
  return username
}

async function filled(page: Page, plan: "basic" | "plus" = "plus") {
  await enter(page, plan)
  await fillHome(page)
  await page.goto("/")
  await expect(card(page, "answers")).toBeVisible()
}

async function check(page: Page, name: string) {
  await page.evaluate(() => document.fonts.ready)
  const problems = await page.evaluate(() => {
    const found: string[] = []
    const root = document.documentElement
    if (root.scrollWidth > root.clientWidth) found.push("scrolls sideways")
    if (document.querySelectorAll("h1").length !== 1) found.push("not one h1")
    return found
  })
  // Seven or eight stretches share the width of a phone. The card answers too.
  problems.push(
    ...(await smallTargets(page, "a, button", ".hm-plot, .hm-stretches")),
  )
  expect(problems).toEqual([])
  await page.waitForTimeout(1700) // the charts draw once
  await page.screenshot({
    path: `.screenshots/home-${name}-${test.info().project.name}.png`,
    fullPage: !name.startsWith("sheet"),
  })
}

test("the log-in leads to «لوحتي»", async ({ page }) => {
  const username = await enter(page)
  await page.getByRole("button", { name: "الإعدادات" }).click()
  await page.getByRole("button", { name: "تسجيل الخروج" }).click()
  await expect(page).toHaveURL("/login")
  await page.getByLabel("اسم المستخدم").fill(username)
  await page.getByLabel("كلمة المرور", { exact: true }).fill(PASSWORD)
  await page.getByRole("button", { name: "دخول", exact: true }).click()
  await expect(page).toHaveURL("/")
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("أهلًا أحمد")
  await expect(page).toHaveTitle(/^لوحتي/)
  await expect(
    page.getByRole("navigation", { name: "التنقّل" }).locator("[aria-current]"),
  ).toHaveText("لوحتي")
})

test("a new student sees where to begin, and no empty chart", async ({
  page,
}) => {
  await enter(page, "basic")
  await page.reload()
  await expect(page.getByText("ابدأ من أي صفحة")).toBeVisible()
  await expect(
    page.getByText("لا خطة بعد. الدراسة مفتوحة من دونها."),
  ).toBeVisible()
  await expect(
    page.getByText("تظهر رسوم تقدّمك هنا من أول سؤال تحلّه."),
  ).toBeVisible()
  for (const name of ["answers", "tasks", "books", "exams"])
    await expect(card(page, name)).toHaveCount(0)
  // One book has its cover, and the other a drawn one.
  await expect(page.locator("[data-cover=official] img")).toHaveCount(1)
  await expect(page.locator("[data-cover=drawn]")).toHaveCount(1)
  await check(page, "new")
  await page.getByRole("link", { name: "أنشئ خطتي" }).click()
  await expect(page).toHaveURL("/arrange")
})

test("without a consent the page opens, and says what is needed", async ({
  page,
}) => {
  await enter(page)
  await expect(page.locator("[data-locked=consent_required]")).toBeVisible()
  await expect(page.getByText("ابدأ من أي صفحة")).toBeVisible()
  await check(page, "no-consent")
})

test("the cards show the server's numbers", async ({ page }) => {
  await filled(page)
  await expect(card(page, "stopped")).toContainText("درس تجريبي")
  await expect(card(page, "stopped")).toContainText("الرياضيات، صفحة 13")
  await expect(card(page, "today").getByRole("listitem")).toHaveCount(2)
  await expect(card(page, "today").getByText("أنجزتها")).toHaveCount(1)

  // 5 + 9 + 6 + 12 + 8 + 14 + 10, and 7 + 11 + 3 + 6 + 4 + 9 + 5 before.
  const answers = card(page, "answers")
  await expect(answers.locator(".hm-lead > b")).toHaveText("64")
  await expect(answers).toContainText("19 أكثر من الأسبوع الماضي")
  await expect(answers.locator("[data-point]")).toHaveCount(7)
  await expect(answers.locator("[data-point]").last()).toHaveAccessibleName(
    /^اليوم \d+\/\d+: 5 صحيحة، 1 خطأ$/,
  )
  await answers.getByRole("radio", { name: "8 أسابيع" }).click()
  await expect(answers.locator("[data-point]")).toHaveCount(8)
  await expect(answers.locator("[data-point]").last()).toHaveAccessibleName(
    /^الأسبوع حتى \d+\/\d+: 64 صحيحة، 16 خطأ$/,
  )
  await answers.getByRole("radio", { name: "8 أسابيع" }).press("ArrowRight")
  await expect(answers.getByRole("radio", { name: "7 أيام" })).toBeFocused()
  await expect(answers.locator("[data-point]")).toHaveCount(7)

  await expect(card(page, "tasks").locator(".hm-lead")).toHaveText(
    "9من 14 مهمة",
  )
  await expect(card(page, "tasks").locator("[data-bar]")).toHaveCount(7)
  await expect(card(page, "books").locator("[data-ring]")).toHaveCount(2)
  await expect(
    card(page, "books").locator("[data-ring=TEST_SE1]"),
  ).toContainText("13")
  await expect(card(page, "exams")).toContainText("6 من 9")
  await check(page, "filled")

  await card(page, "stopped").getByRole("link").click()
  await expect(page).toHaveURL("/book/TEST_SE1/3")
})

test("the sheet of answers: from the whole card, and from a day of it", async ({
  page,
}) => {
  await filled(page)
  const opener = page.getByRole("button", { name: "إجاباتك الصحيحة" })
  await opener.focus()
  await page.keyboard.press("Enter")
  await expect(page).toHaveURL(/sheet=answers/)
  await expect(
    sheet(page).getByRole("heading", { name: "إجاباتك", exact: true }),
  ).toBeVisible()
  await expect(sheet(page).locator(".hm-figures")).toHaveText(
    /صحيحة\s*64\s*خطأ\s*16\s*أجبت عنها\s*80/,
  )
  await expect(sheet(page)).toContainText("صحيحة وحدك")
  await expect(sheet(page).getByText("أكثر الدروس خطأً")).toBeVisible()
  await expect(
    sheet(page)
      .getByRole("link", { name: /^تدرّب: / })
      .first(),
  ).toHaveAttribute("href", /\/book\/TEST_\w+\/lesson\/\d\/test/)
  await expect(
    sheet(page).getByRole("link", { name: "راجع أخطاءك" }),
  ).toHaveAttribute("data-notebook", "open")

  // The focus begins at the way back, stays inside, and returns.
  const back = sheet(page).getByRole("button", { name: "ارجع إلى لوحتي" })
  await expect(back).toBeFocused()
  await page.keyboard.press("Shift+Tab")
  await expect(
    sheet(page).getByRole("link", { name: "راجع أخطاءك" }),
  ).toBeFocused()
  await page.keyboard.press("Tab")
  await expect(back).toBeFocused()
  await check(page, "sheet-answers")
  await page.keyboard.press("Escape")
  await expect(sheet(page)).toHaveCount(0)
  await expect(page).toHaveURL("/")
  await expect(opener).toBeFocused()

  await card(page, "answers").locator("[data-point]").nth(3).click()
  await expect(sheet(page).locator(".hm-chosen")).toContainText(
    "12 صحيحة، 4 خطأ",
  )
  await sheet(page).getByRole("radio", { name: "8 أسابيع" }).click()
  await expect(sheet(page).locator(".hm-stretches > button")).toHaveCount(8)
  // The rows come five at a time, and all of them are counted.
  await expect(sheet(page).locator(".hm-figures")).toContainText("صحيحة132")
  if (!small(page)) {
    await page.mouse.click(1000, 400)
    await expect(sheet(page)).toHaveCount(0)
  }
})

test("«راجع أخطاءك» of a plan without the notebook carries its sign", async ({
  page,
}) => {
  await filled(page, "basic")
  await page.goto("/?sheet=answers")
  const key = sheet(page).getByRole("link", { name: /راجع أخطاءك/ })
  await expect(key).toHaveAttribute("data-notebook", "locked")
  await expect(key).toContainText("Plus")
  await expect(key).not.toHaveClass(/app-key-main/)
  await key.click()
  await expect(page.locator("[data-locked=feature_not_in_plan]")).toBeVisible()
})

test("the sheet of tasks opens at the day that was pressed", async ({
  page,
}) => {
  await filled(page)
  await card(page, "tasks").locator("[data-bar]").nth(1).click()
  await expect(sheet(page).locator(".hm-figures")).toHaveText(
    "أنجزتها9 من 14دقائق أنجزتها405 من 630",
  )
  await expect(sheet(page).locator("[data-day]")).toHaveCount(7)
  await expect(sheet(page).locator(".hm-day-on")).toHaveCount(1)
  await expect(sheet(page).locator(".hm-day-on")).toBeInViewport()
  await expect(sheet(page).getByText("لم تبدأ بعد")).toHaveCount(1)
  await expect(sheet(page).getByText("لم تُنجز")).toHaveCount(4)
  await check(page, "sheet-tasks")
  await sheet(page).getByRole("link", { name: "افتح خطتي" }).click()
  await expect(page).toHaveURL("/today")
})

test("the sheet of books goes from one book to the other", async ({ page }) => {
  await filled(page)
  await card(page, "books").locator("[data-ring=TEST_SE1]").click()
  await expect(sheet(page).locator("[data-book=TEST_SE1]")).toBeVisible()
  await expect(sheet(page)).toContainText("أنت هنا، من صفحة 11")
  await expect(sheet(page).locator("[data-state=in_progress]")).toHaveCount(1)
  await check(page, "sheet-books")
  await sheet(page)
    .getByRole("radio", { name: /كتاب التمارين/ })
    .click()
  await expect(sheet(page).locator("[data-book=TEST_WB1]")).toBeVisible()
  await sheet(page).getByRole("link", { name: "كمّل من صفحة 15" }).click()
  await expect(page).toHaveURL("/book/TEST_WB1/5")
})

test("the sheet of exams marks right, wrong and blank", async ({ page }) => {
  await filled(page)
  await page.getByRole("button", { name: "امتحاناتك" }).click()
  await expect(sheet(page).locator("[data-outcome=correct]")).toHaveCount(6)
  await expect(sheet(page).locator("[data-outcome=blank]")).toHaveCount(2)
  await expect(sheet(page)).toContainText("السؤال 7 من درس «درس تالٍ»")
  await check(page, "sheet-exams")
  await sheet(page)
    .getByRole("link", { name: /^نتيجة الامتحان/ })
    .click()
  await expect(page).toHaveURL(/\/result\//)
})

test("a task of today opens its sheet, and its key opens the book", async ({
  page,
}) => {
  await filled(page)
  await card(page, "today").getByRole("button", { name: "درس تالٍ" }).click()
  await expect(sheet(page)).toContainText("مهمة اليوم")
  await expect(sheet(page)).toContainText("16:00، 45 دقيقة")
  await expect(sheet(page)).toContainText("لم تبدأ بعد")
  await expect(sheet(page).getByRole("img")).toBeVisible()
  await check(page, "sheet-task")
  // The back button of a phone closes it.
  await page.goBack()
  await expect(sheet(page)).toHaveCount(0)
  await card(page, "today").getByRole("link", { name: "ابدأ: درس تالٍ" }).click()
  await expect(page).toHaveURL(/\/book\/TEST_SE1\/6/)
})
