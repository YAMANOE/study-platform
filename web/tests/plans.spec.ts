import { randomUUID } from "node:crypto"
import { expect, type Page, test } from "@playwright/test"
import { expectPlayer, leave, screen } from "./explain"
import { smallTargets } from "./keys"
import { call, consent, grant, makeAccount, revoke, subscribe } from "./student"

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
  await makeAccount(page, `p_${randomUUID().replaceAll("-", "").slice(0, 12)}`)
  await expect(page).toHaveURL("/")
}

const heading = (page: Page, name: string) =>
  page.getByRole("heading", { level: 1, name, exact: true })
const locked = (page: Page) => page.locator("[data-locked]")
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
  problems.push(
    ...(await smallTargets(
      page,
      "a, button, input, summary",
      ".rd-leaf:not(.rd-phone), [data-leaf=whole]",
    )),
  )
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
    // «لوحتي» and «موادي» need the consent themselves. They are not the lesson.
    if (
      response.status() === 403 &&
      !/progress\/(home|books)$/.test(response.url()) &&
      // The page after the lesson is asked for quietly, as he comes near it.
      !response.url().endsWith("/pages/6")
    )
      refused.push(response.url())
  })
  await signUp(page)
  await page.goto("/subjects/12/الرياضيات")
  await page.getByRole("link", { name: "افتح الدرس التجريبي" }).click()
  await expect(page).toHaveURL(TRIAL)
  await expect(page.getByRole("img", { name: /^صفحة 11 من/ })).toBeAttached()

  await press(page, "فيديو الشرح، مثال 2")
  await expectPlayer(page, "before")
  await leave(page)

  await page.goto("/book/TEST_SE1/3?open=pr1.q1")
  await press(page, "التلميح الأول")
  await expect(page.locator("[data-hint]")).toHaveCount(1)
  const told = page.waitForResponse("**/practice/solutions/opened")
  await press(page, "إظهار الحل")
  expect((await told).status()).toBe(200)
  await page.keyboard.press("Escape")
  await page
    .locator('[data-shown] [data-pair$="/pr1.q2"] [data-open=sheet]')
    .click()
  await press(page, "إدخال رياضي")
  await page.keyboard.type("5")
  await page.keyboard.press("Enter")
  await expect(screen(page).locator("[data-save-note]")).toHaveText(
    "كتابتك محفوظة",
  )
  await leave(page)

  await page.goto("/book/TEST_SE1/lesson/1")
  await expect(heading(page, "ختام الدرس")).toBeVisible()
  // One of the 29 questions has work on it.
  await expect(page.locator("[data-left]")).toHaveText("28 تمرينًا غير مكتمل")
  expect(refused).toEqual([])
  await expect(locked(page)).toHaveCount(0)
})

test("another lesson is locked: marked in the index, and said on its page", async ({
  page,
}) => {
  await signUp(page)
  await page.goto("/book/TEST_SE1")
  const lessons = page.getByRole("main").getByRole("listitem")
  await expect(lessons.filter({ hasText: "درس تجريبي" })).toContainText(
    "الدرس التجريبي، مفتوح لك",
  )
  await expect(
    lessons.filter({ hasText: "درس تالٍ" }).getByText("مقفل", { exact: true }),
  ).toBeVisible()
  await check(page, "index-locked")

  await page
    .getByRole("link", { name: /^درس تالٍ/ })
    .first()
    .click()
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
  await expect(heading(guardian, "موافقتك على حساب أحمد")).toBeVisible()
  // The words of the API and no others, each part under its own name.
  const words = guardian.locator("[data-consent-text]")
  const rows = words.locator("details")
  await expect(rows.locator("summary")).toHaveText([
    "ماذا نجمع",
    "لماذا",
    "أين تُخزَّن",
    "سحب الموافقة",
    "ماذا لن ترى؟",
  ])
  await expect(rows.locator(".con-a")).toHaveText([
    "سطر تجريبي أول، وفيه فاصلة.",
    "سطر تجريبي ثانٍ.",
    "سطر تجريبي ثالث.وجملة بعده.",
    "سطر تجريبي رابع.",
    "هذه الصفحة لا تعرض علامات الطالب ولا محادثاته.",
  ])
  await expect(
    words.getByText("سطر تجريبي أخير، قرأت ما سبق وأوافق عليه."),
  ).toBeVisible()
  expect(
    await rows.evaluateAll((all) =>
      all.map((one) => (one as HTMLDetailsElement).open),
    ),
  ).toEqual([true, false, false, false, false])
  await expect(
    guardian.getByText("هذا النص مسودة، ولم يراجعه محامٍ بعد."),
  ).toBeVisible()
  // The slip says whose account it is by the first name alone (D272).
  await expect(guardian.locator("[data-slip] dl")).toHaveText(
    "الاسمأحمدالحسابطالب، أقل من 18 سنةيفتح بعد الموافقةالحساب كاملًا",
  )
  await expect(guardian.getByText("الثاني عشر", { exact: true })).toHaveCount(0)
  await check(guardian, "guardian")

  // The names come before the tick, and the tick before the two keys.
  await rows.locator("summary").first().focus()
  for (const _ of [1, 2, 3, 4, 5]) await guardian.keyboard.press("Tab")
  const tick = guardian.getByRole("checkbox", { name: /^قرأت ما سبق/ })
  await expect(tick).toBeFocused()
  const [agree, refuse] = ["أوافق", "لا أوافق"].map((name) =>
    guardian.getByRole("button", { name, exact: true }),
  )
  await guardian.keyboard.press("Tab")
  await expect(agree).toBeFocused()
  await guardian.keyboard.press("Tab")
  await expect(refuse).toBeFocused()

  // Not read, or refused: nothing is sent.
  const answers = () => asked.filter((url) => url.endsWith("/consents/"))
  await agree.click()
  await expect(tick).toBeFocused()
  await expect(tick).toHaveAccessibleDescription(
    "اقرأ ما سبق، ثم ضع العلامة هنا.",
  )
  await refuse.click()
  await expect(
    guardian.getByRole("heading", { name: "لم تُسجَّل موافقة" }),
  ).toBeFocused()
  await check(guardian, "guardian-refused")
  await press(guardian, "ارجع إلى الموافقة")
  await expect(tick).toBeFocused()
  await expect(tick).not.toBeChecked()
  expect(answers()).toEqual([])

  await tick.check()
  await agree.click()
  await expect(
    guardian.getByRole("heading", { name: "سُجّلت موافقتك" }),
  ).toBeFocused()
  expect(answers()).toHaveLength(1)
  await expect(guardian.locator("[data-slip]")).toContainText("تمت الموافقة")
  const withdrawal = await guardian.getByLabel("رابط سحب الموافقة").inputValue()
  expect(withdrawal).toMatch(/\/consent\/withdraw#./)
  await guardian
    .context()
    .grantPermissions(["clipboard-read", "clipboard-write"])
  await press(guardian, "انسخ رابط السحب")
  await expect(guardian.getByText("نُسخ رابط السحب")).toBeVisible()
  expect(await guardian.evaluate(() => navigator.clipboard.readText())).toBe(
    withdrawal,
  )
  await check(guardian, "guardian-done")
  // The token is in no address that was asked for.
  const secret = link.split("#")[1]
  expect(asked.filter((url) => url.includes(secret))).toEqual([])
  await guardian.goto("about:blank")
  await guardian.goto(link)
  await expect(heading(guardian, "استُعمل هذا الرابط من قبل")).toBeVisible()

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
  await expect(heading(page, "هذا الرابط غير صحيح")).toBeVisible()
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
  await expect(heading(page, "انتهت صلاحية الرابط")).toBeVisible()
  await expect(page.getByText("لم تُسجَّل أي موافقة بهذا الرابط.")).toBeVisible()
  await check(page, "guardian-expired")
})

test("the guardian's page shows a first name, and nothing more of what it is sent", async ({
  page,
}) => {
  await signUp(page)
  const { body } = await call(page, "POST", "students/me/consent/link")
  const answer = { name: "" }
  await page.route("**/consents/open", async (route) => {
    const response = await route.fetch()
    const json = await response.json()
    json.student_name = answer.name
    json.grade = 12
    await route.fulfill({ response, json })
  })
  for (const [name, shown, hidden] of [
    ["سارة محمود التجريبي", "سارة", "محمود"],
    ["عبد الرحمن خالد", "عبد الرحمن", "خالد"],
    ["نور الدين علي", "نور الدين", "علي"],
  ]) {
    answer.name = name
    await page.goto("about:blank")
    await page.goto(body.link)
    await expect(heading(page, `موافقتك على حساب ${shown}`)).toBeVisible()
    const all = await page.locator("main").textContent()
    expect(all).not.toContain(`${shown} ${hidden}`)
    expect(
      await page.evaluate(
        () => document.documentElement.scrollWidth - innerWidth,
      ),
    ).toBeLessThanOrEqual(0)
  }

  // The words changed while they were read: read again, and tick again.
  await page.route("**/consents/", (route) =>
    route.fulfill({ status: 409, json: { code: "consent_text_changed" } }),
  )
  const tick = page.getByRole("checkbox")
  await tick.check()
  await press(page, "أوافق")
  await expect(page.getByText(/^تغيّر النص بعد أن فتحت الصفحة/)).toBeVisible()
  await expect(tick).not.toBeChecked()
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
    await press(page, "إدخال رياضي")
    await page.keyboard.type(text)
    await page.keyboard.press("Enter")
  }
  await expect(screen(page).locator("[data-ink]")).toBeVisible()
  await revoke(page, id)
  await type("5")
  await expect(note).toHaveText("كتابتك محفوظة")
  await type("7")
  await expect(note).toHaveText("نحفظ كتابتك")
  await expect(note).toHaveText("كتابتك محفوظة")
  await leave(page)

  await page.locator("[data-shown] [data-open=video]").first().click()
  await expect(
    screen(page).getByRole("heading", { name: "هذا الشرح مقفل" }),
  ).toBeVisible()
  await expect(locked(page)).toContainText(NEEDS_PLAN)
  await check(page, "locked-video")
  // A page of the book under it can say the same.
  await screen(page).getByRole("link", { name: "افتح باقتي" }).click()
  await expect(page).toHaveURL("/plan")
  await expect(screen(page)).toHaveCount(0)
})

test("when consent is withdrawn on an open sheet, it is not saved and not lost", async ({
  page,
}) => {
  await signUp(page)
  await subscribe(page)
  await page.goto(`${OTHER}?mathlab=q1`)
  await expect(screen(page).locator("[data-ink]")).toBeVisible()
  await call(page, "POST", "students/me/consent/withdraw", {})
  await press(page, "إدخال رياضي")
  await page.keyboard.type("5")
  await page.keyboard.press("Enter")
  await expect(screen(page).locator("[data-locked]")).toContainText(
    NEEDS_CONSENT,
  )
  await expect(screen(page).locator("[data-locked]")).toContainText(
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
  await expect(screen(page).locator("[data-save-note]")).toHaveText(
    "كتابتك محفوظة",
  )
  await expect(screen(page).locator("[data-locked]")).toHaveCount(0)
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
