import { randomUUID } from "node:crypto"
import { expect, type Page, test } from "@playwright/test"

const PASSWORD = "sunflower"
const NAME = "أحمد"
const usesStub = !process.env.API_PROXY_TARGET

const newUsername = () => `t_${randomUUID().replaceAll("-", "").slice(0, 12)}`

const heading = (page: Page, name: string) =>
  page.getByRole("heading", { level: 1, name, exact: true })

/** The two fields every sign-up needs besides the username and password. */
async function fillNameAndGrade(page: Page) {
  await page.getByLabel("اسمك").fill(NAME)
  await page.getByRole("radio", { name: "الثاني عشر" }).check()
}

async function signUp(page: Page, username: string, phone = "") {
  await page.goto("/signup")
  await fillNameAndGrade(page)
  await page.getByLabel("اسم المستخدم").fill(username)
  await page.getByLabel("كلمة المرور", { exact: true }).fill(PASSWORD)
  await page.getByLabel("رقم هاتف العائلة (اختياري)").fill(phone)
  await page.getByRole("button", { name: "أنشئ الحساب" }).click()
  await expect(heading(page, "خطتي")).toBeVisible()
}

async function logIn(page: Page, username: string) {
  await page.goto("/login")
  await page.getByLabel("اسم المستخدم").fill(username)
  await page.getByLabel("كلمة المرور", { exact: true }).fill(PASSWORD)
  await page.getByRole("button", { name: "دخول", exact: true }).click()
  await expect(heading(page, "خطتي")).toBeVisible()
}

async function addThisDevice(page: Page, name: string) {
  await page.getByRole("link", { name: "أجهزتي" }).click()
  await page.getByLabel("اسم هذا الجهاز").fill(name)
  await page.getByRole("button", { name: "أضف هذا الجهاز" }).click()
  await expect(page.getByRole("heading", { level: 2, name })).toBeVisible()
  await expect(page.getByText("الجهاز الحالي")).toBeVisible()
}

/** What must hold on every screen, plus the picture of it. */
async function checkScreen(page: Page, name: string) {
  await page.mouse.move(0, 0)
  await page.evaluate(() => document.fonts.ready)
  const problems = await page.evaluate(() => {
    const found: string[] = []
    const root = document.documentElement
    if (root.lang !== "ar" || root.dir !== "rtl") found.push("not Arabic RTL")
    if (root.scrollWidth > root.clientWidth) found.push("scrolls sideways")
    if (document.querySelectorAll("h1").length !== 1) found.push("not one h1")
    const loaded = [...document.fonts].filter((f) => f.status === "loaded")
    if (!loaded.some((f) => f.family.includes("IBM Plex Sans Arabic")))
      found.push("font not loaded")
    for (const node of document.querySelectorAll("a, button, input")) {
      const { width, height } = node.getBoundingClientRect()
      if (width > 0 && (height < 44 || width < 44))
        found.push(`small target ${width}x${height}: ${node.outerHTML}`)
    }
    for (const node of document.querySelectorAll("body *")) {
      if (Number.parseFloat(getComputedStyle(node).fontSize) < 14)
        found.push(`text under 14px: ${node.outerHTML}`)
    }
    return found
  })
  expect(problems).toEqual([])
  await page.screenshot({
    path: `.screenshots/${name}-${test.info().project.name}.png`,
  })
}

test("a logged-out visitor is sent to log in", async ({ page }) => {
  for (const path of ["/", "/subjects", "/progress", "/devices"]) {
    await page.goto(path)
    await expect(page).toHaveURL("/login")
  }
  await checkScreen(page, "login")
})

test("sign up, move around, log out", async ({ page }, info) => {
  // The stub has books; this one is about a platform that has none yet.
  await page.route("**/api/v1/library/books", (route) =>
    route.fulfill({ json: { books: [] } }),
  )
  const username = newUsername()
  await signUp(page, username.toUpperCase(), "٠٧٩ 000 0000")
  await expect(page.getByText(NAME, { exact: true })).toBeVisible()
  await expect(page.getByText(username)).toHaveCount(0)
  await checkScreen(page, "plan-empty")

  const nav = page.getByRole("navigation")
  await expect(nav.getByRole("link")).toHaveText(["خطتي", "موادي", "تقدّمي"])
  const box = await nav.boundingBox()
  if (info.project.name === "phone") expect(box?.y).toBeGreaterThan(700)
  else expect(box?.y).toBeLessThan(100)

  for (const [name, path, picture] of [
    ["موادي", "/subjects", "subjects-empty"],
    ["تقدّمي", "/progress", "progress-empty"],
  ]) {
    await nav.getByRole("link", { name }).click()
    await expect(page).toHaveURL(path)
    await expect(heading(page, name)).toBeVisible()
    await expect(nav.locator("[aria-current=page]")).toHaveText(name)
    await checkScreen(page, picture)
  }

  await page.reload()
  await expect(heading(page, "تقدّمي")).toBeVisible()
  await page.goto("/login")
  await expect(page).toHaveURL("/")

  await page.getByRole("button", { name: "تسجيل الخروج" }).click()
  await expect(page).toHaveURL("/login")
  await page.goto("/subjects")
  await expect(page).toHaveURL("/login")
})

test("sign-up says what is wrong with each field", async ({ page }) => {
  await page.goto("/signup")
  const username = page.getByLabel("اسم المستخدم")
  await username.fill("أحمد")
  await page.getByLabel("كلمة المرور", { exact: true }).fill("abc")
  await page.getByLabel("رقم هاتف العائلة (اختياري)").fill("079")
  await page.getByRole("button", { name: "أنشئ الحساب" }).click()

  const name = page.getByLabel("اسمك")
  await expect(name).toBeFocused()
  await expect(name).toHaveAccessibleDescription("اكتب اسمك، من 2 إلى 30 خانة.")
  await expect(
    page.getByRole("radiogroup", { name: "صفّك" }),
  ).toHaveAccessibleDescription("اختر صفّك.")
  await expect(username).toHaveAttribute("aria-invalid", "true")
  await expect(username).toHaveAccessibleDescription(/استخدم أحرفًا إنجليزية/)
  await expect(
    page.getByLabel("كلمة المرور", { exact: true }),
  ).toHaveAccessibleDescription("اكتب كلمة مرور من 8 خانات على الأقل.")
  await expect(page.getByText(/اكتب رقم الهاتف من 8 إلى 15/)).toBeVisible()
  await checkScreen(page, "signup-errors")

  await fillNameAndGrade(page)
  await username.fill("ahmad_2011")
  const password = page.getByLabel("كلمة المرور", { exact: true })
  await password.fill("Ahmad_2011")
  await page.getByLabel("رقم هاتف العائلة (اختياري)").fill("")
  await page.getByRole("button", { name: "أنشئ الحساب" }).click()
  await expect(password).toHaveAccessibleDescription(
    "اختر كلمة مرور مختلفة عن اسم المستخدم.",
  )
  await expect(password).toBeFocused()
  await checkScreen(page, "signup-filled")
})

test("a taken username is refused, then a new one works", async ({ page }) => {
  const taken = newUsername()
  await signUp(page, taken)
  await page.getByRole("button", { name: "تسجيل الخروج" }).click()
  await expect(page).toHaveURL("/login")

  await page.goto("/signup")
  await fillNameAndGrade(page)
  const username = page.getByLabel("اسم المستخدم")
  await username.fill(taken)
  await page.getByLabel("كلمة المرور", { exact: true }).fill(PASSWORD)
  await page.getByRole("button", { name: "أنشئ الحساب" }).click()
  await expect(
    page.getByText("اسم المستخدم هذا مأخوذ. اختر اسمًا آخر."),
  ).toBeVisible()
  await expect(username).toBeFocused()

  await username.fill(newUsername())
  await page.getByRole("button", { name: "أنشئ الحساب" }).click()
  await expect(heading(page, "خطتي")).toBeVisible()
})

test("log in: wrong password, then the right one by keyboard", async ({
  page,
}) => {
  const username = newUsername()
  await signUp(page, username)
  await page.getByRole("button", { name: "تسجيل الخروج" }).click()

  await page.getByLabel("اسم المستخدم").fill(username)
  const password = page.getByLabel("كلمة المرور", { exact: true })
  await password.fill("wrong")
  await password.press("Enter")
  await expect(page.getByRole("alert")).toHaveText(
    "اسم المستخدم أو كلمة المرور غير صحيحة. راجعهما ثم حاول مرة ثانية.",
  )
  await checkScreen(page, "login-refused")

  await page.getByRole("button", { name: "إظهار كلمة المرور" }).click()
  await expect(password).toHaveAttribute("type", "text")
  await password.fill(PASSWORD)
  await password.press("Enter")
  await expect(heading(page, "خطتي")).toBeVisible()
})

test("the primary button follows its recipe in every state", async ({
  page,
}, info) => {
  await page.goto("/login")
  const button = page.getByRole("button", { name: "دخول", exact: true })
  await expect(button).toHaveCSS(
    "background-image",
    "linear-gradient(rgb(26, 114, 228) 0%, rgb(15, 95, 203) 100%)",
  )
  await button.hover()
  // Touch screens have no hover, so there the gradient stays until the press.
  if (info.project.name === "desktop") {
    await expect(button).toHaveCSS("background-image", "none")
    await expect(button).toHaveCSS("background-color", "rgb(16, 93, 194)")
  }
  await page.mouse.down()
  await expect(button).toHaveCSS("background-image", "none")
  await expect(button).toHaveCSS("background-color", "rgb(12, 74, 156)")
})

test("lockout and a lost connection are explained", async ({ page }) => {
  test.skip(!usesStub, "needs the stub's locked_out account")
  await page.goto("/login")
  await page.getByLabel("اسم المستخدم").fill("locked_out")
  await page.getByLabel("كلمة المرور", { exact: true }).fill("x")
  const submit = page.getByRole("button", { name: "دخول", exact: true })
  await submit.click()
  await expect(page.getByRole("alert")).toHaveText(
    /حاول مرة ثانية بعد الساعة\s\d{2}:\d{2}\./,
  )
  await page.route("**/api/**", (route) => route.abort())
  await submit.click()
  await expect(page.getByRole("alert")).toHaveText(/لم يصل الطلب إلى الخادم/)
})

test("a retried sign-up keeps its operation id", async ({ page }) => {
  const ids: (string | undefined)[] = []
  await page.route("**/api/v1/students/", async (route) => {
    ids.push(route.request().headers()["idempotency-key"])
    // The first request reaches the API, but its answer is lost on the way.
    if (ids.length === 1) {
      await route.fetch()
      await route.abort()
    } else await route.continue()
  })
  await page.goto("/signup")
  await fillNameAndGrade(page)
  await page.getByLabel("اسم المستخدم").fill(newUsername())
  await page.getByLabel("كلمة المرور", { exact: true }).fill(PASSWORD)
  const submit = page.getByRole("button", { name: "أنشئ الحساب" })
  await submit.click()
  await expect(page.getByRole("alert")).toHaveText(/لم يصل الطلب/)
  await submit.click()
  await expect(heading(page, "خطتي")).toBeVisible()
  expect(ids).toHaveLength(2)
  expect(ids[0]).toBe(ids[1])
})

test("API down on an inner page: an explanation and a way to retry", async ({
  page,
}) => {
  await signUp(page, newUsername())
  await page.route("**/api/**", (route) => route.abort())
  await page.reload()
  await expect(heading(page, "لم تُفتح الصفحة")).toBeVisible()
  await page.unroute("**/api/**")
  await page.getByRole("button", { name: "حاول مرة ثانية" }).click()
  await expect(heading(page, "خطتي")).toBeVisible()
})

test("unknown address, keyboard focus, and no outside requests", async ({
  page,
  baseURL,
}) => {
  const outside: string[] = []
  page.on("request", (request) => {
    const url = request.url()
    if (!url.startsWith(`${baseURL}/`) && !url.startsWith("data:"))
      outside.push(url)
  })
  await page.goto("/nothing-here")
  await expect(heading(page, "هذه الصفحة غير موجودة")).toBeVisible()
  await page.keyboard.press("Tab")
  const link = page.getByRole("link", { name: "افتح خطتي" })
  await expect(link).toBeFocused()
  await expect(link).toHaveCSS("outline", "3px solid rgb(15, 87, 184)")
  await signUp(page, newUsername())
  expect(outside).toEqual([])
})

test("my devices: a fourth replaces one, and removing the one in use signs out", async ({
  browser,
}, info) => {
  const username = newUsername()
  const { viewport, hasTouch, baseURL, locale, timezoneId } = info.project.use
  const open = async () =>
    (
      await browser.newContext({
        viewport,
        hasTouch,
        baseURL,
        locale,
        timezoneId,
      })
    ).newPage()

  const phone = await open()
  await signUp(phone, username)
  await phone.getByRole("link", { name: "أجهزتي" }).click()
  await expect(heading(phone, "أجهزتي")).toBeVisible()
  await expect(phone.getByText("لم تُسجَّل أجهزة بعد.")).toBeVisible()
  await checkScreen(phone, "devices-empty")
  await addThisDevice(phone, "هاتفي القديم")
  await expect(
    phone.getByRole("button", { name: "أضف هذا الجهاز" }),
  ).toHaveCount(0)

  // The same browser is the same device after signing in again.
  await phone.getByRole("button", { name: "تسجيل الخروج" }).click()
  await expect(phone).toHaveURL("/login")
  await logIn(phone, username)
  await phone.getByRole("link", { name: "أجهزتي" }).click()
  await expect(phone.getByText("الجهاز الحالي")).toBeVisible()

  for (const name of ["التابلت", "اللابتوب"]) {
    const page = await open()
    await logIn(page, username)
    await addThisDevice(page, name)
  }

  const fourth = await open()
  await logIn(fourth, username)
  await fourth.getByRole("link", { name: "أجهزتي" }).click()
  await expect(
    fourth.getByText(
      "هذا الجهاز غير مسجّل. اختر جهازًا قديمًا لإزالته، ثم أضف هذا الجهاز.",
    ),
  ).toBeVisible()
  await expect(fourth.getByText(/^آخر نشاط: .+، \d{2}:\d{2}$/)).toHaveCount(3)
  await checkScreen(fourth, "devices-full")

  await fourth
    .getByRole("button", { name: "إزالة الجهاز: هاتفي القديم" })
    .click()
  const password = fourth.getByLabel("كلمة المرور", { exact: true })
  await expect(password).toBeFocused()
  await checkScreen(fourth, "devices-remove")
  await password.fill("not the password")
  const confirm = fourth.getByRole("button", { name: "أزل الجهاز وأنهِ جلسته" })
  await confirm.click()
  await expect(password).toHaveAccessibleDescription(
    "كلمة المرور غير صحيحة. اكتبها مرة ثانية.",
  )
  await password.fill(PASSWORD)
  await confirm.click()
  await expect(fourth.getByText("هاتفي القديم")).toHaveCount(0)
  await addThisDevice(fourth, "هاتفي الجديد")
  await checkScreen(fourth, "devices-current")

  // The removed phone was signed in until now.
  await phone.reload()
  await expect(phone).toHaveURL("/login")

  await fourth
    .getByRole("button", { name: "إزالة الجهاز: هاتفي الجديد" })
    .click()
  await fourth.getByLabel("كلمة المرور", { exact: true }).fill(PASSWORD)
  await fourth.getByRole("button", { name: "أزل الجهاز وأنهِ جلسته" }).click()
  await expect(fourth).toHaveURL("/login")
})
