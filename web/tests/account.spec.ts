import { randomUUID } from "node:crypto"
import { type Browser, expect, type Page, test } from "@playwright/test"

import { call, subscribe } from "./student"

const PASSWORD = "sunflower"
const BOOK = "TEST_SE1"
const usesStub = !process.env.API_PROXY_TARGET

const newUsername = () => `t_${randomUUID().replaceAll("-", "").slice(0, 12)}`
const heading = (page: Page, name: string, level = 1) =>
  page.getByRole("heading", { level, name, exact: true })

/** Another device: a browser with cookies of its own. */
async function device(browser: Browser) {
  const { viewport, hasTouch, baseURL, locale, timezoneId } =
    test.info().project.use
  const settings = { viewport, hasTouch, baseURL, locale, timezoneId }
  return (await browser.newContext(settings)).newPage()
}

async function signUp(page: Page, username: string) {
  await page.goto("/signup")
  await page.getByLabel("اسمك").fill("أحمد")
  await page.getByRole("radio", { name: "الثاني عشر" }).check()
  await page.getByLabel("اسم المستخدم").fill(username)
  await page.getByLabel("كلمة المرور", { exact: true }).fill(PASSWORD)
  await page.getByRole("button", { name: "أنشئ الحساب" }).click()
  await expect(heading(page, "خطتي")).toBeVisible()
}

async function logIn(page: Page, username: string, password = PASSWORD) {
  await page.goto("/login")
  await fillLogIn(page, username, password)
}

async function fillLogIn(page: Page, username: string, password = PASSWORD) {
  await page.getByLabel("اسم المستخدم").fill(username)
  await page.getByLabel("كلمة المرور", { exact: true }).fill(password)
  await page.getByRole("button", { name: "دخول", exact: true }).click()
  await expect(heading(page, "خطتي")).toBeVisible()
}

/** What must hold on every screen, plus the picture of it. */
async function checkScreen(page: Page, name: string) {
  await page.mouse.move(0, 0)
  await page.evaluate(() => document.fonts.ready)
  const problems = await page.evaluate(() => {
    const found: string[] = []
    const root = document.documentElement
    if (root.scrollWidth > root.clientWidth) found.push("scrolls sideways")
    if (document.querySelectorAll("h1").length !== 1) found.push("not one h1")
    for (const node of document.querySelectorAll("a, button, input")) {
      // On the page itself the sizes are those the design measured (D257).
      if (node.closest("[data-leaf=wide], [data-leaf=whole]")) continue
      const { width, height } = node.getBoundingClientRect()
      if (width > 0 && (height < 44 || width < 44))
        found.push(`small target ${width}x${height}: ${node.outerHTML}`)
    }
    for (const node of document.querySelectorAll("body *"))
      if (
        !node.closest("[data-watermark]") &&
        Number.parseFloat(getComputedStyle(node).fontSize) < 14
      )
        found.push(`text under 14px: ${node.outerHTML}`)
    return found
  })
  expect(problems).toEqual([])
  await page.screenshot({
    path: `.screenshots/account-${name}-${test.info().project.name}.png`,
    fullPage: true,
  })
}

const stopped = (page: Page) =>
  page.locator('[data-study-stop="study_on_another_device"]')

/** Two devices of one student. The first one has the book open. */
async function twoDevices(page: Page, browser: Browser, path = "1") {
  const username = newUsername()
  await signUp(page, username)
  await subscribe(page)
  await page.goto(`/book/${BOOK}/${path}`)
  await expect(page.locator("[data-leaf]")).toBeVisible()
  const other = await device(browser)
  await logIn(other, username)
  return { username, other }
}

test("study is on one device, and moves after the student confirms it", async ({
  page,
  browser,
}) => {
  const { other } = await twoDevices(page, browser)

  await other.goto(`/book/${BOOK}/1`)
  await expect(heading(other, "دراستك مفتوحة على جهاز آخر")).toBeVisible()
  await checkScreen(other, "elsewhere")
  // Looking changed nothing for the first device.
  const placed = page.waitForResponse("**/practice/book-place")
  await page.reload()
  await expect(page.locator("[data-leaf]")).toBeVisible()
  // The place is saved a moment after the page opens. Refused after the move,
  // it would tell this device before its next step.
  await placed

  await other.getByRole("button", { name: "انقل الدراسة إلى هنا" }).click()
  await expect(
    other.getByText(/^آخر موضع محفوظ: .+\d{2}:\d{2}\./),
  ).toBeVisible()
  await checkScreen(other, "move-confirm")
  await other.getByRole("button", { name: "لا، أبقِها هناك" }).click()
  await expect(other.locator("[data-confirm-move]")).toHaveCount(0)
  await other.getByRole("button", { name: "انقل الدراسة إلى هنا" }).click()
  await other.getByRole("button", { name: "نعم، انقلها إلى هنا" }).click()
  await expect(other.locator("[data-leaf]")).toBeVisible()

  // The first one hears of it at its next step, also on a page it had read.
  await page
    .getByRole("navigation", { name: "صفحات الكتاب" })
    .getByRole("link", { name: "الصفحة التالية" })
    .click()
  await expect(stopped(page)).toBeVisible()
  // Everything that is not study is still open there.
  await page.getByRole("link", { name: "افتح موادي" }).click()
  await expect(heading(page, "موادي")).toBeVisible()
})

test("a sheet that is open when study moves keeps what was written", async ({
  page,
  browser,
}) => {
  const { other } = await twoDevices(page, browser)
  const id = `${BOOK}/p001/ex1`
  const key = id.split("/").at(-1)
  await page.goto(`/book/${BOOK}/1?mathlab=${key}`)
  await write(page)
  await expect.poll(async () => (await sheetOf(page, id)).revision).toBe(1)

  await other.goto(`/book/${BOOK}/1?mathlab=${key}`)
  await other.getByRole("button", { name: "انقل الدراسة إلى هنا" }).click()
  await other.getByRole("button", { name: "نعم، انقلها إلى هنا" }).click()
  await write(other)
  await expect.poll(async () => (await sheetOf(other, id)).revision).toBe(2)

  await write(page)
  await expect(stopped(page)).toBeVisible()
  await expect(
    page.getByText("كل اللي كتبته باقي هون على الورقة، بس آخر تعديل ما انحفظ."),
  ).toBeVisible()
  await expect(page.locator("[data-ink]")).toBeVisible()
  await page.screenshot({
    path: `.screenshots/account-sheet-elsewhere-${test.info().project.name}.png`,
  })
  expect((await sheetOf(other, id)).revision).toBe(2)

  // Back here: the two copies meet, and the student chooses (D109).
  await page.getByRole("button", { name: "انقل الدراسة إلى هنا" }).click()
  await page.getByRole("button", { name: "نعم، انقلها إلى هنا" }).click()
  await expect(page.locator("[data-conflict]")).toBeVisible()
  await page.getByRole("button", { name: "كمّل على كتابتي هون" }).click()
  await expect(page.locator("[data-conflict]")).toHaveCount(0)
  await expect
    .poll(async () => (await sheetOf(page, id)).strokes?.length)
    .toBe(2)
})

const sheetOf = async (page: Page, id: string) =>
  (await call(page, "GET", `practice/sheet?activity=${encodeURIComponent(id)}`))
    .body

async function write(page: Page) {
  const paper = page.locator("[data-ink]")
  await paper.scrollIntoViewIfNeeded()
  const box = await paper.boundingBox()
  if (!box) throw new Error("no paper")
  await page.mouse.move(box.x + 60, box.y + 60)
  await page.mouse.down()
  await page.mouse.move(box.x + 160, box.y + 90, { steps: 5 })
  await page.mouse.up()
}

test("unusual switching asks for the password", async ({ page, browser }) => {
  const { other } = await twoDevices(page, browser)
  for (const one of [other, page, other, page, other, page]) {
    const { body } = await call(one, "GET", "students/me/study-device")
    const { version } = body
    const moved = await call(one, "POST", "students/me/study-device", {
      version,
    })
    expect(moved.status).toBe(200)
  }
  await other.goto(`/book/${BOOK}/1`)
  await other.getByRole("button", { name: "انقل الدراسة إلى هنا" }).click()
  const password = other.getByLabel("كلمة المرور", { exact: true })
  await expect(password).toBeFocused()
  await checkScreen(other, "move-password")
  await password.fill("not it")
  const confirm = other.getByRole("button", { name: "نعم، انقلها إلى هنا" })
  await confirm.click()
  await expect(
    other.locator("[data-confirm-move]").getByRole("alert"),
  ).toHaveText("كلمة المرور غير صحيحة. اكتبها مرة ثانية.")
  await password.fill(PASSWORD)
  await confirm.click()
  await expect(other.locator("[data-leaf]")).toBeVisible()
})

test("my devices: which one studies, moving it, and ending sessions", async ({
  page,
  browser,
}) => {
  const { username, other } = await twoDevices(page, browser)
  await other.getByRole("link", { name: "أجهزتي" }).click()
  await other.getByLabel("اسم هذا الجهاز").fill("هاتفي")
  await other.getByRole("button", { name: "أضف هذا الجهاز" }).click()
  await expect(heading(other, "هاتفي", 2)).toBeVisible()
  await expect(other.getByText("الدراسة على هذا الجهاز")).toHaveCount(1)
  const third = await device(browser)
  await logIn(third, username)
  await other.reload()
  // The reload shows the empty shell for a moment; judge the loaded screen.
  await expect(heading(other, "هاتفي", 2)).toBeVisible()
  await checkScreen(other, "devices")

  const mine = other.getByRole("listitem").filter({ hasText: "الجهاز الحالي" })
  await mine.getByRole("button", { name: "انقل الدراسة إلى هنا" }).click()
  await mine.getByRole("button", { name: "نعم، انقلها إلى هنا" }).click()
  await expect(mine.getByText("الدراسة على هذا الجهاز")).toBeVisible()

  const list = other.getByRole("list", { name: "الجلسات المفتوحة" })
  await expect(list.getByRole("listitem")).toHaveCount(3)
  await list
    .getByRole("button", { name: /^إنهاء الجلسة/ })
    .first()
    .click()
  const password = other.getByLabel("كلمة المرور", { exact: true })
  await password.fill("not it")
  await other.getByRole("button", { name: "أنهِ الجلسة", exact: true }).click()
  await expect(password).toHaveAccessibleDescription(
    "كلمة المرور غير صحيحة. اكتبها مرة ثانية.",
  )
  await checkScreen(other, "session-end")
  await password.fill(PASSWORD)
  await other.getByRole("button", { name: "أنهِ الجلسة", exact: true }).click()
  await expect(list.getByRole("listitem")).toHaveCount(2)
  await expect(
    other.getByRole("button", { name: "أنهِ كل الجلسات الأخرى" }),
  ).toHaveCount(0)

  // The one that ended is out, and the other two are not.
  const out = await Promise.all(
    [page, third, other].map(async (one) => {
      const { status } = await call(one, "GET", "students/me")
      return status
    }),
  )
  expect(out.filter((status) => status === 401)).toHaveLength(1)
  expect(out[2]).toBe(200)
})

test("signing up gives a code, and the code sets a new password", async ({
  page,
}) => {
  const username = newUsername()
  await signUp(page, username)
  const card = page.locator("[data-recovery-code]")
  await expect(card).toBeVisible()
  const code = await card.locator("bdi").innerText()
  await checkScreen(page, "new-code")
  await page.getByRole("button", { name: "حفظت الرمز" }).click()
  await expect(card).toHaveCount(0)
  await page.reload()
  await expect(heading(page, "خطتي")).toBeVisible()
  await expect(page.getByText(code)).toHaveCount(0)
  await expect(page.getByText(/ليس عندك رمز/)).toHaveCount(0)
  await page.getByRole("button", { name: "تسجيل الخروج" }).click()

  await page.getByRole("link", { name: "نسيت كلمة المرور" }).click()
  await page.getByLabel("اسم المستخدم").fill(username)
  await page.getByLabel("رمز الاستعادة").fill("0000-0000-0000-0000")
  await page
    .getByLabel("كلمة المرور الجديدة", { exact: true })
    .fill("a new password")
  await page.getByRole("button", { name: "غيّر كلمة المرور" }).click()
  await expect(page.getByRole("alert")).toHaveText(
    "اسم المستخدم أو رمز الاستعادة غير صحيح. راجعهما ثم حاول مرة ثانية.",
  )
  await checkScreen(page, "recover")
  await page.getByLabel("رمز الاستعادة").fill(code.toLowerCase())
  await page.getByRole("button", { name: "غيّر كلمة المرور" }).click()
  await expect(heading(page, "تغيّرت كلمة المرور")).toBeVisible()
  await expect(card.locator("bdi")).not.toHaveText(code)
  await checkScreen(page, "recovered")
  await page.getByRole("link", { name: "ادخل إلى حسابك" }).click()
  await fillLogIn(page, username, "a new password")
})

test("a lost code is replaced after the password", async ({ page }) => {
  await signUp(page, newUsername())
  const old = await page.locator("[data-recovery-code] bdi").innerText()
  await page.getByRole("link", { name: "أجهزتي" }).click()
  await page.getByRole("link", { name: "رمز الاستعادة" }).click()
  await expect(page.getByText(/^عندك رمز أُصدر في/)).toBeVisible()
  await checkScreen(page, "code-page")
  await page.getByLabel("كلمة المرور", { exact: true }).fill(PASSWORD)
  await page.getByRole("button", { name: "استبدال رمز الاستعادة" }).click()
  const code = page.locator("[data-recovery-code] bdi")
  await expect(code).toBeVisible()
  await expect(code).not.toHaveText(old)
})

test("without the code, a person checks and the link sets the password", async ({
  page,
}) => {
  test.skip(!usesStub, "needs the stub's stand-in for the staff")
  const username = newUsername()
  await signUp(page, username)
  await page.getByRole("button", { name: "تسجيل الخروج" }).click()
  await page.getByRole("link", { name: "نسيت كلمة المرور" }).click()
  await page
    .getByRole("link", { name: "ضاع الرمز، أو نسيت اسم المستخدم" })
    .click()
  await page.getByLabel(/^اسم المستخدم/).fill(username)
  await page.getByLabel("ماذا تعرف عن حسابك؟").fill("أحمد، الصف الثاني عشر")
  await checkScreen(page, "help")
  await page.getByRole("button", { name: "أرسل الطلب" }).click()
  await expect(heading(page, "وصل طلبك")).toBeVisible()
  await checkScreen(page, "asked")
  const link = await page.getByLabel("رابط متابعة الطلب").inputValue()

  await page.goto(link)
  await expect(
    page.getByText("طلبك قيد المراجعة. لم يتغيّر الحساب."),
  ).toBeVisible()
  const reference = await page.locator("bdi").first().innerText()
  await page.request.post("/api/v1/recovery/stub-approve", {
    data: { reference },
  })
  await page.reload()
  await checkScreen(page, "approved")
  await page
    .getByLabel("كلمة المرور الجديدة", { exact: true })
    .fill("a new password")
  await page.getByRole("button", { name: "غيّر كلمة المرور" }).click()
  await expect(heading(page, "تغيّرت كلمة المرور")).toBeVisible()
  await page.getByRole("link", { name: "ادخل إلى حسابك" }).click()
  await fillLogIn(page, username, "a new password")
})

test("a sibling signs in on the same browser: the first account is locked, and its writing waits", async ({
  page,
  context,
}) => {
  const [ahmad, omar] = [newUsername(), newUsername()]
  await signUp(page, omar)
  await subscribe(page)
  await page.getByRole("button", { name: "تسجيل الخروج" }).click()
  await signUp(page, ahmad)
  await subscribe(page)
  const id = `${BOOK}/p001/ex1`
  await page.goto(`/book/${BOOK}/1?mathlab=${id.split("/").at(-1)}`)
  await write(page)
  await expect.poll(async () => (await sheetOf(page, id)).revision).toBe(1)

  const tab = await context.newPage()
  await tab.goto("/")
  await tab.getByRole("button", { name: "تسجيل الخروج" }).click()
  await expect(tab).toHaveURL("/login")
  await fillLogIn(tab, omar)
  await write(page)

  await expect(heading(page, "أُقفل هذا الحساب")).toBeVisible()
  await expect(page.getByText(/كتابة لم تُحفظ/)).toBeVisible()
  await expect(page.locator("[data-ink]")).toHaveCount(0)
  await checkScreen(page, "locked")
  // Nothing of it reached Omar.
  expect((await sheetOf(tab, id)).code).toBe("no_sheet")

  await page.getByRole("button", { name: "تبديل الحساب" }).click()
  await expect(page).toHaveURL("/login")
  await fillLogIn(page, ahmad)
  await expect
    .poll(async () => (await sheetOf(page, id)).strokes?.length)
    .toBe(2)
})

test("another student who signs in here finds nothing of the one before", async ({
  page,
}) => {
  const omar = newUsername()
  await signUp(page, omar)
  await subscribe(page)
  await page.getByRole("button", { name: "تسجيل الخروج" }).click()
  await signUp(page, newUsername())
  await subscribe(page)
  const id = `${BOOK}/p001/ex1`
  await page.goto(`/book/${BOOK}/1?mathlab=${id.split("/").at(-1)}`)
  await expect(page.locator("[data-ink]")).toBeVisible()
  // The session ends elsewhere while the last lines wait to be saved.
  await page.context().clearCookies()
  await write(page)
  await expect(page.getByText(/انتهى دخولك لحسابك/)).toBeVisible()
  // Inside the app all the way, so that the tab keeps what is in its memory.
  await page.getByRole("button", { name: "إغلاق" }).click()
  await page.getByRole("link", { name: "ارجع إلى فهرس كتاب الطالب" }).click()
  await page.evaluate(() => window.dispatchEvent(new Event("focus")))
  await page.evaluate(() =>
    document.dispatchEvent(new Event("visibilitychange")),
  )
  // The app may already be on its way to the login page: give it a moment before choosing the other way there.
  await page.waitForURL("**/login", { timeout: 3000 }).catch(() => {})
  if (!page.url().endsWith("/login")) {
    await page.locator("summary").click()
    await page.getByRole("link", { name: "أجهزتي" }).click()
  }
  await fillLogIn(page, omar)
  await page.goto(`/book/${BOOK}/1?mathlab=${id.split("/").at(-1)}`)
  await expect(page.locator("[data-ink]")).toBeVisible()
  expect((await sheetOf(page, id)).code).toBe("no_sheet")
})
