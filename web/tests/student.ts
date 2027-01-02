import { randomUUID } from "node:crypto"
import type { Page } from "@playwright/test"

type Plan = "basic" | "plus" | "pro"

/**
 * An account made and signed in through the API, for the tests of what comes
 * after it. Signing up on the screen is tested in `entry.spec.ts`.
 */
export async function makeAccount(
  page: Page,
  username: string,
  {
    grade = 12,
    name = "أحمد",
    password = "sunflower",
  }: { grade?: 11 | 12; name?: string; password?: string } = {},
) {
  const ask = async (path: string, data: object) => {
    const response = await page.request.post(`/api/v1/${path}`, {
      data,
      headers: { "Idempotency-Key": randomUUID() },
    })
    if (!response.ok())
      throw new Error(`${path}: ${response.status()} ${await response.text()}`)
    return response.json()
  }
  const { signup_token } = await ask("signups/", {
    username,
    password,
    family_phone: "0790000000",
    email: `${username}@example.com`,
  })
  await ask("signups/confirm", { signup_token, code: "123456" })
  await ask("signups/finish", {
    signup_token,
    name,
    grade,
    adult: false,
    ...(grade === 12 && { track: "stem" }),
  })
  const entered = await page.request.post("/api/v1/auth/login", {
    form: { username, password },
  })
  const { csrf_token } = await entered.json()
  const issued = await page.request.post("/api/v1/students/me/recovery-code", {
    data: { password },
    headers: {
      "Idempotency-Key": randomUUID(),
      "X-CSRF-Token": csrf_token,
    },
  })
  await page.goto("/")
  return (await issued.json()).recovery_code as string
}

/** Asks the API as the student who is signed in on this page. */
export const call = (page: Page, method: string, path: string, body?: object) =>
  page.evaluate(
    async ([how, to, sent]) => {
      const csrf = document.cookie.match(/csrf_token=([^;]+)/)?.[1] ?? ""
      const response = await fetch(`/api/v1/${to}`, {
        method: how,
        headers: {
          "Content-Type": "application/json",
          "X-CSRF-Token": csrf,
          "Idempotency-Key": crypto.randomUUID(),
        },
        body: sent,
      })
      return { status: response.status, body: await response.json() }
    },
    [method, path, body && JSON.stringify(body)] as const,
  )

const done = async (asked: ReturnType<typeof call>) => {
  const { status, body } = await asked
  if (status !== 201) throw new Error(`${status} ${JSON.stringify(body)}`)
  return body
}

/** The student's own consent, as one who is 18 or more. */
export async function consent(page: Page) {
  const { body } = await call(page, "GET", "students/me/consent")
  await done(
    call(page, "POST", "students/me/consent", {
      birth_date: "2000-01-31",
      text_version: body.text_version,
      agreed: true,
    }),
  )
}

/** The administrative grant. Answers its id. */
export async function grant(page: Page, plan: Plan): Promise<string> {
  const { body: me } = await call(page, "GET", "students/me")
  const { id } = await done(
    call(page, "POST", "entitlements/grants", {
      student_id: me.id,
      plan,
      ends_at: new Date(Date.now() + 30 * 86_400_000).toISOString(),
      reason: "test",
    }),
  )
  return id
}

export const revoke = (page: Page, id: string) =>
  call(page, "POST", `entitlements/grants/${id}/revoke`, { reason: "test" })

/** Consent and a plan: a student for whom every lesson is open. */
export async function subscribe(page: Page, plan: Plan = "basic") {
  await consent(page)
  await grant(page, plan)
}

/** A line of «الإعدادات», which the panel opens, and a key at the top of a phone. */
export async function pressAccount(
  page: Page,
  name: "أجهزتي" | "اشتراكي" | "تسجيل الخروج",
) {
  await page.getByRole("button", { name: "الإعدادات" }).click()
  await page
    .getByRole("dialog", { name: "الإعدادات" })
    .getByRole(name === "تسجيل الخروج" ? "button" : "link", { name })
    .click()
}
