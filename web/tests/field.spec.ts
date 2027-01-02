import { randomUUID } from "node:crypto"
import { expect, type Page, test } from "@playwright/test"

import { call, makeAccount } from "./student"

// «الحقل» of grade 12 (docs/api-auth.md): an account that was never asked, and
// changing it from the settings. Sign-up's own choice is in entry.spec.ts.
test.skip(!!process.env.API_PROXY_TARGET, "needs accounts without a field")

const NAMES = [
  "الصحي",
  "العلوم والتكنولوجيا والهندسة",
  "العلوم الإنسانية والاجتماعية",
  "الأعمال",
]
const save = (page: Page) => page.getByRole("button", { name: "احفظ الحقل" })
const field = (page: Page, name: string) =>
  page.getByRole("radio", { name, exact: true })
const title = (page: Page) => page.getByRole("heading", { level: 1 })
const shot = (page: Page, name: string) =>
  page.screenshot({
    path: `.screenshots/field-${name}-${test.info().project.name}.png`,
  })

const enter = (page: Page, grade: 11 | 12 = 12) =>
  makeAccount(page, `f_${randomUUID().replaceAll("-", "").slice(0, 12)}`, {
    grade,
  })

/** The same account as the server kept it before the field was asked for. */
async function neverAsked(page: Page) {
  let track: string | null = null
  await page.route("**/api/v1/students/me", async (route) => {
    const answer = await route.fetch()
    if (!answer.ok()) return route.fulfill({ response: answer })
    await route.fulfill({
      response: answer,
      json: { ...(await answer.json()), track },
    })
  })
  page.on("response", async (response) => {
    if (response.url().endsWith("/students/me/field") && response.ok())
      track = (await response.json()).track
  })
}

test("an account without a field chooses one, and is back where it was", async ({
  page,
}) => {
  await enter(page)
  await neverAsked(page)
  await page.goto("/subjects?from=here")
  await expect(title(page)).toHaveText("اختر حقلك")
  await expect(page.getByRole("radio")).toHaveCount(4)
  await expect(page.locator("main label")).toHaveText(NAMES)
  await expect(page.locator("main input:checked")).toHaveCount(0)
  await shot(page, "first")
  await save(page).click()
  await expect(page.getByRole("alert").getByText("اختر حقلك.")).toBeVisible()

  await field(page, "الأعمال").check()
  const sent = page.waitForRequest("**/students/me/field")
  await save(page).click()
  const request = await sent
  expect(request.postDataJSON()).toEqual({ track: "business" })
  expect(request.headers()["idempotency-key"]).toBeTruthy()
  expect(request.headers()["x-csrf-token"]).toBeTruthy()
  await expect(title(page)).toHaveText("موادي")
  await expect(page).toHaveURL("/subjects?from=here")
  await expect(page.locator(".hm-title p")).toHaveText("الثاني عشر، الأعمال")
  await page.reload()
  await expect(title(page)).toHaveText("موادي")
})

test("a list of fields that does not come keeps nobody out", async ({
  page,
}) => {
  await enter(page)
  await neverAsked(page)
  await page.route("**/api/v1/study-fields", (route) =>
    route.fulfill({ status: 500, json: {} }),
  )
  await page.goto("/subjects")
  await expect(title(page)).toHaveText("موادي")
  await expect(page.locator(".hm-title p")).toHaveText("الثاني عشر")
})

test("the field changes from the settings, and a refusal is said", async ({
  page,
}) => {
  await enter(page)
  await page.getByRole("button", { name: "الإعدادات" }).click()
  const line = page.getByRole("dialog").getByRole("link", { name: /^الحقل/ })
  await expect(line).toContainText("العلوم والتكنولوجيا والهندسة")
  await page
    .getByRole("dialog")
    .evaluate((node) =>
      Promise.all(node.getAnimations().map((one) => one.finished)),
    )
  await shot(page, "settings")
  await line.click()
  await expect(page).toHaveURL("/field")
  await expect(field(page, "العلوم والتكنولوجيا والهندسة")).toBeChecked()
  await shot(page, "change")

  const answers = [
    { status: 422, json: { detail: "Invalid input" } },
    { status: 409, json: { code: "no_field_in_grade" } },
  ]
  const ids: string[] = []
  await page.route("**/students/me/field", (route) => {
    ids.push(route.request().headers()["idempotency-key"])
    const answer = answers.shift()
    return answer ? route.fulfill(answer) : route.continue()
  })
  await field(page, "الصحي").check()
  await save(page).click()
  await expect(page.getByRole("alert")).toContainText("لم يُقبل هذا الحقل")
  await save(page).click()
  await expect(page.getByRole("alert")).toContainText(
    "الحقل لطلاب الصف الثاني عشر فقط.",
  )
  await save(page).click()
  await expect(page.getByText("حُفظ حقلك.")).toBeVisible()
  // The same choice sent again is the same operation.
  expect(new Set(ids).size).toBe(1)
  const { body } = await call(page, "GET", "students/me")
  expect(body.track).toBe("health")
  await page.goto("/subjects")
  await expect(page.locator(".hm-title p")).toHaveText("الثاني عشر، الصحي")
})

test("the eleventh has no field", async ({ page }) => {
  await enter(page, 11)
  await page.getByRole("button", { name: "الإعدادات" }).click()
  await expect(page.getByRole("dialog").getByRole("link")).toHaveCount(2)
  await page.goto("/field")
  await expect(page.getByText("الحقل لطلاب الصف الثاني عشر فقط.")).toBeVisible()
  await expect(page.getByRole("radio")).toHaveCount(0)
})
