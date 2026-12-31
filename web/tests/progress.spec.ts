import { randomUUID } from "node:crypto"
import { expect, type Page, test } from "@playwright/test"

import { call, makeAccount, subscribe } from "./student"

// «تقدّمي» and «دفتر أخطائي» (D140, D141, D142) against the stub, from exams
// that the student really hands in. The stub's exam answers are all «أ».
test.skip(!!process.env.API_PROXY_TARGET, "needs the stub's exams")

async function signUp(page: Page) {
  await makeAccount(page, `p_${randomUUID().replaceAll("-", "").slice(0, 12)}`)
  await expect(page).toHaveURL("/")
}

/** Hands in an exam with these choices, by question. Answers its result. */
async function sit(page: Page, exam: string, chosen: Record<string, string>) {
  const later = { advance_ms: 60_000 }
  await call(page, "POST", "stub/time", later)
  const { body } = await call(page, "POST", `exams/${exam}/attempts`, {})
  const at = `exams/attempts/${body.id}`
  for (const [question_id, option_id] of Object.entries(chosen))
    await call(page, "PUT", `${at}/answers`, {
      question_id,
      option_id,
      sequence: 1,
    })
  await call(page, "POST", `${at}/submit`, {})
  return (await call(page, "GET", `${at}/result`)).body
}

async function check(page: Page, name: string) {
  await page.evaluate(() => document.fonts.ready)
  const problems = await page.evaluate(() => {
    const found: string[] = []
    const root = document.documentElement
    if (root.scrollWidth > root.clientWidth) found.push("scrolls sideways")
    if (document.querySelectorAll("h1").length !== 1) found.push("not one h1")
    for (const node of document.querySelectorAll(
      "a, button, textarea, select, summary",
    )) {
      const { width, height } = node.getBoundingClientRect()
      if (width > 0 && (height < 44 || width < 44))
        found.push(`small target ${width}x${height}: ${node.outerHTML}`)
    }
    for (const node of document.querySelectorAll("body *"))
      if (
        !node.closest(".katex") &&
        node.getBoundingClientRect().width > 1 &&
        Number.parseFloat(getComputedStyle(node).fontSize) < 14
      )
        found.push(`text under 14px: ${node.outerHTML}`)
    if (document.querySelectorAll(".app-key-main").length > 1)
      found.push("more than one primary button")
    // D142: no share of readiness, only what happened.
    if (/%|٪/.test(document.querySelector("main")?.textContent ?? ""))
      found.push("a percentage")
    return found
  })
  expect(problems).toEqual([])
  await page.screenshot({
    path: `.screenshots/progress-${name}-${test.info().project.name}.png`,
    fullPage: true,
  })
}

const cards = (page: Page) => page.locator("[data-mistake]")
const maths = `/progress/12/${encodeURIComponent("الرياضيات")}`
const states = (page: Page) =>
  page.getByRole("group", { name: "حالة المراجعة" }).getByRole("button")

test("nothing done yet is said plainly", async ({ page }) => {
  await signUp(page)
  await subscribe(page, "plus")
  await page.goto("/progress")

  await expect(page.locator("[data-nothing-yet]")).toContainText(
    "ولا نجمعها في رقم.",
  )
  await expect(page.locator("[data-subject], [data-result]")).toHaveCount(0)
  await expect(
    page.getByRole("link", { name: "اختر مادة وابدأ" }),
  ).toBeVisible()
  await check(page, "nothing")
  await page.locator("[data-notebook=open]").click()
  await expect(page.locator("[data-nothing-yet]")).toContainText(
    "السؤال الذي تركته لا يُحسب خطأ.",
  )
  await expect(states(page)).toHaveCount(0)
  await check(page, "notebook-nothing")
  await page.goto(maths)
  await expect(page.getByText("لم تبدأ هذه المادة بعد")).toBeVisible()
  await expect(page.locator("[data-idea]")).toHaveCount(0)
  await check(page, "subject-nothing")
})

test("the page shows the numbers of the attempt", async ({ page }) => {
  await signUp(page)
  await subscribe(page, "plus")
  const result = await sit(page, "TEST-UNIT", { q1: "b", q2: "a", q3: "c" })
  expect([result.correct, result.wrong, result.blank]).toEqual([1, 2, 6])
  await page.goto("/progress")

  const row = page.locator("[data-subject]").filter({ hasText: "حلّيتها" })
  await expect(row).toHaveCount(1)
  await expect(row).toContainText("إجابات صحيحة: 1")
  await expect(row).toContainText("إجابات خاطئة: 2")
  await expect(row).toContainText("حلّيتها وحدك: فكرة واحدة")
  await expect(page.locator("[data-notebook]")).toContainText("خطآن")
  // Five weeks, and only this one has anything.
  const weeks = page.locator("[data-week]")
  await expect(weeks.locator("b")).toHaveText(["0", "0", "0", "0", "1"])
  await expect(page.locator("[data-idea]")).toHaveCount(1)
  await weeks.first().click()
  await expect(page.locator("[data-empty-week]")).toBeVisible()
  await weeks.last().click()
  await check(page, "record")

  const exam = page.locator("[data-result]")
  await expect(exam).toHaveCount(1)
  await expect(exam).toContainText(`${result.score} من ${result.total_marks}`)
  await exam.click()
  await expect(page).toHaveURL(/\/result\//)
})

test("one subject: the lessons of the unit, and each try", async ({ page }) => {
  await signUp(page)
  await subscribe(page, "plus")
  await sit(page, "TEST-LESSON", { q1: "b", q2: "a" })
  await page.goto("/progress")
  await page.locator("[data-subject]").first().click()
  await expect(page).toHaveURL(maths)

  // The lesson with something in it is the open one.
  await expect(
    page.locator("[data-lesson][aria-pressed=true]"),
  ).toHaveAttribute("data-lesson", "6")
  const detail = page.locator("[data-lesson-detail]")
  await expect(detail).toContainText("صحيحة: 1، خاطئة: 1")
  await check(page, "subject")
  const idea = detail.locator("[data-idea]").first()
  const more = idea.getByRole("button")
  await expect(more).toHaveAttribute("aria-expanded", "false")
  await more.press("Enter")
  await expect(more).toHaveAttribute("aria-expanded", "true")
  await expect(idea.getByRole("link")).toContainText([/السؤال \d/])
  await check(page, "subject-tries")

  const other = page.locator("[data-lesson][aria-pressed=false]")
  if (await other.count()) {
    await other.first().click()
    await expect(detail).toContainText("لا إجابات مسجّلة في هذا الدرس بعد.")
  }
  await page.goto("/progress/12/nothing")
  await expect(
    page.getByRole("heading", { name: "هذه الصفحة غير موجودة" }),
  ).toBeVisible()
})

test("a mistake: its question, its solution, a note, and the ways back", async ({
  page,
}) => {
  await signUp(page)
  await subscribe(page, "plus")
  await sit(page, "TEST-LESSON", { q1: "b", q2: "a" })
  await page.goto("/progress/mistakes")
  await expect(cards(page)).toHaveCount(1)
  await expect(page.getByText("ولا نخمّن السبب.")).toBeVisible()
  await expect(page.getByRole("button", { name: "راجع معي" })).toHaveAttribute(
    "aria-disabled",
    "true",
  )
  await check(page, "notebook")
  await cards(page).click()

  await expect(page.locator("[data-state=wrong]")).toContainText("اختيارك")
  await expect(page.locator("[data-state=correct]")).toContainText(
    "الإجابة الصحيحة",
  )
  await expect(page.locator("[data-exam-figure]")).toBeVisible()
  await expect(page.getByRole("heading", { name: "كيف تحلّها" })).toBeVisible()
  await expect(page.locator("[data-standing=active]")).toBeVisible()
  await expect(
    page.getByRole("button", { name: "تدرّب عليها" }),
  ).toHaveAttribute("aria-disabled", "true")
  const note = page.getByLabel("ملاحظتك")
  await note.fill("أعوّض قبل التربيع")
  await page.getByRole("button", { name: "احفظ الملاحظة" }).click()
  await expect(page.getByText("حُفظت ملاحظتك.")).toBeVisible()
  await check(page, "mistake")
  await page.reload()
  await expect(note).toHaveValue("أعوّض قبل التربيع")

  // Reading the solution moved nothing.
  await page.getByRole("button", { name: "ارجع إلى دفتر أخطائي" }).click()
  await expect(cards(page)).toHaveAttribute("data-state", "active")
  await cards(page).click()
  await page.getByRole("link", { name: "افتح الدرس في الكتاب" }).click()
  await expect(page).toHaveURL("/book/TEST_SE1/6")
})

test("the notebook is filtered, and the filter stands in the address", async ({
  page,
}) => {
  await signUp(page)
  await subscribe(page, "plus")
  await sit(page, "TEST-LESSON", { q1: "b" })
  await sit(page, "TEST-UNIT", { q1: "b" })
  await page.goto("/progress/mistakes")
  await expect(cards(page)).toHaveCount(2)
  await page.getByLabel("الدرس", { exact: true }).selectOption({ index: 1 })
  await expect(cards(page)).toHaveCount(1)
  await expect(page).toHaveURL(/first_page=6/)
  await check(page, "filtered")
  await states(page).filter({ hasText: "راجعتها" }).click()
  await page.getByRole("button", { name: "أظهر كل البطاقات" }).click()
  await expect(page).toHaveURL("/progress/mistakes?state=reviewed")
})

test("a later success alone moves the card, and the student can take it back", async ({
  page,
}) => {
  await signUp(page)
  await subscribe(page, "plus")
  await sit(page, "TEST-UNIT", { q1: "b" })
  await sit(page, "TEST-SCHOOL", { q2: "a" })
  await page.goto("/progress/mistakes")
  await expect(page.getByText("لا شيء للمراجعة")).toBeVisible()
  await expect(cards(page)).toHaveCount(0)
  await states(page).filter({ hasText: "راجعتها" }).click()
  await expect(cards(page)).toHaveCount(1)
  await check(page, "reviewed-list")
  await cards(page).click()
  await expect(page.locator("[data-standing=reviewed]")).toBeVisible()
  await check(page, "reviewed")
  await page.getByRole("button", { name: "أعدها إلى المراجعة" }).click()
  await expect(page.locator("[data-standing=active]")).toBeVisible()
  // Back to the notebook as it was filtered.
  await page.getByRole("button", { name: "ارجع إلى دفتر أخطائي" }).click()
  await expect(page).toHaveURL(/state=reviewed/)
  await expect(page.getByText("لا بطاقات هنا")).toBeVisible()
  await states(page).filter({ hasText: "للمراجعة" }).click()
  await expect(cards(page)).toHaveCount(1)
})

test("Basic has the record, and is told where the notebook begins", async ({
  page,
}) => {
  await signUp(page)
  await page.goto("/progress")
  await expect(page.locator("[data-locked=consent_required]")).toBeVisible()
  await subscribe(page, "basic")
  await sit(page, "TEST-UNIT", { q1: "b" })
  await page.goto("/progress")

  await expect(page.locator("[data-result]")).toHaveCount(1)
  await expect(page.locator("[data-notebook=locked]")).toContainText("Plus")
  await check(page, "basic")
  await page.locator("[data-notebook=locked]").click()
  await expect(page.locator("[data-locked=feature_not_in_plan]")).toContainText(
    "Plus",
  )
  await expect(cards(page)).toHaveCount(0)
  await check(page, "notebook-locked")
})

test("the notebook is closed while an exam runs", async ({ page }) => {
  await signUp(page)
  await subscribe(page, "plus")
  await sit(page, "TEST-UNIT", { q1: "b" })
  await page.goto("/progress/mistakes")
  const card = await cards(page).getAttribute("href")
  await call(page, "POST", "exams/TEST-SCHOOL/attempts", {})

  for (const path of ["/progress", "/progress/mistakes", card ?? ""]) {
    await page.goto(path)
    await expect(page.locator("[data-help-closed]")).toBeVisible()
    await expect(page.locator("body")).not.toContainText("SECRET نعوّض")
  }
})
