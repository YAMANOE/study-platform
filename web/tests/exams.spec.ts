import { randomUUID } from "node:crypto"
import {
  type Browser,
  type BrowserContext,
  expect,
  type Page,
  test,
} from "@playwright/test"

import { call, consent, subscribe } from "./student"

// The done-test of build step 5 in the browser: D122, D130, D133 and D160.
// The clock of the server and of the page stand still, and only `step` and
// `away` move them, so every time here is exact and no test waits for minutes.
// With EXAMS_REAL the same file runs against the real backend behind a server
// that has the stub's two helpers, `stub/time` and `stub/grant`: one worker.
const REAL = !!process.env.EXAMS_REAL
test.skip(!!process.env.API_PROXY_TARGET && !REAL, "needs the stub's exams")

const PASSWORD = "sunflower"

async function signUp(page: Page, { plan = true, device = true } = {}) {
  const username = `x_${randomUUID().replaceAll("-", "").slice(0, 12)}`
  await page.clock.install()
  await page.goto("/signup")
  await page.getByLabel("اسمك").fill("أحمد")
  await page.getByRole("radio", { name: "الثاني عشر" }).check()
  await page.getByLabel("اسم المستخدم").fill(username)
  await page.getByLabel("كلمة المرور", { exact: true }).fill(PASSWORD)
  await page.getByRole("button", { name: "أنشئ الحساب" }).click()
  await expect(page).toHaveURL("/")
  if (plan && REAL) {
    await consent(page)
    await call(page, "POST", "stub/grant")
  } else if (plan) await subscribe(page)
  if (device) await call(page, "POST", "students/me/devices", { name: "هاتفي" })
  return username
}

/** Moves the server's clock alone. */
const server = (page: Page, seconds: number) =>
  call(page, "POST", "stub/time", { advance_ms: seconds * 1000 })

/** Opens the paper, with both clocks standing still. */
async function start(page: Page, exam = "TEST-UNIT") {
  await server(page, 0)
  await page.goto(`/exams/${exam}`)
  await page.getByRole("button", { name: "ابدأ الامتحان" }).click()
  await expect(question(page)).toBeVisible()
  await stop(page)
}

async function stop(page: Page) {
  const now = await page.evaluate(() => Date.now())
  await page.clock.pauseAt(now + 1000)
  await contact(page)
}

/**
 * Moves the page's clock to its next word with the server, and no further: a
 * quarter of a second is the most that the two clocks may then differ by.
 */
async function contact(page: Page) {
  let answered = false
  const heard = page.waitForResponse("**/presence").then(() => {
    answered = true
  })
  const asked = page.waitForRequest("**/presence").then(() => true)
  const moment = () => new Promise<false>((done) => setTimeout(done, 20, false))
  while (!answered && !(await Promise.race([asked, moment()])))
    await page.clock.runFor(250)
  await heard
}

/** Connected for so many seconds, in steps of the five between contacts. */
async function step(page: Page, seconds: number) {
  for (let passed = 0; passed < seconds; passed += 5) {
    await server(page, 5)
    await contact(page)
  }
}

/** Offline for so long. The server's clock moves from outside the page. */
async function away(page: Page, other: Page, seconds: number) {
  await page.clock.fastForward(seconds * 1000)
  await server(other, seconds)
}

/** Another page of the same student, for what this one cannot do offline. */
async function helper(browser: Browser, context: BrowserContext) {
  const other = await browser.newContext({
    storageState: await context.storageState(),
  })
  const page = await other.newPage()
  await page.goto("/")
  return page
}

const question = (page: Page) => page.locator("[data-question]")
const option = (page: Page, letter: string) =>
  question(page)
    .getByRole("group")
    .getByRole("button", { name: new RegExp(`^${letter}`) })
const saving = (page: Page) => page.locator("[data-saving]")
const left = (page: Page) => page.locator("[data-time-left]")
const lost = (page: Page) => page.locator("[data-lost]")
const receipt = (page: Page) => page.locator("[data-receipt]")
const press = (page: Page, name: string) =>
  page.getByRole("button", { name, exact: true }).click()
const count = (page: Page, of: string) =>
  page.locator(`[data-count=${of}]:visible`)

async function choose(page: Page, letter: string) {
  await option(page, letter).click()
  await expect(saving(page)).toHaveText("حُفظ اختيارك")
}

/** Nothing of the paper is anywhere in the page. */
async function expectHidden(page: Page) {
  await expect(question(page)).toHaveCount(0)
  await expect(page.locator("[data-exam-figure]")).toHaveCount(0)
  await expect(page.locator(".katex")).toHaveCount(0)
  await expect(page.locator("body")).not.toContainText("فما قيمة")
}

async function check(page: Page, name: string) {
  await page.evaluate(() => document.fonts.ready)
  const problems = await page.evaluate(() => {
    const found: string[] = []
    const root = document.documentElement
    if (root.scrollWidth > root.clientWidth) found.push("scrolls sideways")
    if (document.querySelectorAll("h1").length !== 1) found.push("not one h1")
    for (const node of document.querySelectorAll("a, button, input, summary")) {
      // On the page itself the sizes are those the design measured (D257).
      if (node.closest("[data-leaf=wide], [data-leaf=whole]")) continue
      const { width, height } = node.getBoundingClientRect()
      if (width > 0 && (height < 44 || width < 44))
        found.push(`small target ${width}x${height}: ${node.outerHTML}`)
    }
    for (const node of document.querySelectorAll("body *"))
      if (
        !node.closest(".katex, [data-watermark]") &&
        node.getBoundingClientRect().width > 1 &&
        Number.parseFloat(getComputedStyle(node).fontSize) < 14
      )
        found.push(`text under 14px: ${node.outerHTML}`)
    if (
      [...document.querySelectorAll(".bg-button")].filter(
        (one) => one.getBoundingClientRect().width > 0,
      ).length > 1
    )
      found.push("more than one primary button")
    return found
  })
  expect(problems).toEqual([])
  if (!REAL)
    await page.screenshot({
      path: `.screenshots/exams-${name}-${test.info().project.name}.png`,
      fullPage: true,
    })
}

test("the rules come first, and reading them starts nothing", async ({
  page,
}) => {
  await signUp(page)
  await page.goto("/progress")
  await page.getByRole("link", { name: "امتحاناتي" }).click()
  await expect(page.locator("[data-exam]")).toHaveCount(3)
  await check(page, "list")
  await page.locator("[data-exam=TEST-UNIT]").click()

  const rules = page.getByRole("listitem")
  await expect(rules).toHaveCount(6)
  await expect(rules.nth(2)).toContainText("حتى 5 دقائق للامتحان كله")
  await expect(rules.nth(4)).toContainText("لك محاولة واحدة")
  await expect(page.getByText("60 دقيقة")).toBeVisible()
  await check(page, "rules")
  await page.goto("/exams/TEST-SCHOOL")
  await expect(rules.nth(2)).toContainText("امتحان مدرسي محسوب")
  await expect(rules.nth(2)).not.toContainText("يتوقّف")

  const { body } = await call(page, "GET", "exams")
  expect(body.exams.map((one: { attempt: null }) => one.attempt)).toEqual([
    null,
    null,
    null,
  ])
})

test("the paper: a choice, its saved state, the marks and the numbers", async ({
  page,
}) => {
  const heard: string[] = []
  page.on("response", async (response) => {
    if (response.url().includes("/exams"))
      heard.push(await response.text().catch(() => ""))
  })
  await signUp(page)
  await start(page)
  await expect(left(page)).toHaveText("1:00:00")
  await expect(page.locator("[data-watermark]")).toBeVisible()
  await expect(page.locator("[data-exam-figure]")).toBeVisible()
  await expect(question(page).locator("bdi .katex").first()).toBeVisible()
  // No way to a book, a plan or the assistant until it is submitted.
  await expect(page.getByRole("link")).toHaveCount(0)
  await check(page, "paper")

  // Nothing says «saved» before the server does.
  let release = () => {}
  const held = new Promise<void>((done) => {
    release = done
  })
  await page.route("**/answers", async (route) => {
    await held
    await route.continue()
  })
  await option(page, "ب").click()
  await expect(option(page, "ب")).toHaveAttribute("aria-pressed", "true")
  await expect(saving(page)).toHaveText("جارٍ حفظ اختيارك… لم يُحفظ بعد.")
  await check(page, "saving")
  release()
  await expect(saving(page)).toHaveText("حُفظ اختيارك")
  await page.unroute("**/answers")
  await choose(page, "أ")
  await press(page, "علّم للمراجعة")
  await press(page, "السؤال التالي")
  await press(page, "علّم للمراجعة")
  await press(page, "السؤال التالي")
  await choose(page, "ب")

  // Answered and marked at once, and a marked blank is still blank (D132).
  const number = (name: string) =>
    page.getByRole("button", { name, exact: true })
  await expect(number("السؤال 1، مُجاب، معلّم للمراجعة")).toBeVisible()
  await expect(number("السؤال 2، فارغ، معلّم للمراجعة")).toBeVisible()
  await expect(count(page, "answered")).toHaveText("2 مُجابة")
  await expect(count(page, "blank")).toHaveText("7 فارغة")
  await expect(count(page, "marked")).toHaveText("2 للمراجعة")
  await check(page, "numbers")
  await number("السؤال 9، فارغ").click()
  await expect(page.getByRole("heading", { level: 1 })).toHaveText(
    /السؤال 9 من\s9/,
  )

  // A number and its unit are one formula from left to right (D102).
  await number("السؤال 4، فارغ").click()
  await expect(question(page).locator("bdi[dir=ltr]").first()).toHaveText(
    /12\s?cm$/,
  )
  await expect(option(page, "أ").locator("bdi[dir=ltr]")).toContainText("cm")
  await expect(question(page).locator("[data-scrolls]")).toHaveCount(0)
  await check(page, "units")

  // Leaving the page and coming back is the same attempt.
  await page.reload()
  await expect(option(page, "أ")).toHaveAttribute("aria-pressed", "true")
  await number("السؤال 3، مُجاب").click()
  await expect(option(page, "ب")).toHaveAttribute("aria-pressed", "true")

  await page.getByRole("button", { name: "تسليم الامتحان" }).click()
  await expect(count(page, "blank")).toHaveText("فارغة: 7 أسئلة")
  await expect(count(page, "marked")).toHaveText("معلّمة للمراجعة: سؤالان")
  await check(page, "summary")
  await press(page, "ارجع للأسئلة")
  await expect(question(page)).toBeVisible()
  expect(heard.join("")).not.toContain("SECRET")
})

test("two minutes offline and then four: D130's own example", async ({
  page,
  context,
  browser,
}) => {
  await signUp(page)
  await start(page)
  const other = await helper(browser, context)
  await choose(page, "ب")
  await step(page, 10)
  await expect(left(page)).toHaveText("59:50")

  await context.setOffline(true)
  await expect(lost(page)).toHaveAttribute("data-lost", "stopped")
  await expectHidden(page)
  await away(page, other, 120)
  await page.clock.runFor(300)
  await expect(page.locator("[data-allowance]")).toHaveText("03:00")
  await expect(left(page)).toHaveText("59:50")
  await expectHidden(page)
  await check(page, "offline-stopped")

  await context.setOffline(false)
  await expect(question(page)).toBeVisible()
  await expect(left(page)).toHaveText("59:50")
  await expect(option(page, "ب")).toHaveAttribute("aria-pressed", "true")
  await expect(saving(page)).toHaveText("حُفظ اختيارك")
  await page.clock.runFor(100)
  await step(page, 10)
  await expect(left(page)).toHaveText("59:40")

  await context.setOffline(true)
  await expect(lost(page)).toBeVisible()
  await away(page, other, 240)
  await page.clock.runFor(300)
  // Three of the four minutes were stopped. The fourth ran.
  await expect(lost(page)).toHaveAttribute("data-lost", "running")
  await expect(lost(page)).toContainText("انتهت مهلة الانقطاع")
  await expect(left(page)).toHaveText("58:40")
  await expectHidden(page)
  await check(page, "offline-running")

  await context.setOffline(false)
  await expect(question(page)).toBeVisible()
  await expect(left(page)).toHaveText("58:40")
  await expect(option(page, "ب")).toHaveAttribute("aria-pressed", "true")
  await other.context().close()
})

test("the line dies under a choice: it is not said to be saved, and counts once", async ({
  page,
  context,
  browser,
}) => {
  await signUp(page)
  await start(page)
  const other = await helper(browser, context)
  await choose(page, "أ")
  await press(page, "السؤال التالي")

  // The browser thinks that it is online; nothing gets through.
  const sent: string[] = []
  await page.route("**/api/v1/**", (route) => route.abort())
  await page.route("**/answers", async (route) => {
    sent.push(route.request().headers()["idempotency-key"])
    // The server takes it, and the answer is lost on the way back.
    await route.fetch()
    await route.abort()
  })
  await option(page, "ج").click()
  await expect(lost(page)).toBeVisible()
  await expectHidden(page)
  await expect(page.getByText("حُفظ اختيارك")).toHaveCount(0)
  await away(page, other, 30)

  await page.unroute("**/answers")
  await page.unroute("**/api/v1/**")
  await page.clock.runFor(2100)
  await expect(question(page)).toBeVisible()
  await page.getByRole("button", { name: "السؤال 1، مُجاب" }).click()
  await expect(option(page, "أ")).toHaveAttribute("aria-pressed", "true")
  await press(page, "السؤال التالي")
  await expect(option(page, "ج")).toHaveAttribute("aria-pressed", "true")
  await expect(saving(page)).toHaveText("حُفظ اختيارك")
  await expect(left(page)).toHaveText(/^(1:00:00|59:5\d)$/)
  expect(sent).toHaveLength(1)

  await submit(page)
  await expect(receipt(page)).toContainText(/2 من\s9/)
  await other.context().close()
})

async function submit(page: Page) {
  await page.getByRole("button", { name: "تسليم الامتحان" }).click()
  await press(page, "أكّد التسليم")
  await expect(receipt(page)).toBeVisible()
}

test("a counted school exam gives no allowance", async ({
  page,
  context,
  browser,
}) => {
  await signUp(page)
  await start(page, "TEST-SCHOOL")
  const other = await helper(browser, context)
  await choose(page, "أ")

  await context.setOffline(true)
  await expect(lost(page)).toHaveAttribute("data-lost", "running")
  await expect(lost(page)).toContainText(
    "هذا امتحان مدرسي محسوب، فالوقت مستمر أثناء الانقطاع.",
  )
  await away(page, other, 120)
  await page.clock.runFor(300)
  await expect(left(page)).toHaveText("58:00")
  await expectHidden(page)
  await check(page, "offline-school")
  await context.setOffline(false)

  await expect(question(page)).toBeVisible()
  await expect(left(page)).toHaveText("58:00")
  await other.context().close()
})

test("the time ends while offline: handed in once, and seen at the return", async ({
  page,
  context,
  browser,
}) => {
  await signUp(page)
  await start(page)
  const other = await helper(browser, context)
  await choose(page, "أ")

  await context.setOffline(true)
  await expect(lost(page)).toBeVisible()
  await away(page, other, 65 * 60)
  await page.clock.runFor(300)
  await expect(lost(page)).toHaveAttribute("data-lost", "over")
  await expect(left(page)).toHaveText("00:00")
  await expect(lost(page)).toContainText("تُسلَّم آخر إجاباتك المحفوظة تلقائيًا")
  await check(page, "offline-over")
  await context.setOffline(false)

  await expect(receipt(page)).toContainText("انتهى وقت الامتحان")
  await expect(receipt(page)).toContainText(/1 من\s9/)
  await check(page, "time-over")
  const id = await receipt(page).getAttribute("data-receipt")
  await page.reload()
  await expect(receipt(page)).toHaveAttribute("data-receipt", String(id))
  await other.context().close()
})

test("the time ends on the open paper", async ({ page }) => {
  await signUp(page)
  await start(page, "TEST-SCHOOL")
  await choose(page, "أ")
  // All but the last five seconds, as if the page had been silent.
  await server(page, 60 * 60 - 5)
  await page.clock.runFor(5000)
  await expect(left(page)).toHaveText("00:05")
  await server(page, 5)
  await page.clock.runFor(5100)

  await expect(receipt(page)).toContainText("انتهى وقت الامتحان")
  await expectHidden(page)
})

test("«تسليم» twice, and one whose answer is lost: one receipt", async ({
  page,
}) => {
  await signUp(page)
  await start(page)
  await choose(page, "أ")
  const attempt = page.url().split("/").at(-1)

  // The first one arrives, and its answer does not come back.
  await page.route("**/submit", async (route) => {
    await route.fetch()
    await route.abort()
  })
  let through = false
  await page.route(`**/attempts/${attempt}`, (route) =>
    through ? route.continue() : route.abort(),
  )
  await page.getByRole("button", { name: "تسليم الامتحان" }).click()
  await page
    .getByRole("button", { name: "أكّد التسليم" })
    .dblclick({ noWaitAfter: true })
  await expect(
    page.getByRole("heading", { name: "نتحقّق من وصول التسليم" }),
  ).toBeVisible()
  await check(page, "submit-checking")
  through = true
  await page.clock.runFor(2100)

  await expect(receipt(page)).toContainText("سُلّم امتحانك")
  await check(page, "receipt")
  const id = await receipt(page).getAttribute("data-receipt")
  await page.unroute("**/submit")
  const again = await call(page, "POST", `exams/attempts/${attempt}/submit`)
  expect([again.status, again.body.receipt_id]).toEqual([200, id])
})

test("a submission that never arrived returns to the same attempt", async ({
  page,
}) => {
  await signUp(page)
  await start(page)
  await choose(page, "أ")
  await page.route("**/submit", (route) => route.abort())
  await page.getByRole("button", { name: "تسليم الامتحان" }).click()
  await press(page, "أكّد التسليم")
  await expect(lost(page)).toBeVisible()
  await page.clock.runFor(2100)

  await expect(page.getByRole("alert")).toContainText(
    "لم يصل التسليم، وبقي وقت.",
  )
  await expect(option(page, "أ")).toHaveAttribute("aria-pressed", "true")
  await check(page, "submit-missed")
  await page.unroute("**/submit")
  await submit(page)
})

test("a second device goes on with the same attempt, without more time", async ({
  page,
  context,
  browser,
}) => {
  const username = await signUp(page)
  await start(page)
  await choose(page, "أ")
  const other = await helper(browser, context)
  await context.setOffline(true)
  await expect(lost(page)).toBeVisible()
  await away(page, other, 120)
  await context.setOffline(false)
  await expect(question(page)).toBeVisible()
  await expect(left(page)).toHaveText("1:00:00")

  const tablet = await (await browser.newContext()).newPage()
  await tablet.clock.install()
  await tablet.goto("/login")
  await tablet.getByLabel("اسم المستخدم").fill(username)
  await tablet.getByLabel("كلمة المرور", { exact: true }).fill(PASSWORD)
  await tablet.getByRole("button", { name: "دخول" }).click()
  await expect(tablet).toHaveURL("/")
  await call(tablet, "POST", "students/me/devices", { name: "التابلت" })
  await tablet.goto("/exams/TEST-UNIT")
  await tablet.getByRole("link", { name: "أكمل الامتحان" }).click()

  // Looking takes nothing from the first one, and shows nothing of the paper.
  await expect(tablet.locator("[data-elsewhere]")).toContainText("إجابة واحدة")
  await expect(
    tablet.getByLabel("كلمة المرور", { exact: true }),
  ).toHaveAccessibleDescription("اكتبها للتحقّق أنك صاحب الحساب.")
  await expectHidden(tablet)
  await check(tablet, "elsewhere")
  await choose(page, "ب")

  // Three minutes to move: none of them comes back, and the allowance stays.
  await server(other, 180)
  const asked = tablet.getByLabel("كلمة المرور", { exact: true })
  await press(tablet, "أكمل الامتحان من هذا الجهاز")
  await expect(asked).toHaveAccessibleDescription("اكتب كلمة المرور.")
  await asked.fill("not it")
  await press(tablet, "أكمل الامتحان من هذا الجهاز")
  await expect(asked).toHaveAccessibleDescription(
    "كلمة المرور غير صحيحة. اكتبها مرة ثانية.",
  )
  await expect(asked).toBeFocused()
  await check(tablet, "elsewhere-wrong")
  await expectHidden(tablet)
  await choose(page, "ب")
  await asked.fill(PASSWORD)
  await press(tablet, "أكمل الامتحان من هذا الجهاز")
  await expect(option(tablet, "ب")).toHaveAttribute("aria-pressed", "true")
  await expect(left(tablet)).toHaveText("57:00")
  await tablet.context().setOffline(true)
  await expect(tablet.locator("[data-allowance]")).toHaveText(/^0[23]:\d\d$/)
  await tablet.context().setOffline(false)
  await expect(question(tablet)).toBeVisible()

  // The first one is told, and hides the paper.
  await option(page, "ج").click()
  await expect(page.locator("[data-elsewhere]")).toBeVisible()
  await expectHidden(page)
  await submit(tablet)
  const { body } = await call(other, "GET", "exams/TEST-UNIT")
  expect(body.attempt.state).toBe("submitted")
  await tablet.context().close()
  await other.context().close()
})

test("a choice after the submission is refused, and the student is told", async ({
  page,
}) => {
  await signUp(page)
  await start(page)
  await choose(page, "أ")
  // Handed in from another page of the same device.
  const attempt = page.url().split("/").at(-1)
  await call(page, "POST", `exams/attempts/${attempt}/submit`)
  await option(page, "ب").click()

  await expect(page.locator("[data-too-late]")).toHaveText(
    "وصل آخر اختيار لك بعد التسليم، فلم يُحتسب.",
  )
  await expectHidden(page)
  await page.getByRole("link", { name: "افتح النتيجة" }).click()
  await expect(page.locator("[data-score]")).toHaveText(/1 من\s9/)
})

test("the result, the review and a question left blank", async ({ page }) => {
  await signUp(page)
  await start(page)
  await step(page, 10)
  await choose(page, "ب")
  await choose(page, "أ")
  await press(page, "السؤال التالي")
  await choose(page, "ج")
  await submit(page)
  await page.getByRole("link", { name: "افتح النتيجة" }).click()

  await expect(page.locator("[data-score]")).toHaveText(/1 من\s9/)
  await expect(page.locator("[data-percentage]")).toHaveText("11%")
  await expect(page.locator("[data-tally]")).toHaveText(
    /صحيحة: 1 · خاطئة: 1 · دون إجابة:\s7/,
  )
  const review = (id: string) => page.locator(`[data-review=${id}]`)
  await expect(review("q1").locator("[data-spent]")).toHaveText("00:10")
  await review("q1").locator("summary").click()
  await expect(review("q1").locator("[data-changes]")).toHaveText(
    "اختياراتك بالترتيب: ب، ثم أ",
  )
  await review("q2").locator("summary").click()
  await expect(review("q2").locator("[data-state=wrong]")).toContainText(
    "إجابتك",
  )
  await expect(review("q2").locator("[data-state=correct]")).toContainText(
    "الإجابة الصحيحة",
  )
  await expect(review("q2")).toContainText("لماذا إجابتك خاطئة؟")
  await expect(review("q2")).toContainText("طريقة الحل")
  await check(page, "result")

  // The solution of a blank one waits to be asked for (D134).
  await press(page, "لم أُجب (7)")
  await expect(page.locator("[data-review]")).toHaveCount(7)
  await review("q3").locator("summary").click()
  await expect(review("q3")).not.toContainText("طريقة الحل")
  await review("q3").getByRole("button", { name: /^أ/ }).click()
  await expect(review("q3")).toContainText("إجابتك الآن صحيحة.")
  await review("q4").locator("summary").click()
  await review("q4").getByRole("button", { name: "إظهار الحل" }).click()
  await expect(review("q4")).toContainText("طريقة الحل")
  await expect(page.locator("[data-score]")).toHaveText(/1 من\s9/)
  await check(page, "result-blank")

  await page.goto("/exams")
  await expect(page.locator("[data-exam=TEST-UNIT]")).toContainText(/1 من\s9/)
})

test("leaving the page while connected is no lost connection", async ({
  page,
}) => {
  await signUp(page)
  await start(page)
  const said = page.waitForRequest(
    (request) =>
      request.url().endsWith("/presence") &&
      request.postDataJSON().away === true,
  )
  await page.goBack()
  await said
  // What the page read before is read again, on the page's own timers.
  await page.clock.resume()
  await expect(page.getByRole("link", { name: "أكمل الامتحان" })).toBeVisible()
  await server(page, 120)
  await page.getByRole("link", { name: "أكمل الامتحان" }).click()
  await expect(left(page)).toHaveText("58:00")
})

test("a student without a plan, and a fourth device", async ({
  page,
  browser,
}) => {
  const username = await signUp(page, { plan: false, device: false })
  await page.goto("/exams")
  await expect(page.locator("[data-locked]")).toHaveAttribute(
    "data-locked",
    "consent_required",
  )
  await check(page, "locked")
  await page.goto("/exams/TEST-UNIT")
  await expect(page.locator("[data-locked]")).toBeVisible()
  if (REAL) {
    await consent(page)
    await call(page, "POST", "stub/grant")
  } else await subscribe(page)
  for (const name of ["الأول", "الثاني", "الثالث"]) {
    const one = await signIn(browser, username)
    await call(one, "POST", "students/me/devices", { name })
    await one.context().close()
  }
  await page.goto("/exams/TEST-UNIT")
  await press(page, "ابدأ الامتحان")
  await expect(page.getByRole("link", { name: "افتح أجهزتي" })).toBeVisible()
  await check(page, "device")
})

/** Another device of the same student. */
async function signIn(browser: Browser, username: string) {
  const page = await (await browser.newContext()).newPage()
  await page.clock.install()
  await page.goto("/login")
  await page.getByLabel("اسم المستخدم").fill(username)
  await page.getByLabel("كلمة المرور", { exact: true }).fill(PASSWORD)
  await page.getByRole("button", { name: "دخول" }).click()
  await expect(page).toHaveURL("/")
  return page
}

test("an exam starts where the student studies", async ({ page, browser }) => {
  const username = await signUp(page)
  const tablet = await signIn(browser, username)
  const { body } = await call(tablet, "GET", "students/me/study-device")
  const { version } = body
  await call(tablet, "POST", "students/me/study-device", { version })

  await page.goto("/exams/TEST-UNIT")
  await press(page, "ابدأ الامتحان")
  await expect(page.locator("[data-study-stop]")).toContainText(
    "دراستك مفتوحة على جهاز آخر",
  )
  await check(page, "start-elsewhere")
  await press(page, "انقل الدراسة إلى هنا")
  await press(page, "نعم، انقلها إلى هنا")
  await expect(page.locator("[data-study-stop]")).toHaveCount(0)
  await press(page, "ابدأ الامتحان")
  await expect(question(page)).toBeVisible()

  // From «أجهزتي» study leaves the exam only with the password.
  await tablet.goto("/devices")
  await press(tablet, "انقل الدراسة إلى هنا")
  const password = tablet.getByLabel("كلمة المرور", { exact: true })
  await expect(password).toHaveAccessibleDescription(/^عندك امتحان جارٍ\./)
  await check(tablet, "devices-password")
  await password.fill(PASSWORD)
  await press(tablet, "نعم، انقلها إلى هنا")
  await expect(tablet.getByText("الدراسة على هذا الجهاز")).toBeVisible()
  await option(page, "أ").click()
  await expect(page.locator("[data-elsewhere]")).toBeVisible()
  await expectHidden(page)
  await tablet.context().close()
})

test("no hint, explanation or solution in another tab while an exam runs", async ({
  page,
  context,
}) => {
  test.skip(REAL, "the made-up book is only in the stub")
  await signUp(page)
  // Read before the exam: its solution is in this tab's memory.
  const old = await context.newPage()
  await old.goto("/book/TEST_SE1/3?open=pr1.q1")
  const reveal = old.getByRole("button", { name: "إظهار الحل", exact: true })
  await expect(reveal).toBeVisible()
  await start(page)
  // It stands still in every tab, and those here are read as usual.
  await page.clock.resume()
  const closed = (one: Page) => one.locator("[data-help-closed]")
  const words = "عندك امتحان جارٍ. التلميحات والشرح والحلول تفتح بعد تسليمه."

  await reveal.click()
  await expect(closed(old).filter({ hasText: words }).last()).toBeVisible()
  await expect(old.locator("[data-solution]")).toHaveCount(0)
  await expect(old.getByRole("button", { name: "إظهار الحل" })).toHaveCount(0)

  const fresh = await context.newPage()
  await fresh.goto("/book/TEST_SE1/3?open=pr1.q1")
  await expect(closed(fresh)).toHaveCount(1)
  await expect(closed(fresh)).toContainText(words)
  await expect(fresh.locator("[data-solution], [data-hint]")).toHaveCount(0)
  await check(fresh, "help-closed")
  // The page itself can be read, and the explanation cannot.
  await expect(fresh.locator("[data-leaf]")).toBeVisible()
  await fresh.goto("/book/TEST_SE1/1?video=ex1")
  // The page under it says the same, once for all of its questions.
  const video = fresh.locator("dialog [data-help-closed]")
  await expect(video).toContainText(words)
  await check(fresh, "explanation-closed")
  await video.getByRole("link", { name: "ارجع إلى الامتحان" }).click()
  await expect(question(fresh)).toBeVisible()
  await submit(fresh)

  // Open again, in the tab that was refused too.
  await old.reload()
  await reveal.click()
  await expect(old.locator("[data-solution]")).toHaveCSS("filter", "none")
  await expect(closed(old)).toHaveCount(0)
})

test("the result of one exam waits while another one runs", async ({
  page,
}) => {
  await signUp(page)
  await start(page)
  await submit(page)
  const first = page.url().split("/").at(-1)
  await page.clock.resume()
  await start(page, "TEST-SCHOOL")
  await page.clock.resume()

  await page.goto(`/result/${first}`)
  await expect(page.locator("[data-help-closed]")).toBeVisible()
  await expect(page.locator("[data-review]")).toHaveCount(0)
  await check(page, "result-closed")
  await page.getByRole("link", { name: "ارجع إلى الامتحان" }).click()
  await submit(page)
  await page.goto(`/result/${first}`)
  await expect(page.locator("[data-score]")).toBeVisible()
})

test("a fault of the platform: the clock stands still, and the page says why", async ({
  page,
}) => {
  test.skip(REAL, "a fault stops every student's clock")
  await signUp(page)
  await start(page)
  const fault = page.locator("[data-fault]")
  await step(page, 10)
  await expect(left(page)).toHaveText("59:50")
  await expect(fault).toHaveCount(0)

  await call(page, "POST", "stub/fault", { open: true })
  await step(page, 20)
  await expect(fault).toHaveText(
    "عندنا عطل في المنصة، فالوقت متوقّف الآن. لا ينقص من وقتك شيء، ويعود العدّ عندما ينتهي العطل.",
  )
  await expect(left(page)).toHaveText("59:50")
  await check(page, "fault")
  // The student can go on answering.
  await choose(page, "أ")

  await call(page, "POST", "stub/fault", { open: false })
  await contact(page)
  await expect(fault).toHaveCount(0)
  await step(page, 10)
  await expect(left(page)).toHaveText("59:40")
})

test("too many requests cut nobody off: the paper stays and the choice waits", async ({
  page,
}) => {
  await signUp(page)
  await start(page)
  await choose(page, "أ")
  let refused = 0
  await page.route(/\/(answers|presence)$/, (route) => {
    refused += 1
    return route.fulfill({
      status: 429,
      headers: { "Retry-After": "30" },
      json: { detail: "Too many requests" },
    })
  })
  await option(page, "ب").click()
  await expect(saving(page)).toHaveText("جارٍ حفظ اختيارك… لم يُحفظ بعد.")
  await page.clock.runFor(12_000)
  await expect.poll(() => refused).toBeGreaterThan(3)
  await expect(question(page)).toBeVisible()
  await expect(option(page, "ب")).toHaveAttribute("aria-pressed", "true")

  await page.unroute(/\/(answers|presence)$/)
  await page.clock.runFor(2100)
  await expect(saving(page)).toHaveText("حُفظ اختيارك")
  await submit(page)
  await page.getByRole("link", { name: "افتح النتيجة" }).click()
  await page.locator("[data-review=q1] summary").click()
  await expect(page.locator("[data-review=q1] [data-changes]")).toHaveText(
    "اختياراتك بالترتيب: أ، ثم ب",
  )
})

test("the exam of a lesson opens from the lesson's end", async ({ page }) => {
  test.skip(REAL, "the made-up book is only in the stub")
  await signUp(page)
  await page.goto("/book/TEST_SE1/lesson/6")
  await page.getByRole("link", { name: "افتح الامتحان" }).click()
  await expect(
    page.getByRole("heading", { level: 1, name: "امتحان الدرس الأول" }),
  ).toBeVisible()
})
