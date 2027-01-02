import { expect, type Page } from "@playwright/test"

/** The explanation and MathLab over the page of the book. */
export const screen = (page: Page) => page.locator("dialog[data-full-screen]")
/** The way out at the top, which is there on every face. */
export const leave = (page: Page) =>
  screen(page).locator(".ex-out:visible").click()

/** What stands in the menu of the board: «إدخال رياضي», «فيديو الشرح», «تلميح». */
export async function fromMenu(page: Page, name: string) {
  const menu = screen(page).getByRole("button", { name: "المزيد", exact: true })
  await menu.click()
  await screen(page)
    .locator("[data-menu=more]")
    .getByRole("button", { name, exact: true })
    .click()
}

const player = (page: Page) => screen(page).locator("[data-player]")
export const expectPlayer = (page: Page, state: string, timeout = 15_000) =>
  expect(player(page)).toHaveAttribute("data-player", state, { timeout })
export const positionOf = async (page: Page) =>
  Number(await player(page).getAttribute("data-position"))
/** The steps the pen has begun. */
export const begun = (page: Page) =>
  screen(page).locator("[data-step][data-begun=true]")

/** Asks the practice API itself, as this student. */
export const practice = (page: Page, path: string, body?: unknown) =>
  page.evaluate(
    async ([to, sent]) => {
      const csrf = document.cookie.match(/csrf_token=([^;]+)/)?.[1] ?? ""
      const response = await fetch(`/api/v1/practice/${to}`, {
        method: sent ? "PUT" : "GET",
        headers: {
          "X-CSRF-Token": csrf,
          "Idempotency-Key": crypto.randomUUID(),
        },
        body: sent,
      })
      return { status: response.status, body: await response.json() }
    },
    [path, body ? JSON.stringify(body) : undefined] as const,
  )

/** Saves a place in an explanation, as another visit would have. */
export async function savePosition(
  page: Page,
  id: string,
  position_ms: number,
  version = 1,
) {
  const path = `explanation-position?activity=${encodeURIComponent(id)}`
  const { status, body } = await practice(page, path)
  const { client_sequence = 0 } = status === 200 ? body : {}
  const saved = await practice(page, "explanation-position", {
    activity_id: id,
    explanation_version: version,
    position_ms,
    step_index: 1,
    client_sequence: client_sequence + 1,
  })
  expect(saved.status).toBe(200)
}

/** Opens the explanation again, stopped at a moment of it. */
export async function stopAt(page: Page, id: string, at: number, version = 1) {
  await savePosition(page, id, at, version)
  await page.reload()
  await expect.poll(() => positionOf(page).catch(() => -1)).toBe(at)
}
