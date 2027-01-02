import { randomUUID } from "node:crypto"
import { expect, type Page, test } from "@playwright/test"
import { drawn } from "./leaf"
import { call, makeAccount, pressAccount, subscribe } from "./student"

// Siblings share a tablet (D157). One signs out, the other signs in, and the
// page was never loaded again: what one left in its memory is not the other's.

test.skip(!!process.env.API_PROXY_TARGET, "needs the stub's synthetic book")
const name = (start: string) =>
  `${start}_${randomUUID().replaceAll("-", "").slice(0, 10)}`

test("the next student on a shared tablet sees nothing of the one before", async ({
  page,
}) => {
  test.setTimeout(240_000)
  const second = name("b")
  await makeAccount(page, second)
  await subscribe(page, "plus")
  await page.context().clearCookies()
  await makeAccount(page, name("a"))
  await expect(page).toHaveURL("/")
  await subscribe(page, "plus")
  await page.goto("/")
  await page.locator("[data-assistant]").click()
  const win = page.getByRole("dialog", { name: "مساعدك" })
  await win.getByLabel("اسأل مساعدك").fill("كأس العالم سر أحمد")
  await win.getByRole("button", { name: "أرسل", exact: true }).click()
  await expect(win).toContainText("سر أحمد")
  await page.keyboard.press("Escape")
  await page.getByRole("button", { name: "الإعدادات" }).first().click()
  await page
    .getByRole("button", { name: /تسجيل الخروج|الخروج|خروج/ })
    .first()
    .click()
  await expect(page).toHaveURL(/login/)
  await page.getByLabel("اسم المستخدم").fill(second)
  await page.getByLabel("كلمة المرور", { exact: true }).fill("sunflower")
  await page.locator("button[type=submit]").click()
  await expect(page).not.toHaveURL(/login/, { timeout: 30_000 })
  await page.locator("[data-assistant]").click()
  await expect(win).toBeVisible()
  await expect(win).not.toContainText("سر أحمد")
})

/** Two students with a plan. The first of them is signed in on this page. */
async function two(page: Page) {
  test.setTimeout(240_000)
  const [first, second] = [name("a"), name("b")]
  await makeAccount(page, second)
  await subscribe(page, "plus")
  await page.context().clearCookies()
  await makeAccount(page, first)
  await expect(page).toHaveURL("/")
  await subscribe(page, "plus")
  return [first, second]
}
/** To a screen without loading the page again, which would empty its memory. */
const inside = (page: Page, path: string) =>
  page.evaluate((path) => {
    history.pushState({}, "", path)
    dispatchEvent(new PopStateEvent("popstate"))
  }, path)
async function swap(page: Page, username: string) {
  await inside(page, "/")
  await pressAccount(page, "تسجيل الخروج")
  await expect(page).toHaveURL(/login/)
  await page.getByLabel("اسم المستخدم").fill(username)
  await page.getByLabel("كلمة المرور", { exact: true }).fill("sunflower")
  await page.locator("button[type=submit]").click()
  await expect(page).not.toHaveURL(/login/, { timeout: 30_000 })
  await expect(
    page.locator("[data-theme-key], .fr-foot, .fr-gear").first(),
  ).toBeVisible()
}
const win = (page: Page) => page.getByRole("dialog", { name: "مساعدك" })

test("an answer on its way goes to nobody else, nor does an earlier conversation", async ({
  page,
}) => {
  const [, second] = await two(page)
  await page.goto("/")
  let release = () => {}
  const held = new Promise<void>((done) => {
    release = done
  })
  await page.route("**/messages", async (route) => {
    const answer = await route.fetch()
    await held
    await route.fulfill({ response: answer }).catch(() => {})
  })
  await page.locator("[data-assistant]").click()
  await win(page).getByLabel("اسأل مساعدك").fill("كأس العالم سر أحمد")
  await win(page).getByRole("button", { name: "أرسل", exact: true }).click()
  await expect(win(page)).toContainText("يبحث في كتابك")
  await win(page).getByRole("button", { name: "صغّره إلى زر" }).click()
  await swap(page, second)
  release()
  await page.waitForTimeout(1500)
  await page.locator("[data-assistant]").click()
  await expect(win(page)).toContainText("وين واقف؟")
  await expect(win(page)).not.toContainText("سر أحمد")
  await expect(win(page)).not.toContainText("كتابك، فما")
  await win(page).getByRole("button", { name: "محادثاتك" }).click()
  await expect(win(page)).toContainText("لا محادثات بعد.")
})

test("what one lets the assistant see, and that it is put away, is their own", async ({
  page,
}) => {
  const [first, second] = await two(page)
  await page.goto("/")
  const writing = win(page).getByRole("switch", { name: "ما كتبته" })
  const sees = win(page).getByRole("button", { name: /^أرى/ })
  await page.locator("[data-assistant]").click()
  await sees.click()
  await writing.click()
  await expect(writing).toBeChecked()
  await win(page).getByRole("button", { name: "أخفِ مساعدك" }).click()
  await expect(page.locator("[data-assistant]")).toHaveCount(0)

  await swap(page, second)
  await page.locator("[data-assistant]").click()
  await sees.click()
  await expect(writing).not.toBeChecked()
  await win(page).getByRole("button", { name: "صغّره إلى زر" }).click()
  // And the first finds their own again.
  await swap(page, first)
  await expect(page.locator("[data-assistant]")).toHaveCount(0)
})

test("the plan's «تراجع» and the hours on its form are not left to the next", async ({
  page,
}) => {
  // A short word stays a minute here, so that this slow machine finds it.
  await page.addInitScript(() => {
    const real = window.setTimeout
    window.setTimeout = ((run: () => void, wait = 0, ...more: unknown[]) =>
      real(
        run,
        wait >= 4000 && wait <= 8000 ? 60_000 : wait,
        ...more,
      )) as typeof window.setTimeout
  })
  const [, second] = await two(page)
  const { body } = await call(page, "POST", "plan/tasks", {
    place: { book_id: "TEST_SE1", first_page: 1 },
    minutes: 45,
    day: null,
    start_minute: null,
  })
  await page.goto("/arrange")
  await expect(page.getByRole("heading", { level: 1 })).toBeVisible()
  await inside(page, `/task/${body.id}`)
  await page.getByRole("button", { name: /^احذف/ }).first().click()
  const sure = page
    .getByRole("alertdialog")
    .getByRole("button", { name: /^احذف/ })
  if (await sure.isVisible().catch(() => false)) await sure.click()
  await expect(page.locator("[data-told]")).toContainText("حُذفت المهمة.")
  await swap(page, second)
  await inside(page, "/today")
  await expect(page.getByRole("heading", { level: 1 })).toBeVisible()
  await expect(page.locator("[data-told]")).toHaveText("")

  // The next one's own hours never come: no others stand in their place.
  await page.route("**/plan/setup", () => {})
  await inside(page, "/arrange")
  await page.waitForTimeout(2000)
  await expect(page.getByRole("button", { name: "اعتمد الخطة" })).toHaveCount(0)
})

test("a solution one uncovered is covered for the other, and a sign-up one left is gone", async ({
  page,
}) => {
  await page.goto("/signup")
  await page.getByLabel("بريدك الشخصي").fill("first@example.com")
  const [, second] = await two(page)
  const path = "/book/TEST_SE1/3?open=pr1.q1"
  await page.goto(path)
  await drawn(page)
  const show = page.getByRole("button", { name: "إظهار الحل", exact: true })
  await show.first().click()
  await expect(show).toHaveCount(0)
  await swap(page, second)
  await inside(page, path)
  await drawn(page)
  await expect(show.first()).toBeVisible()
  await swap(page, second)
  await inside(page, "/")
  await pressAccount(page, "تسجيل الخروج")
  await expect(page).toHaveURL(/login/)
  await inside(page, "/signup")
  await expect(page.getByLabel("بريدك الشخصي")).toHaveValue("")
})
