import { randomUUID } from "node:crypto"
import { expect, type Page, test } from "@playwright/test"

import { call, subscribe } from "./student"

// «تقدّمي» and «دفتر أخطائي» (D140, D141, D142) against the stub, from exams
// that the student really hands in. The stub's exam answers are all «أ».
test.skip(!!process.env.API_PROXY_TARGET, "needs the stub's exams")

async function signUp(page: Page) {
  await page.goto("/signup")
  await page.getByLabel("اسمك").fill("أحمد")
  await page.getByRole("radio", { name: "الثاني عشر" }).check()
  await page
    .getByLabel("اسم المستخدم")
    .fill(`p_${randomUUID().replaceAll("-", "").slice(0, 12)}`)
  await page.getByLabel("كلمة المرور", { exact: true }).fill("sunflower")
  await page.getByRole("button", { name: "أنشئ الحساب" }).click()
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
    for (const node of document.querySelectorAll("a, button, textarea")) {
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
    if (document.querySelectorAll(".bg-button").length > 1)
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

test("nothing done yet is said plainly", async ({ page }) => {
  await signUp(page)
  await subscribe(page, "plus")
  await page.goto("/progress")

  await expect(page.locator("[data-nothing-yet]")).toContainText(
    "لم يُسجَّل شيء بعد.",
  )
  await expect(page.locator("[data-notebook]")).toHaveText("لا أخطاء مسجّلة.")
  await expect(page.locator("[data-subject], [data-tally]")).toHaveCount(0)
  await check(page, "nothing")
  await page.locator("[data-notebook]").click()
  await expect(page.locator("[data-nothing-yet]")).toContainText(
    "السؤال الذي تركته لا يُحسب خطأ.",
  )
  await expect(page.getByRole("group")).toHaveCount(0)
  await check(page, "notebook-nothing")
})

test("the page shows the numbers of the attempt", async ({ page }) => {
  await signUp(page)
  await subscribe(page, "plus")
  const result = await sit(page, "TEST-UNIT", { q1: "b", q2: "a", q3: "c" })
  expect([result.correct, result.wrong, result.blank]).toEqual([1, 2, 6])
  await page.goto("/progress")

  await expect(page.locator("[data-tally]")).toHaveText(
    "صحيحة: 1 · خاطئة: 2 · دون إجابة: 6",
  )
  const exam = page.locator("[data-result]")
  await expect(exam).toHaveCount(1)
  await expect(exam).toContainText(`${result.score} من ${result.total_marks}`)
  await expect(page.locator("[data-idea]")).toHaveCount(1)
  await expect(page.locator("[data-notebook]")).toHaveText(
    "للمراجعة: 2 · راجعتها: 0",
  )
  await check(page, "record")
  await exam.click()
  await expect(page).toHaveURL(/\/result\//)
})

test("a mistake: its question, its solution, a note, and the ways back", async ({
  page,
}) => {
  await signUp(page)
  await subscribe(page, "plus")
  await sit(page, "TEST-LESSON", { q1: "b", q2: "a" })
  await page.goto("/progress/mistakes")
  await expect(cards(page)).toHaveCount(1)
  await check(page, "notebook")
  await cards(page).click()

  await expect(page.getByRole("heading", { level: 1 })).toHaveText("السؤال 1")
  await expect(page.locator("[data-state=wrong]")).toContainText("إجابتك")
  await expect(page.locator("[data-state=correct]")).toContainText(
    "الإجابة الصحيحة",
  )
  await expect(page.locator("[data-exam-figure]")).toBeVisible()
  await expect(page.getByRole("heading", { name: "طريقة الحل" })).toBeVisible()
  await expect(page.locator("[data-standing=active]")).toBeVisible()
  const note = page.getByLabel("ملاحظتي")
  await note.fill("أعوّض قبل التربيع")
  await page.getByRole("button", { name: "احفظ الملاحظة" }).click()
  await expect(page.getByText("حُفظت ملاحظتك.")).toBeVisible()
  await check(page, "mistake")
  await page.reload()
  await expect(note).toHaveValue("أعوّض قبل التربيع")

  // Reading the solution moved nothing.
  await page.getByRole("button", { name: "رجوع" }).click()
  await expect(cards(page)).toHaveAttribute("data-state", "active")
  await cards(page).click()
  await page.getByRole("link", { name: "افتح الدرس في الكتاب" }).click()
  await expect(page).toHaveURL("/book/TEST_SE1/6")
})

test("a later success alone moves the card, and the student can take it back", async ({
  page,
}) => {
  await signUp(page)
  await subscribe(page, "plus")
  await sit(page, "TEST-UNIT", { q1: "b" })
  await sit(page, "TEST-SCHOOL", { q2: "a" })
  await page.goto("/progress/mistakes")
  await page.getByRole("button", { name: "للمراجعة (0)" }).click()
  await expect(page.getByText("لا بطاقات هنا.")).toBeVisible()
  await page.getByRole("button", { name: "راجعتها (1)" }).click()
  await expect(cards(page)).toHaveCount(1)
  await cards(page).click()
  await expect(page.locator("[data-standing=reviewed]")).toBeVisible()
  await check(page, "reviewed")
  await page.getByRole("button", { name: "أعدها للمراجعة" }).click()
  await expect(page.locator("[data-standing=active]")).toBeVisible()
  // Back to the notebook as it was filtered.
  await page.getByRole("button", { name: "رجوع" }).click()
  await expect(page).toHaveURL(/state=reviewed/)
  await expect(page.getByText("لا بطاقات هنا.")).toBeVisible()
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
  await expect(page.locator("[data-locked=feature_not_in_plan]")).toContainText(
    "Plus",
  )
  await expect(page.locator("[data-notebook]")).toHaveCount(0)
  await check(page, "basic")
  await page.goto("/progress/mistakes")
  await expect(page.locator("[data-locked=feature_not_in_plan]")).toBeVisible()
  await expect(cards(page)).toHaveCount(0)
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
