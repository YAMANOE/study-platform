import { randomUUID } from "node:crypto"
import { expect, type Page, test } from "@playwright/test"

import { smallTargets } from "./keys"
import { drawn, small } from "./leaf"
import { consent, makeAccount, subscribe } from "./student"

// The assistant's window (board J98, D270) against stub-assistant.mjs: its three
// sizes, what it sees with its switches, the place under each sentence, and
// where it is not. The book is the made-up one of synthetic-book.mjs.
test.skip(!!process.env.API_PROXY_TARGET, "needs the stub's synthetic book")

const BOOK = "/book/TEST_SE1"
const name = (start = "a") =>
  `${start}_${randomUUID().replaceAll("-", "").slice(0, 10)}`

async function enter(page: Page, path: string, username = name()) {
  await makeAccount(page, username)
  await expect(page).toHaveURL("/")
  await subscribe(page, "plus")
  await page.goto(path)
  if (path.startsWith("/book")) await drawn(page)
}
const key = (page: Page) => page.locator("[data-assistant]")
const win = (page: Page) => page.getByRole("dialog", { name: "مساعدك" })
const press = (page: Page, name: string) =>
  win(page).getByRole("button", { name, exact: true }).click()
const open = async (page: Page) => {
  await key(page).click()
  await expect(win(page)).toBeVisible()
  await win(page).evaluate((one) =>
    Promise.all(one.getAnimations().map((each) => each.finished)),
  )
}
async function say(page: Page, words: string) {
  await win(page).getByLabel("اسأل مساعدك").fill(words)
  await press(page, "أرسل")
}
const cuttings = (page: Page) => win(page).locator("button[data-cites]")
/** What was last asked, as it was sent. */
const sent = (page: Page) =>
  page
    .waitForRequest((one) => /\/messages$/.test(one.url()))
    .then((one) => one.postDataJSON())

test("an answer has the place of each sentence under it, and a press marks it on its page", async ({
  page,
}) => {
  await enter(page, `${BOOK}/1`)
  await open(page)
  await say(page, "اشرح هذا الكتاب")

  const cards = win(page).locator("[data-sentence]")
  await expect(cards).toHaveCount(2)
  for (const at of [0, 1])
    await expect(cards.nth(at).locator("[data-cites] img")).toBeVisible()
  await expect(win(page)).not.toContainText("[[")
  await expect(cards.nth(0)).toContainText("صفحة 11")

  await cuttings(page).nth(1).click()
  await expect(page).toHaveURL(`${BOOK}/2`)
  const mark = page.locator('[data-shown] [data-page="2"] [data-cited]')
  await expect(mark).toBeVisible()
  await expect(mark).toBeInViewport()
  // It lies free of the window.
  await expect
    .poll(async () => {
      const [a, b] = [await mark.boundingBox(), await win(page).boundingBox()]
      if (!a || !b) return "missing"
      return small(page) ? a.y + a.height <= b.y + 1 : a.x >= b.x + b.width - 1
    })
    .toBe(true)
  await press(page, "صغّره إلى زر")
  await expect(page.locator("[data-cited]")).toHaveCount(0)
})

test("three sizes, away altogether, and back", async ({ page }) => {
  await enter(page, `${BOOK}/1`)
  await open(page)
  const before = await win(page).boundingBox()
  await press(page, "كبّر النافذة")
  const view = page.viewportSize() ?? { width: 0, height: 0 }
  await expect
    .poll(async () => (await win(page).boundingBox())?.height)
    .toBeGreaterThan(before?.height ?? 0)
  const large = await win(page).boundingBox()
  expect(large?.width).toBeCloseTo(
    small(page) ? view.width : view.width / 2 - 20,
    0,
  )
  await press(page, "صغّر النافذة")
  await page.keyboard.press("Escape")
  await expect(win(page)).toHaveCount(0)
  await expect(key(page)).toBeFocused()

  await open(page)
  await press(page, "أخفِ مساعدك")
  await expect(key(page)).toHaveCount(0)
  await page.getByRole("button", { name: "أظهره" }).click()
  await expect(key(page)).toBeVisible()
  await open(page)
  await press(page, "أخفِ مساعدك")
  // It stays away after the page is opened again, until the settings bring it.
  await page.goto("/")
  await expect(page.getByRole("heading", { level: 1 })).toBeVisible()
  await expect(key(page)).toHaveCount(0)
  await page.getByRole("button", { name: "الإعدادات" }).click()
  await page.getByRole("radio", { name: "ظاهر" }).click()
  await page.getByRole("button", { name: "إغلاق" }).click()
  await expect(key(page)).toBeVisible()
})

test("it sees the page and what is open, and no more than the student leaves on", async ({
  page,
}) => {
  await enter(page, `${BOOK}/3?open=pr1.q1`)
  await open(page)
  const sees = win(page).getByRole("button", { name: /^أرى/ })
  await expect(sees).toContainText("صفحة 13")
  const first = sent(page)
  await press(page, "أعطني تلميحًا")
  expect(await first).toMatchObject({
    text: "أعطني تلميحًا",
    place: {
      book_id: "TEST_SE1",
      page: 3,
      activity_id: "TEST_SE1/p003/pr1.q1",
    },
    sees: { page: true, question: true, writing: false },
  })
  await expect(
    win(page).getByRole("button", { name: "التلميح الأول" }),
  ).toBeVisible()

  await sees.click()
  const turn = (name: string) => win(page).getByRole("switch", { name })
  await expect(turn("ما كتبته")).not.toBeChecked()
  await turn("السؤال").click()
  await expect(turn("السؤال")).not.toBeChecked()
  await turn("الصفحة").click()
  await expect(sees).not.toContainText("صفحة")
  await sees.click()
  const second = sent(page)
  await say(page, "اشرح هذا الكتاب")
  expect((await second).sees).toEqual({
    page: false,
    question: false,
    writing: false,
  })
  // Kept on this device.
  await page.reload()
  await drawn(page)
  await open(page)
  await expect(sees).not.toContainText("صفحة")
})

test("what is not in the book, a guide's page, and an answer that did not come", async ({
  page,
}) => {
  await enter(page, `${BOOK}/1`)
  await open(page)
  await say(page, "مين فاز بكأس العالم؟")
  await expect(win(page)).toContainText("ما لقيت جواب هذا السؤال في كتابك")
  await expect(cuttings(page)).toHaveCount(0)
  await press(page, "اكتبه بكلمات ثانية")
  await expect(win(page).getByLabel("اسأل مساعدك")).toHaveValue(
    "مين فاز بكأس العالم؟",
  )
  await say(page, "شو قال الدليل؟")
  // Named, and neither shown nor opened.
  await expect(win(page).locator("p[data-cites=teacher_guide]")).toHaveText(
    "دليل المعلّم، صفحة 11",
  )
  await say(page, "عطل")
  await expect(win(page).getByRole("alert")).toContainText("ما وصل الجواب.")
  const again = page.waitForRequest(/\/messages$/)
  await press(page, "جرّب مرة ثانية")
  await again
})

test("away from a book it asks which subject, and keeps to it", async ({
  page,
}) => {
  await enter(page, "/")
  await open(page)
  await expect(win(page)).toContainText("لا أرى مكانك الآن")
  await say(page, "ما هي المشتقة؟")
  const chosen = sent(page)
  await press(page, "الرياضيات")
  expect(await chosen).toMatchObject({
    text: "ما هي المشتقة؟",
    place: { book_id: "TEST_SE1" },
    sees: { page: false },
  })
})

test("earlier conversations are found by their page", async ({ page }) => {
  await enter(page, `${BOOK}/1`)
  await open(page)
  await say(page, "اشرح هذا الكتاب")
  await expect(cuttings(page)).toHaveCount(2)
  await press(page, "محادثاتك")
  await press(page, "محادثة جديدة")
  await expect(win(page).getByText("وين واقف؟")).toBeVisible()
  await press(page, "محادثاتك")
  await win(page)
    .getByRole("log")
    .getByRole("button", { name: /صفحة 11/ })
    .click()
  await expect(cuttings(page)).toHaveCount(2)
})

test("no key set up, no plan, and a plan without it, each in the server's words", async ({
  page,
}) => {
  await enter(page, `${BOOK}/1`, name("nokey"))
  await open(page)
  await expect(win(page).locator("[data-off]")).toHaveText(
    "المساعد غير متاح الآن. الكتاب والفيديو والتدريب متاحة.",
  )

  await page.context().clearCookies()
  await makeAccount(page, name())
  await consent(page)
  await page.goto("/subjects")
  await open(page)
  await expect(
    win(page).locator("[data-locked=subscription_required]"),
  ).toBeVisible()
  await expect(win(page).getByLabel("اسأل مساعدك")).toHaveCount(0)
})

test("an open window leaves before «اختبر نفسك», and over MathLab it is in reach", async ({
  page,
}) => {
  await enter(page, `${BOOK}/1`)
  await open(page)
  await page.evaluate(() => {
    history.pushState({}, "", "/book/TEST_SE1/lesson/1/test")
    dispatchEvent(new PopStateEvent("popstate"))
  })
  await expect(page).toHaveURL(/\/test$/)
  await expect(win(page)).toHaveCount(0)
  await expect(key(page)).toHaveCount(0)

  await page.goto(`${BOOK}/3?mathlab=pr1.q1`)
  const sheet = page.locator("[data-full-screen=sheet]")
  await expect(sheet).toBeVisible()
  await sheet.locator("[data-assistant]").click()
  await expect(sheet.getByRole("dialog", { name: "مساعدك" })).toBeVisible()
  await say(page, "اشرح هذا الكتاب")
  await expect(cuttings(page)).toHaveCount(2)
  // Escape closes it, and not what is under it.
  await page.keyboard.press("Escape")
  await expect(win(page)).toHaveCount(0)
  await expect(sheet).toBeVisible()
})

test("its keys are large enough, and the thread is heard", async ({ page }) => {
  await enter(page, `${BOOK}/1`)
  await open(page)
  await say(page, "اشرح هذا الكتاب")
  await expect(cuttings(page)).toHaveCount(2)
  expect(await smallTargets(page, "[data-assistant-window] button")).toEqual([])
  await expect(win(page).getByRole("status").first()).toHaveText("جاهز")
  await expect(win(page).getByRole("log")).toBeVisible()
})
