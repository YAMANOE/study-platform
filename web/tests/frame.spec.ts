import { randomUUID } from "node:crypto"
import { expect, type Page, test } from "@playwright/test"

import { call, makeAccount, subscribe } from "./student"

// The calm frame around each screen of a signed-in student: which of the three
// places is marked, and where the assistant's bar is.
test.skip(!!process.env.API_PROXY_TARGET, "needs the stub's exams and book")

const [PLAN, SUBJECTS, PROGRESS] = ["خطتي", "موادي", "تقدّمي"]
const MATHS = encodeURIComponent("الرياضيات")
const END = "/book/TEST_SE1/lesson/1"

type Frame = { tabs: number; marked: string[]; bar: boolean }

const frameOf = (page: Page): Promise<Frame> =>
  page.evaluate(() => {
    const seen = (one: Element) => (one as HTMLElement).checkVisibility()
    const tabs = [...document.querySelectorAll("nav[aria-label=التنقّل] a")]
    return {
      tabs: tabs.filter(seen).length,
      marked: tabs
        .filter((one) => seen(one) && one.ariaCurrent === "page")
        .map((one) => one.textContent ?? ""),
      bar: [...document.querySelectorAll("[data-assistant]")].some(seen),
    }
  })

async function stands(page: Page, path: string, tab: string, bar = true) {
  await page.goto(path)
  await expect(page.getByRole("heading", { level: 1 })).toBeVisible()
  await expect(page.getByText("جارٍ التحميل…")).toHaveCount(0)
  const found = await frameOf(page)
  test.info().annotations.push({
    type: "frame",
    description: `${test.info().project.name} ${path} ${JSON.stringify(found)}`,
  })
  expect.soft(found, path).toEqual({ tabs: 3, marked: [tab], bar })
}

async function enter(page: Page) {
  await makeAccount(page, `r_${randomUUID().replaceAll("-", "").slice(0, 12)}`)
  await subscribe(page, "plus")
  await call(page, "POST", "students/me/devices", { name: "هاتفي" })
}

test("the plan, the subjects and the book mark their places", async ({
  page,
}) => {
  await enter(page)
  for (const path of ["/", "/week", "/left/TEST_SE1"])
    await stands(page, path, PLAN)
  for (const path of [
    "/subjects",
    `/subjects/12/${MATHS}`,
    "/book/TEST_SE1",
    "/book/TEST_SE1/1",
    END,
    `${END}/summary`,
  ])
    await stands(page, path, SUBJECTS)
  // The assistant stays out of «اختبر نفسك» (D128).
  await stands(page, `${END}/test`, SUBJECTS, false)
})

test("the exams stand under «تقدّمي», and the exam itself has neither places nor assistant", async ({
  page,
}) => {
  await enter(page)
  await stands(page, "/exams", PROGRESS)
  // Nor is it where an exam is about to begin (D20).
  await stands(page, "/exams/TEST-LESSON", PROGRESS, false)

  await page.getByRole("button", { name: "ابدأ الامتحان" }).click()
  await expect(page.locator("[data-question]")).toBeVisible()
  await expect(page).toHaveURL(/\/exam\/[^/]+$/)
  expect(await frameOf(page)).toEqual({
    tabs: 0,
    marked: [],
    bar: false,
  })
  const attempt = new URL(page.url()).pathname.split("/").at(-1)
  await call(page, "PUT", `exams/attempts/${attempt}/answers`, {
    question_id: "q1",
    option_id: "b",
    sequence: 1,
  })
  await call(page, "POST", `exams/attempts/${attempt}/submit`, {})

  await stands(page, `/result/${attempt}`, PROGRESS)
  await stands(page, "/progress", PROGRESS)
  await stands(page, `/progress/12/${MATHS}`, PROGRESS)
  await stands(page, "/progress/mistakes", PROGRESS)
  await page.locator("[data-mistake]").first().click()
  await expect(page).toHaveURL(/\/mistakes\/.+/)
  await stands(page, new URL(page.url()).pathname, PROGRESS)
})
