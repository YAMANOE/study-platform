import { randomUUID } from "node:crypto"
import { expect, type Locator, type Page, test } from "@playwright/test"

import { makeAccount } from "./student"

// The screens before the account: the landing page, the four steps and the
// log-in. The codes that are not right are of tests/stub-api.mjs.
test.skip(!!process.env.API_PROXY_TARGET, "the codes are the stub's")

const PASSWORD = "sunflower"
const newUsername = () => `t_${randomUUID().replaceAll("-", "").slice(0, 10)}`

const heading = (page: Page, name: string) =>
  page.getByRole("heading", { level: 1, name, exact: true })
const go = (page: Page, name: string) =>
  page.getByRole("button", { name, exact: true })
const username = (page: Page) => page.getByLabel("اسم المستخدم")
const password = (page: Page) => page.getByLabel("كلمة المرور", { exact: true })
const phone = (page: Page) => page.getByLabel("رقم هاتف العائلة")
const email = (page: Page) => page.getByLabel("بريدك الشخصي")
const code = (page: Page) => page.getByLabel("الرمز، 6 أرقام")
const problem = (field: Locator, text: string | RegExp) =>
  Promise.all([
    expect(field).toHaveAttribute("aria-invalid", "true"),
    expect(field).toHaveAccessibleDescription(text),
  ])

/** What must hold on every entry screen, plus the picture of it. */
async function check(page: Page, name: string) {
  await page.evaluate(() => document.fonts.ready)
  const problems = await page.evaluate(() => {
    const found: string[] = []
    const root = document.documentElement
    if (root.scrollWidth > root.clientWidth) found.push("scrolls sideways")
    if (document.querySelectorAll("h1").length !== 1) found.push("not one h1")
    for (const node of document.querySelectorAll<HTMLElement>(
      "a, button, input",
    )) {
      if (!node.checkVisibility({ visibilityProperty: true })) continue
      const { offsetWidth: width, offsetHeight: height } = node
      if (height < 44 || width < 44)
        found.push(`small target ${width}x${height}: ${node.outerHTML}`)
    }
    return found
  })
  expect(problems).toEqual([])
  await page.screenshot({
    path: `.screenshots/entry-${name}-${test.info().project.name}.png`,
  })
}

async function fillAccount(page: Page, name: string) {
  await username(page).fill(name)
  await password(page).fill(PASSWORD)
  await phone(page).fill("079 123 4567")
  await email(page).fill("yazan@example.com")
  await expect(page.getByText("الاسم متاح")).toBeVisible()
}

async function toVerify(page: Page, name = newUsername()) {
  await page.goto("/signup")
  await fillAccount(page, name)
  await go(page, "متابعة").click()
  await expect(heading(page, "أكّد رقم العائلة")).toBeVisible()
  return name
}

async function toClass(page: Page, name = newUsername()) {
  await toVerify(page, name)
  await code(page).fill("123456")
  await expect(page.getByText("الرمز صحيح")).toBeVisible()
  await go(page, "تأكيد").click()
  await expect(heading(page, "جهّز رفّك")).toBeVisible()
  return name
}

async function fillClass(page: Page) {
  await page.getByLabel("اسمك").fill("يزن")
  await page.getByRole("radio", { name: "الثاني عشر" }).check({ force: true })
  await page
    .getByRole("radio", { name: "الصحي", exact: true })
    .check({ force: true })
}

test("from the landing page to the recovery code", async ({ page }) => {
  await page.goto("/")
  await expect(heading(page, "هذا كتابك. اضغط على أي سؤال.")).toBeVisible()
  await check(page, "landing")
  await page.getByRole("link", { name: "إنشاء حساب" }).click()
  await expect(page).toHaveURL("/signup")
  await expect(heading(page, "أنشئ حسابًا جديدًا")).toBeFocused()
  const name = newUsername()
  await fillAccount(page, name.toUpperCase())
  // Capitals become small as they are typed, and the page shows the name.
  await expect(username(page)).toHaveValue(name)
  await expect(page.locator(".nm")).toHaveText(name)
  await check(page, "account")
  await go(page, "متابعة").click()

  await expect(heading(page, "أكّد رقم العائلة")).toBeVisible()
  await expect(page.getByText("079 123 4567")).toBeVisible()
  await code(page).pressSequentially("١٢٣٤٥٦")
  await expect(page.getByText("الرمز صحيح")).toBeVisible()
  await check(page, "verify")
  await go(page, "تأكيد").click()

  await fillClass(page)
  await expect(page.getByText("رفّك جاهز.")).toBeAttached()
  await check(page, "class")
  const made = page.waitForRequest("**/signups/finish")
  await go(page, "أنشئ الحساب").click()
  expect((await made).postDataJSON()).toMatchObject({
    name: "يزن",
    grade: 12,
    track: "health",
    adult: false,
  })

  await expect(heading(page, "احتفظ برمز الاستعادة")).toBeVisible()
  const shown = await page.locator("[data-code]").innerText()
  expect(shown).toMatch(/^[0-9A-Z]{4}(-[0-9A-Z]{4}){3}$/)
  expect(await page.locator(".code .hw").count()).toBe(16)
  await go(page, "متابعة").click()
  const kept = page.getByRole("checkbox", { name: "كتبت الرمز واحتفظت به" })
  await expect(kept).toBeFocused()
  await expect(kept).toHaveAccessibleDescription(
    "اكتب الرمز على ورقة أولًا، ثم ضع العلامة.",
  )
  await kept.check({ force: true })
  await check(page, "code")
  // No way back to a step whose account is made.
  await page.goBack()
  await expect(page).toHaveURL("/signup/code")
  await page
    .getByRole("checkbox", { name: "كتبت الرمز واحتفظت به" })
    .check({ force: true })
  await go(page, "متابعة").click()
  await expect(page).toHaveURL("/plan/consent")
  // Nothing of it stays in the browser for a sibling.
  expect(await page.evaluate(() => sessionStorage.getItem("signup"))).toBeNull()
})

test("the landing question: a hint is free, and the solution needs an account", async ({
  page,
}) => {
  await page.goto("/")
  const question = page.getByRole("button", { name: /فجد ميل المماس/ })
  await expect(question).toHaveAttribute("aria-expanded", "false")
  await question.click()
  await expect(page.getByText(/ابدأ باشتقاق/)).toBeVisible()
  await page.getByRole("button", { name: "أعطني التلميح الثاني" }).click()
  await expect(
    page.getByRole("heading", { name: "التلميح الثاني جاهز، والحل بعده." }),
  ).toBeFocused()
  await check(page, "landing-gate")
  await page.getByRole("link", { name: "أنشئ حسابًا وشوف الحل" }).click()
  await expect(page).toHaveURL("/signup")
})

test("the footer's pages that are not built say so", async ({ page }) => {
  await page.goto("/")
  await page.getByRole("link", { name: "سياسة الخصوصية" }).click()
  await expect(heading(page, "سياسة الخصوصية")).toBeVisible()
  await expect(page.getByText("هذه الصفحة غير جاهزة بعد.")).toBeVisible()
  await page.goto("/soon/nothing")
  await expect(heading(page, "هذه الصفحة غير موجودة")).toBeVisible()
})

test("step 1 says what is wrong with each field", async ({ page }) => {
  await page.goto("/signup")
  await go(page, "متابعة").click()
  await expect(username(page)).toBeFocused()
  await problem(username(page), "اكتب اسم مستخدم تدخل به.")
  await problem(password(page), "اكتب كلمة مرور من 8 خانات أو أكثر.")
  await problem(phone(page), "اكتب رقم هاتف العائلة.")
  await problem(email(page), "اكتب بريدك الشخصي.")
  await check(page, "account-empty")

  for (const [typed, text] of [
    ["أحمد", "اكتبه بالإنجليزية. بدّل لغة لوحة المفاتيح."],
    ["ah mad", "احذف الفراغ، أو ضع _ مكانه."],
    ["ah-mad", "احذف الرموز. المسموح منها _ فقط."],
    ["a".repeat(33), "الاسم طويل. اختصره إلى 32 خانة."],
  ]) {
    await username(page).fill(typed)
    await problem(username(page), text)
  }
  await username(page).fill("a")
  await expect(username(page)).toHaveAttribute("aria-invalid", "false")
  await password(page).fill("abc")
  await problem(username(page), "الاسم قصير. أكمله إلى خانتين.")
  await phone(page).fill("079")
  await problem(password(page), "كلمة المرور قصيرة. أكملها إلى 8 خانات.")
  await email(page).fill("yazan@mail")
  await problem(phone(page), "اكتب الرقم كاملًا: 079 123 4567")
  await phone(page).fill("+1 202 555 0100")
  await problem(email(page), "اكتبه كاملًا: name@mail.com")
  await username(page).fill("ahmad_2011")
  await problem(phone(page), "اكتب رقم هاتف أردني يبدأ بـ 077 أو 078 أو 079.")
  await password(page).fill("Ahmad_2011")
  await problem(password(page), "هذه نفس اسم المستخدم. اختر كلمة غيرها.")
})

test("a taken username offers another one", async ({ page, browser }) => {
  const taken = newUsername()
  const other = await browser.newPage({
    baseURL: test.info().project.use.baseURL,
  })
  await makeAccount(other, taken)
  await other.close()
  await page.goto("/signup")
  await username(page).fill(taken)
  await problem(username(page), /هذا الاسم مأخوذ. اختر غيره./)
  await page.getByRole("button", { name: `جرّب ${taken}_27` }).click()
  await expect(username(page)).toHaveValue(`${taken}_27`)
  await expect(username(page)).toBeFocused()
  await expect(page.getByText("الاسم متاح")).toBeVisible()
})

test("Enter goes from field to field, and only the last one continues", async ({
  page,
}) => {
  await page.goto("/signup")
  await username(page).fill(newUsername())
  await username(page).press("Enter")
  await expect(password(page)).toBeFocused()
  await password(page).fill(PASSWORD)
  await password(page).press("Enter")
  await expect(phone(page)).toBeFocused()
  await phone(page).fill("0791234567")
  await phone(page).press("Enter")
  await expect(email(page)).toBeFocused()
  await email(page).fill("yazan@example.com")
  await expect(page.getByText("الاسم متاح")).toBeVisible()
  await email(page).press("Enter")
  await expect(page).toHaveURL("/signup/verify")
})

test("step 2: each refusal of the code, and another code", async ({ page }) => {
  await page.clock.install()
  await toVerify(page)
  const again = page.getByRole("button", { name: /^أرسل الرمز مرة ثانية/ })
  await expect(again).toHaveAttribute("aria-disabled", "true")
  await go(page, "تأكيد").click()
  await problem(code(page), "اكتب الرمز الذي وصل إلى الرقم.")
  await code(page).fill("123")
  await go(page, "تأكيد").click()
  await problem(code(page), "أكمل الرمز إلى 6 أرقام.")
  await code(page).fill("000000")
  await problem(code(page), "الرمز غير صحيح. تأكد منه واكتبه من جديد.")
  await check(page, "verify-wrong")
  // A digit after a refusal starts a new code.
  await code(page).press("End")
  await code(page).press("7")
  await expect(code(page)).toHaveValue("7")
  await expect(again).toHaveAttribute("aria-disabled", "true")

  await code(page).fill("222222")
  await problem(code(page), "محاولات كثيرة على هذا الرمز. اطلب رمزًا جديدًا.")
  await code(page).fill("111111")
  await problem(code(page), "انتهت مدة الرمز. اطلب رمزًا جديدًا.")
  // Only a new one helps, so there is no waiting for it.
  await expect(again).toHaveAttribute("aria-disabled", "false")
  await again.click()
  await expect(
    page.getByText("أرسلنا رمزًا جديدًا إلى الرقم نفسه."),
  ).toBeVisible()
  await expect(code(page)).toHaveValue("")
  await expect(code(page)).toBeFocused()
  await expect(again).toHaveAttribute("aria-disabled", "true")
  await page.clock.fastForward(31_000)
  await expect(again).toHaveAttribute("aria-disabled", "false")

  // A code copied with a space in it.
  await page.evaluate(() => {
    const data = new DataTransfer()
    data.setData("text/plain", "123 456")
    document.activeElement?.dispatchEvent(
      new ClipboardEvent("paste", { clipboardData: data, bubbles: true }),
    )
    document.execCommand("insertText", false, "123 456")
  })
  await expect(code(page)).toHaveValue("123456")
  await expect(page.getByText("الرمز صحيح")).toBeVisible()
})

test("a number that has all its accounts is said at its field", async ({
  page,
}) => {
  await toVerify(page)
  await code(page).fill("333333")
  await expect(page).toHaveURL("/signup")
  await problem(phone(page), /أكبر عدد من الحسابات/)
  await expect(phone(page)).toBeFocused()
  // Another number gets a code of its own, in the same sign-up.
  const changed = page.waitForRequest("**/signups/contact")
  await phone(page).fill("0781234567")
  await expect(page.getByText("الاسم متاح")).toBeVisible()
  await go(page, "متابعة").click()
  expect((await changed).postDataJSON().family_phone).toBe("+962781234567")
  await expect(page.getByText("078 123 4567")).toBeVisible()
})

test("codes that cannot be sent are explained, at both steps", async ({
  page,
}) => {
  const refuse = (path: string, status: number, code: string, after = "") =>
    page.route(`**/signups/${path}`, (route) =>
      route.fulfill({
        status,
        json: { code },
        headers: after ? { "Retry-After": after } : {},
      }),
    )
  await page.goto("/signup")
  await fillAccount(page, newUsername())
  await refuse("", 503, "channel_unavailable")
  await go(page, "متابعة").click()
  await expect(
    page.getByText("لا نستطيع إرسال الرمز الآن. حاول مرة ثانية بعد قليل."),
  ).toBeVisible()
  await expect(page).toHaveURL("/signup")
  await page.unroute("**/signups/")
  await go(page, "متابعة").click()
  await code(page).fill("111111")
  await problem(code(page), /انتهت مدة الرمز/)
  await refuse("code", 429, "too_many_codes", "600")
  await page.getByRole("button", { name: /^أرسل الرمز مرة ثانية/ }).click()
  await problem(
    code(page),
    /طُلبت رموز كثيرة. حاول مرة ثانية بعد الساعة\s\d{2}:\d{2}\./,
  )
})

test("a confirmation whose answer was lost is found again", async ({
  page,
}) => {
  await toVerify(page)
  await page.route("**/signups/confirm", async (route) => {
    await route.fetch()
    await route.abort()
  })
  await code(page).fill("123456")
  await problem(code(page), /لم يصل الطلب إلى الخادم/)
  await page.unroute("**/signups/confirm")
  await page.reload()
  await expect(page.getByText("الرمز صحيح")).toBeVisible()
  await go(page, "تأكيد").click()
  await expect(heading(page, "جهّز رفّك")).toBeVisible()
})

test("an email of another account is said at its field", async ({ page }) => {
  await toClass(page)
  await fillClass(page)
  await page.route("**/signups/finish", (route) =>
    route.fulfill({ status: 409, json: { code: "email_in_use" } }),
  )
  await go(page, "أنشئ الحساب").click()
  await expect(page).toHaveURL("/signup")
  await problem(email(page), "على هذا البريد حساب آخر. اكتب غيره.")
})

test("step 3 says what is missing", async ({ page }) => {
  await toClass(page)
  await go(page, "أنشئ الحساب").click()
  const name = page.getByLabel("اسمك")
  await expect(name).toBeFocused()
  await problem(name, "اكتب اسمك.")
  await expect(
    page.getByRole("radiogroup", { name: "الصف" }),
  ).toHaveAccessibleDescription("اختر صفّك.")
  await name.fill("يزن7")
  await problem(name, "اكتب الاسم بالحروف فقط.")
  await name.fill("ي")
  await page.getByRole("radio", { name: "الثاني عشر" }).check({ force: true })
  await problem(name, "أكمل اسمك إلى حرفين على الأقل.")
  await name.fill("يزن")
  await go(page, "أنشئ الحساب").click()
  await expect(
    page.getByRole("radiogroup", { name: "الحقل" }),
  ).toHaveAccessibleDescription("اختر حقلك.")
  await check(page, "class-missing")
  // Grade 11 has no field to choose.
  await page.getByRole("radio", { name: "الحادي عشر" }).check({ force: true })
  await expect(page.getByRole("radiogroup", { name: "الحقل" })).toHaveCount(0)
})

test("the fields are the server's: its names, its order, and its refusal", async ({
  page,
}) => {
  const fields = [
    { key: "arts", name: "حقل جديد", subjects: null },
    { key: "health", name: "الصحي", subjects: null },
  ]
  let fails = true
  await page.route("**/api/v1/study-fields", (route) =>
    fails
      ? route.fulfill({ status: 503, json: {} })
      : route.fulfill({ json: { grade: 12, fields } }),
  )
  await toClass(page)
  await page.getByLabel("اسمك").fill("يزن")
  await page.getByRole("radio", { name: "الثاني عشر" }).check({ force: true })
  const group = page.getByRole("radiogroup", { name: "الحقل" })
  await expect(group).toHaveAccessibleDescription(/^لم تصل قائمة الحقول/)
  fails = false
  await go(page, "أنشئ الحساب").click()
  await expect(group.locator("label")).toHaveText(["حقل جديد", "الصحي"])
  await group.getByRole("radio", { name: "حقل جديد" }).check({ force: true })
  // The stub knows no such field: the list is asked for again, and has it no more.
  fields.shift()
  await go(page, "أنشئ الحساب").click()
  await expect(page.getByText(/^لم تُقبل هذه البيانات/)).toBeVisible()
  await expect(group.locator("label")).toHaveText(["الصحي"])
  await expect(group.getByRole("radio", { checked: true })).toHaveCount(0)
})

test("Back and Forward keep every step as it was", async ({ page }) => {
  const name = await toClass(page)
  await page.getByLabel("اسمك").fill("يزن")
  await page.goBack()
  await expect(heading(page, "أكّد رقم العائلة")).toBeVisible()
  await expect(code(page)).toHaveValue("123456")
  await expect(page.getByText("الرمز صحيح")).toBeVisible()
  await page.goBack()
  await expect(username(page)).toHaveValue(name)
  await expect(password(page)).toHaveValue(PASSWORD)
  await expect(email(page)).toHaveValue("yazan@example.com")
  await expect(page.getByText("الاسم متاح")).toBeVisible()
  await page.goForward()
  await page.goForward()
  await expect(page.getByLabel("اسمك")).toHaveValue("يزن")
  // Going on without a change sends no second code.
  await page.goBack()
  await page.goBack()
  let sent = 0
  page.on("request", (request) => {
    if (/signups\/(code|contact)?$/.test(request.url())) sent += 1
  })
  await go(page, "متابعة").click()
  await expect(heading(page, "جهّز رفّك")).toBeVisible()
  expect(sent).toBe(0)
})

test("a refresh keeps what was typed, and never the password", async ({
  page,
}) => {
  const name = newUsername()
  await page.goto("/signup")
  await fillAccount(page, name)
  await page.reload()
  await expect(username(page)).toHaveValue(name)
  await expect(phone(page)).toHaveValue("079 123 4567")
  await expect(email(page)).toHaveValue("yazan@example.com")
  await expect(password(page)).toHaveValue("")
  const kept = () =>
    page.evaluate(() =>
      JSON.stringify([{ ...localStorage }, { ...sessionStorage }]),
    )
  expect(await kept()).not.toContain(PASSWORD)

  await password(page).fill(PASSWORD)
  await expect(page.getByText("الاسم متاح")).toBeVisible()
  await go(page, "متابعة").click()
  await code(page).fill("123")
  await page.reload()
  await expect(code(page)).toHaveValue("123")
  await code(page).fill("123456")
  await go(page, "تأكيد").click()
  await fillClass(page)
  await page.getByRole("checkbox").check({ force: true })
  await page.reload()
  await expect(page.getByLabel("اسمك")).toHaveValue("يزن")
  await expect(page.getByRole("radio", { name: "الثاني عشر" })).toBeChecked()
  await expect(page.getByRole("radio", { name: "الصحي" })).toBeChecked()
  await expect(page.getByRole("checkbox")).toBeChecked()
  expect(await kept()).not.toContain(PASSWORD)

  // The server has the password and this page does not: the account is made,
  // it is asked for once, and the recovery code still comes.
  await go(page, "أنشئ الحساب").click()
  await expect(page).toHaveURL("/login")
  await expect(
    page.getByText("حسابك جاهز. اكتب كلمة المرور لتدخل."),
  ).toBeVisible()
  await expect(username(page)).toHaveValue(name)
  await password(page).fill(PASSWORD)
  await go(page, "دخول").click()
  await expect(heading(page, "احتفظ برمز الاستعادة")).toBeVisible()
  // Shown once: after a refresh it can only be replaced.
  await page.reload()
  await expect(page).toHaveURL("/recovery-code")
})

test("a step cannot be opened before the ones it needs", async ({ page }) => {
  for (const path of ["/signup/verify", "/signup/class", "/signup/code"]) {
    await page.goto(path)
    await expect(page).toHaveURL("/signup")
  }
  await toVerify(page)
  await page.goto("/signup/class")
  await expect(page).toHaveURL("/signup/verify")
})

test("a retried last step keeps its operation id", async ({ page }) => {
  await toClass(page)
  const ids: (string | undefined)[] = []
  await page.route("**/signups/finish", async (route) => {
    ids.push(route.request().headers()["idempotency-key"])
    // The first request reaches the API, but its answer is lost on the way.
    if (ids.length === 1) {
      await route.fetch()
      await route.abort()
    } else await route.continue()
  })
  await fillClass(page)
  await go(page, "أنشئ الحساب").click()
  await expect(page.getByText(/لم يصل الطلب/)).toBeVisible()
  await check(page, "class-problem")
  await go(page, "أنشئ الحساب").click()
  await expect(heading(page, "احتفظ برمز الاستعادة")).toBeVisible()
  expect(ids).toHaveLength(2)
  expect(ids[0]).toBe(ids[1])
})

test("what the last step finds is said at the step it belongs to", async ({
  page,
}) => {
  await toClass(page)
  await fillClass(page)
  const refuse = (status: number, code: string) =>
    page.route("**/signups/finish", (route) =>
      route.fulfill({ status, json: { code } }),
    )
  await refuse(409, "username_taken")
  await go(page, "أنشئ الحساب").click()
  await expect(page).toHaveURL("/signup")
  await problem(username(page), /هذا الاسم مأخوذ/)

  await page.goBack()
  await expect(heading(page, "جهّز رفّك")).toBeVisible()
  await page.unroute("**/signups/finish")
  await refuse(404, "signup_not_found")
  await go(page, "أنشئ الحساب").click()
  await expect(page).toHaveURL("/signup")
  await expect(page.getByText(/مرّ وقت طويل على تسجيلك/)).toBeVisible()
})

test("without an answer about the name the student still goes on", async ({
  page,
}) => {
  await page.route("**/signups/username", (route) => route.abort())
  await page.goto("/signup")
  await username(page).fill(newUsername())
  await password(page).fill(PASSWORD)
  await phone(page).fill("0791234567")
  await email(page).fill("yazan@example.com")
  await expect(page.locator(".ready")).toBeVisible()
  await go(page, "متابعة").click()
  await expect(page).toHaveURL("/signup/verify")
})

test("log in: what is missing, a wrong password, and the way in", async ({
  page,
}) => {
  const name = newUsername()
  await makeAccount(page, name)
  await page.context().clearCookies()
  await page.goto("/login")
  const alert = page.getByRole("alert")
  await go(page, "دخول").click()
  await expect(alert).toHaveText("اكتب اسم المستخدم وكلمة المرور.")
  await expect(username(page)).toBeFocused()
  await username(page).fill("يزن")
  await expect(alert).toHaveText(
    "اسم المستخدم بالإنجليزية. بدّل لغة لوحة المفاتيح.",
  )
  await username(page).fill(name.toUpperCase())
  await username(page).press("Enter")
  await expect(password(page)).toBeFocused()
  await go(page, "دخول").click()
  await expect(alert).toHaveText("اكتب كلمة المرور.")
  await password(page).fill("wrong")
  await password(page).press("Enter")
  await expect(alert).toContainText("اسم المستخدم أو كلمة المرور غير صحيحة.")
  await check(page, "login-wrong")
  await password(page).fill(PASSWORD)
  await expect(alert).toBeEmpty()
  await password(page).press("Enter")
  await expect(
    page.getByRole("heading", { level: 1, name: /^أهلًا / }),
  ).toBeVisible()
  // A student who is in has no landing page and no log-in.
  await page.goto("/login")
  await expect(page).toHaveURL("/")
  await expect(
    page.getByRole("heading", { level: 1, name: /^أهلًا / }),
  ).toBeVisible()
})

test("long names fit on the page and on the strip", async ({ page }) => {
  const name = `w${randomUUID().replaceAll("-", "")}`.slice(0, 32)
  await toClass(page, name)
  await page.getByLabel("اسمك").fill("عبد الرحمن محمد عبد الله الع")
  await page.getByRole("radio", { name: "الحادي عشر" }).check({ force: true })
  await check(page, "class-long")
  await go(page, "أنشئ الحساب").click()
  await expect(heading(page, "احتفظ برمز الاستعادة")).toBeVisible()
  await check(page, "code-long")
  await page.waitForTimeout(1200)
  const fits = await page.evaluate(() => {
    const box = (selector: string) =>
      document.querySelector(selector)?.getBoundingClientRect() ?? new DOMRect()
    const [ink, copy, strip] = [box(".uname"), box(".copy"), box(".strip")]
    const beside = ink.left >= copy.right - 8 || ink.bottom <= copy.top + 12
    return beside && ink.left > strip.left && ink.width > 100
  })
  expect(fits).toBe(true)
})

test.describe("less motion", () => {
  test.use({ contextOptions: { reducedMotion: "reduce" } })

  test("nothing moves, and the code is there at once", async ({ page }) => {
    const still = async () =>
      expect(await page.evaluate(() => document.getAnimations().length)).toBe(0)
    await page.goto("/")
    await expect(heading(page, "هذا كتابك. اضغط على أي سؤال.")).toBeVisible()
    await still()
    await page.getByRole("button", { name: /فجد ميل المماس/ }).click()
    await page.getByRole("button", { name: "إظهار الحل" }).click()
    await still()
    await toClass(page)
    await still()
    await fillClass(page)
    await still()
    await go(page, "أنشئ الحساب").click()
    await expect(heading(page, "احتفظ برمز الاستعادة")).toBeVisible()
    const hidden = await page
      .locator(".code .hw")
      .evaluateAll(
        (strokes) =>
          strokes.filter(
            (stroke) =>
              Number.parseFloat(getComputedStyle(stroke).strokeDashoffset) > 0,
          ).length,
      )
    expect(hidden).toBe(0)
    await still()
  })
})
