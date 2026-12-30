import { randomUUID } from "node:crypto"
import { expect, type Page, test } from "@playwright/test"

import { call, consent, grant, revoke, subscribe } from "./student"

// Plans, consent and what is locked, on the made-up book. Its first lesson,
// pages 1 to 5, is the trial lesson. Page 6 begins another.
test.skip(!!process.env.API_PROXY_TARGET, "needs the stub's synthetic book")

const TRIAL = "/book/TEST_SE1/1"
const OTHER = "/book/TEST_SE1/6"
const NEEDS_CONSENT =
  "نحتاج موافقة ولي أمرك أولًا، أو موافقتك أنت إذا أتممت 18 سنة."
const NEEDS_PLAN = "هذه الميزة تحتاج اشتراكًا ساريًا."

/** A new student, with neither consent nor a plan. */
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

const heading = (page: Page, name: string) =>
  page.getByRole("heading", { level: 1, name, exact: true })
const locked = (page: Page) => page.locator("[data-locked]")
const screen = (page: Page) => page.locator("dialog[data-full-screen]")
const press = (page: Page, name: string) =>
  page.getByRole("button", { name, exact: true }).click()

/** What must hold on every screen, plus the picture of it. */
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
        Number.parseFloat(getComputedStyle(node).fontSize) < 14
      )
        found.push(`text under 14px: ${node.outerHTML}`)
    const main = [...document.querySelectorAll("main .bg-button")].filter(
      (one) => one.getBoundingClientRect().width > 0,
    )
    if (main.length > 1) found.push(`${main.length} primary buttons`)
    return found
  })
  expect(problems).toEqual([])
  await page.screenshot({
    path: `.screenshots/plans-${name}-${test.info().project.name}.png`,
    fullPage: true,
  })
}

/** A lock is an answer: it is no alert, and nothing asks to try again. */
async function expectLocked(page: Page, code: string, message: string) {
  await expect(locked(page)).toHaveAttribute("data-locked", code)
  await expect(locked(page)).toContainText(message)
  await expect(page.locator("main [role=alert]:not(:empty)")).toHaveCount(0)
  await expect(
    page.getByRole("button", { name: "حاول مرة ثانية" }),
  ).toHaveCount(0)
}

test("without consent or a plan the trial lesson works to its end", async ({
  page,
}) => {
  const refused: string[] = []
  page.on("response", (response) => {
    if (response.status() === 403) refused.push(response.url())
  })
  await signUp(page)
  await page.goto("/subjects")
  await page.locator("[data-book=TEST_SE1]").click()
  await expect(page).toHaveURL(TRIAL)
  await expect(page.getByRole("img", { name: /^صفحة 11 من/ })).toBeAttached()

  await press(page, "فيديو الشرح، مثال 2")
  await expect(screen(page).getByRole("slider")).toBeVisible()
  await screen(page).getByRole("button", { name: "إغلاق" }).click()

  await page.goto("/book/TEST_SE1/3?open=pr1.q1")
  await press(page, "التلميح الأول")
  await expect(page.locator("[data-hint]")).toHaveCount(1)
  const told = page.waitForResponse("**/practice/solutions/opened")
  await press(page, "إظهار الحل")
  expect((await told).status()).toBe(200)
  await page.locator('[data-pair$="/pr1.q2"] [data-open=sheet]').click()
  await press(page, "أضف سطرًا بالكيبورد")
  await page.keyboard.type("5")
  await page.keyboard.press("Enter")
  await expect(screen(page).locator("[data-save-note]")).toHaveText("محفوظ")
  await screen(page).getByRole("button", { name: "إغلاق" }).click()

  await page.goto("/book/TEST_SE1/lesson/1")
  await expect(heading(page, "ختام الدرس")).toBeVisible()
  await expect(
    page.locator('[data-work="أسئلة أظهرت حلّها"] [data-count]'),
  ).toHaveText("1 من 29")
  expect(refused).toEqual([])
  await expect(locked(page)).toHaveCount(0)
})

test("another lesson is locked: marked in the index, and said on its page", async ({
  page,
}) => {
  await signUp(page)
  await page.goto("/subjects/12/الرياضيات")
  const lessons = page.getByRole("listitem")
  await expect(lessons.filter({ hasText: "درس تجريبي" })).toContainText(
    "الدرس التجريبي، مفتوح لك",
  )
  await expect(
    lessons.filter({ hasText: "درس تالٍ" }).getByText("مقفل", { exact: true }),
  ).toBeVisible()
  await expect(
    lessons.filter({ hasText: /^درس ناقص/ }).getByText("مقفل", { exact: true }),
  ).toBeVisible()
  await check(page, "index-locked")

  await page.getByRole("link", { name: /^درس تالٍ/ }).click()
  await expect(page).toHaveURL(OTHER)
  await expect(heading(page, "درس «درس تالٍ» مقفل")).toBeVisible()
  await expectLocked(page, "consent_required", NEEDS_CONSENT)
  await expect(page.locator("[data-leaf]")).toHaveCount(0)
  await check(page, "locked-consent")

  // Its end page, and the other book of the subject, say the same.
  await page.goto("/book/TEST_SE1/lesson/6")
  await expect(heading(page, "درس «درس تالٍ» مقفل")).toBeVisible()
  await expectLocked(page, "consent_required", NEEDS_CONSENT)
  await page.goto("/book/TEST_WB1/5")
  await expectLocked(page, "consent_required", NEEDS_CONSENT)

  await page.getByRole("link", { name: "افتح الدرس التجريبي" }).click()
  await expect(page).toHaveURL(TRIAL)
  await expect(page.locator("[data-leaf]")).toBeVisible()
})

test("a page that is not there is missing, and not locked", async ({
  page,
}) => {
  await signUp(page)
  await page.goto("/book/TEST_SE1/9")
  await expect(heading(page, "هذه الصفحة غير مجهّزة بعد")).toBeVisible()
  await expect(locked(page)).toHaveCount(0)
})

test("a guardian agrees by the link, then a plan opens the lesson, then the consent is withdrawn", async ({
  page,
  browser,
}) => {
  await signUp(page)
  await page.goto(OTHER)
  await page.getByRole("link", { name: "اطلب الموافقة" }).click()
  await expect(page).toHaveURL("/plan/consent")
  await check(page, "consent")
  await press(page, "أنشئ الرابط")
  const link = await page.getByLabel("الرابط لولي أمرك").inputValue()
  expect(link).toMatch(/\/consent#./)
  await check(page, "consent-link")
  await page.context().grantPermissions(["clipboard-read", "clipboard-write"])
  await press(page, "انسخ الرابط")
  await expect(page.getByText("نُسخ الرابط.")).toBeVisible()
  expect(await page.evaluate(() => navigator.clipboard.readText())).toBe(link)

  // On the guardian's own phone, where nobody is signed in.
  const guardian = await (
    await browser.newContext({ viewport: page.viewportSize() })
  ).newPage()
  const asked: string[] = []
  guardian.on("request", (request) => asked.push(request.url()))
  await guardian.goto(link)
  await expect(heading(guardian, "موافقة ولي الأمر")).toBeVisible()
  await expect(guardian.getByText("الطالب: أحمد")).toBeVisible()
  // The words of the API, line by line, and that they are a draft.
  await expect(guardian.locator("[data-consent-text]")).toHaveText(
    "نص تجريبي للموافقة.\nالسطر الثاني من النص.",
  )
  await expect(
    guardian.getByText("هذا النص مسودة، ولم يراجعه محامٍ بعد."),
  ).toBeVisible()
  await check(guardian, "guardian")
  await press(guardian, "أوافق")
  const withdrawal = await guardian.getByLabel("رابط سحب الموافقة").inputValue()
  expect(withdrawal).toMatch(/\/consent\/withdraw#./)
  await check(guardian, "guardian-done")
  // The token is in no address that was asked for.
  const secret = link.split("#")[1]
  expect(asked.filter((url) => url.includes(secret))).toEqual([])
  await guardian.goto("about:blank")
  await guardian.goto(link)
  await expect(
    guardian.getByText("استُعمل هذا الرابط من قبل، وسُجّلت الموافقة."),
  ).toBeVisible()

  await page.reload()
  await expect(page.locator("[data-consent=guardian]")).toContainText(
    "وافق ولي أمرك",
  )
  await check(page, "consent-in-force")
  await page.goto(OTHER)
  await expectLocked(page, "subscription_required", NEEDS_PLAN)
  await check(page, "locked-plan")
  await page.getByRole("link", { name: "افتح باقتي" }).click()
  await expect(page).toHaveURL("/plan")
  await expect(page.getByText("لا توجد لك باقة سارية الآن.")).toBeVisible()
  await check(page, "plan-none")

  await grant(page, "basic")
  await page.goto(OTHER)
  await expect(page.locator("[data-leaf]")).toBeVisible()

  await guardian.goto(withdrawal)
  await check(guardian, "guardian-withdraw")
  await press(guardian, "اسحب موافقتي")
  await expect(
    guardian.getByText("سُحبت الموافقة. بقي الدرس التجريبي فقط متاحًا للطالب."),
  ).toBeVisible()
  await guardian.reload()
  await press(guardian, "اسحب موافقتي")
  await expect(guardian.getByText(/^سُحبت هذه الموافقة من قبل/)).toBeVisible()
  await guardian.context().close()

  // The plan is still there, and opens nothing.
  await page.reload()
  await expectLocked(page, "consent_required", NEEDS_CONSENT)
  await page.goto("/plan")
  await expect(page.locator("[data-plan=basic]")).toContainText(
    "باقتك سارية، ولا تفتح شيئًا قبل الموافقة.",
  )
  await check(page, "plan-no-consent")
  await page.goto(TRIAL)
  await expect(page.locator("[data-leaf]")).toBeVisible()
})

test("a student of 18 agrees alone with the birth date, and can withdraw", async ({
  page,
}) => {
  await signUp(page)
  await grant(page, "basic")
  await page.goto("/plan/consent")
  await page.getByText("أتممت 18 سنة؟ وافق بنفسك").click()
  await expect(page.locator("[data-consent-text]")).toHaveText(
    "نص تجريبي لمن أتم 18 سنة.",
  )
  const born = async (day: string, month: string, year: string) => {
    await page.getByLabel("اليوم").fill(day)
    await page.getByLabel("الشهر").fill(month)
    await page.getByLabel("السنة").fill(year)
    await press(page, "أوافق")
  }
  await born("30", "2", "2000")
  await expect(page.getByText(/^اكتب تاريخ ميلادك كاملًا/)).toBeVisible()
  await born("1", "6", String(new Date().getFullYear() - 16))
  await expect(page.getByText(/^عمرك أقل من 18 سنة/)).toBeVisible()
  await check(page, "consent-under-18")
  const sent = page.waitForRequest(
    (request) =>
      request.url().endsWith("/students/me/consent") &&
      request.method() === "POST",
  )
  await born("٣١", "1", "2000")
  expect((await sent).postDataJSON().birth_date).toBe("2000-01-31")
  await expect(page.locator("[data-consent=self]")).toContainText("وافقت بنفسك")
  // Opened from here, with nothing kept from before the consent.
  await page.goto(OTHER)
  await expect(page.locator("[data-leaf]")).toBeVisible()

  await page.goto("/plan/consent")
  await press(page, "اسحب الموافقة")
  await press(page, "نعم، اسحب الموافقة")
  await expect(page.getByText(/^سُحبت الموافقة في/)).toBeVisible()
  await page.goto(OTHER)
  await expectLocked(page, "consent_required", NEEDS_CONSENT)
})

test("a link that is cut, wrong or closed says so", async ({ page }) => {
  await page.goto("/consent")
  await expect(page.getByText(/^الرابط ناقص/)).toBeVisible()
  await page.goto("/consent#nothing")
  await expect(page.getByText(/^هذا الرابط غير صحيح/)).toBeVisible()
  await expect(page.getByRole("button")).toHaveCount(0)
  await page.goto("/consent/withdraw")
  await expect(page.getByText(/^الرابط ناقص/)).toBeVisible()
  await page.goto("/consent/withdraw#nothing")
  await press(page, "اسحب موافقتي")
  await expect(page.getByText(/^هذا الرابط غير صحيح/)).toBeVisible()

  // Consenting another way closes the links that are still open.
  await signUp(page)
  const { body } = await call(page, "POST", "students/me/consent/link")
  await consent(page)
  await page.goto(body.link)
  await expect(page.getByText(/^انتهت مدة هذا الرابط/)).toBeVisible()
})

test("Basic, Plus and Pro each open their own features, with no price", async ({
  page,
}) => {
  await signUp(page)
  await consent(page)
  const open = page
    .getByRole("region", { name: "ما تفتحه باقتك" })
    .locator("[data-feature]")
  const opened = async () =>
    open.evaluateAll((all) =>
      all.map((one) => one.getAttribute("data-feature")),
    )
  const counted = page.locator("[data-allowance]")
  for (const [plan, features, allowances, review, voice] of [
    ["basic", 43, 1, false, false],
    ["plus", 56, 3, true, false],
    ["pro", 61, 5, true, true],
  ] as const) {
    const id = await grant(page, plan)
    await page.goto("/plan")
    await expect(page.locator(`[data-plan=${plan}]`)).toBeVisible()
    await expect(open).toHaveCount(features)
    await expect(counted).toHaveCount(allowances)
    const keys = await opened()
    expect(keys.includes("mathlab.review_steps")).toBe(review)
    expect(keys.includes("video.voice_dialogue")).toBe(voice)
    await check(page, `plan-${plan}`)
    await revoke(page, id)
  }
  await expect(page.locator("[data-features=Plus]")).toContainText(
    "كل ما في Basic، ويزيد 13",
  )
  await expect(page.locator("[data-not-sold]")).toHaveText(
    "لم يُفتح البيع بعد، ولم يُحدَّد السعر. بعض المزايا ما زالت قيد التجهيز.",
  )
  const text = await page.locator("main").innerText()
  expect(text).not.toMatch(/دينار|JOD|اشترك|اشترِ|ادفع/)
})

test("a plan that ends on an open page locks what is new and saves what is there", async ({
  page,
}) => {
  await signUp(page)
  await consent(page)
  const id = await grant(page, "basic")
  await page.goto(`${OTHER}?mathlab=q1`)
  const note = screen(page).locator("[data-save-note]")
  const type = async (text: string) => {
    await press(page, "أضف سطرًا بالكيبورد")
    await page.keyboard.type(text)
    await page.keyboard.press("Enter")
  }
  await expect(screen(page).locator("[data-solution-sheet]")).toBeVisible()
  await revoke(page, id)
  await type("5")
  await expect(note).toHaveText("محفوظ")
  await type("7")
  await expect(note).toHaveText("جارٍ الحفظ…")
  await expect(note).toHaveText("محفوظ")
  await screen(page).getByRole("button", { name: "إغلاق" }).click()

  await page.locator("[data-open=video]").first().click()
  await expect(
    screen(page).getByRole("heading", { name: "هذا الشرح مقفل" }),
  ).toBeVisible()
  await expect(locked(page)).toContainText(NEEDS_PLAN)
  await check(page, "locked-video")
  await locked(page).getByRole("link", { name: "افتح باقتي" }).click()
  await expect(page).toHaveURL("/plan")
  await expect(screen(page)).toHaveCount(0)
})

test("when consent is withdrawn on an open sheet, it is not saved and not lost", async ({
  page,
}) => {
  await signUp(page)
  await subscribe(page)
  await page.goto(`${OTHER}?mathlab=q1`)
  await expect(screen(page).locator("[data-solution-sheet]")).toBeVisible()
  await call(page, "POST", "students/me/consent/withdraw", {})
  await press(page, "أضف سطرًا بالكيبورد")
  await page.keyboard.type("5")
  await page.keyboard.press("Enter")
  await expect(locked(page)).toContainText(NEEDS_CONSENT)
  await expect(locked(page)).toContainText(
    "كل اللي كتبته باقي هون على الورقة، بس آخر تعديل ما انحفظ.",
  )
  await expect(
    screen(page)
      .getByRole("list", { name: "سطورك المكتوبة بالكيبورد" })
      .getByRole("listitem"),
  ).toHaveCount(1)
  await check(page, "locked-save")
  await consent(page)
  await press(page, "حاول مرة ثانية")
  await expect(screen(page).locator("[data-save-note]")).toHaveText("محفوظ")
  await expect(locked(page)).toHaveCount(0)
})

test("a page read before the lock is locked once its image is refused", async ({
  page,
}) => {
  await signUp(page)
  await subscribe(page)
  // The page after comes along with page 5, without its image.
  const after = page.waitForResponse("**/books/TEST_SE1/pages/6")
  await page.goto("/book/TEST_SE1/5")
  await after
  await call(page, "POST", "students/me/consent/withdraw", {})
  await page.getByRole("link", { name: "ختام الدرس" }).first().click()
  await page.getByRole("link", { name: "الدرس التالي: درس تالٍ" }).click()
  await expect(page).toHaveURL(OTHER)
  await expectLocked(page, "consent_required", NEEDS_CONSENT)
})

for (const [code, message, next] of [
  [
    "feature_not_in_plan",
    "هذه الميزة ليست ضمن باقتك. تبدأ من باقة Plus.",
    "primary",
  ],
  [
    "quota_exhausted",
    "حصتك الباقية من هذه الخدمة لا تكفي في هذه الفترة. بقية مزايا باقتك متاحة.",
    "quiet",
  ],
] as const)
  test(`${code}: locked in place, with the rest still open`, async ({
    page,
  }) => {
    // No route asks for such a feature yet, so the answer is made here.
    const refuse = (url: string) =>
      page.route(url, (route) =>
        route.fulfill({ status: 403, json: { code, message } }),
      )
    await signUp(page)
    await subscribe(page)
    await refuse("**/practice/hints/open")
    await page.goto("/book/TEST_SE1/3?open=pr1.q1")
    await press(page, "التلميح الأول")
    const panel = page.locator("[data-panel]")
    await expect(panel.locator("[data-locked]")).toContainText(message)
    await expect(panel.getByRole("link", { name: "افتح باقتي" })).toBeVisible()
    await expect(panel.getByRole("alert")).toHaveCount(0)
    await expect(
      panel.getByRole("button", { name: "إظهار الحل" }),
    ).toBeVisible()
    await check(page, `hint-${code}`)

    await refuse("**/library/explanation?*")
    await page.goto("/book/TEST_SE1/1?video=ex1")
    await expect(locked(page)).toContainText(message)
    // Nothing pushes a higher plan when an allowance is used up.
    await expect(locked(page).locator(".bg-button")).toHaveCount(
      next === "primary" ? 1 : 0,
    )
  })
