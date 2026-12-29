import type { Page } from "@playwright/test"

type Plan = "basic" | "plus" | "pro"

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
