import { randomUUID } from "node:crypto"
import { expect, type Page, test } from "@playwright/test"

import { subscribe } from "./student"

// «موادي», the index, the place in each book, hints, and the lesson's end, on
// the made-up book in synthetic-book.mjs.
test.skip(!!process.env.API_PROXY_TARGET, "needs the stub's synthetic book")

const SUBJECT = "/subjects/12/الرياضيات"

async function signUp(page: Page, path: string, grade = "الثاني عشر") {
  await page.goto("/signup")
  await page.getByLabel("اسمك").fill("أحمد")
  await page.getByRole("radio", { name: grade }).check()
  await page
    .getByLabel("اسم المستخدم")
    .fill(`f_${randomUUID().replaceAll("-", "").slice(0, 12)}`)
  await page.getByLabel("كلمة المرور", { exact: true }).fill("sunflower")
  await page.getByRole("button", { name: "أنشئ الحساب" }).click()
  await expect(page).toHaveURL("/")
  await subscribe(page)
  await page.goto(path)
}

const heading = (page: Page, name: string) =>
  page.getByRole("heading", { level: 1, name, exact: true })
const tile = (page: Page, book: string) => page.locator(`[data-book=${book}]`)
const row = (page: Page, name: string) => page.locator(`[data-work="${name}"]`)
const counts = (page: Page) => page.locator("[data-count]").allTextContents()
const panel = (page: Page) => page.locator("[data-panel]")
const screen = (page: Page) => page.locator("dialog[data-full-screen]")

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
    const main = document.querySelectorAll("main .bg-button").length
    if (main > 1) found.push(`${main} primary buttons`)
    return found
  })
  expect(problems).toEqual([])
  await page.screenshot({
    path: `.screenshots/flow-${name}-${test.info().project.name}.png`,
    fullPage: true,
  })
}

test("my subjects: the grade's own, with both books side by side by name", async ({
  page,
}) => {
  await signUp(page, "/subjects")
  await expect(heading(page, "موادي")).toBeVisible()
  await expect(page.getByRole("heading", { level: 2 })).toHaveText([
    "الرياضيات",
  ])
  const [student, workbook] = [tile(page, "TEST_SE1"), tile(page, "TEST_WB1")]
  await expect(student).toContainText("كتاب الطالب")
  await expect(workbook).toContainText("كتاب التمارين")
  await expect(student).toContainText("لم تفتحه بعد")
  await expect(student).toContainText("المجهّز منه 6 من 40 صفحة")
  const [first, second] = [
    await student.boundingBox(),
    await workbook.boundingBox(),
  ]
  expect(first?.y).toBe(second?.y)
  expect(first?.x).toBeGreaterThan((second?.x ?? 0) + (second?.width ?? 0))
  await check(page, "subjects")

  await page.getByRole("link", { name: "فهرس الدروس، الرياضيات" }).click()
  await expect(page).toHaveURL(encodeURI(SUBJECT))
  await expect(heading(page, "الرياضيات")).toBeVisible()
  await expect(
    page.getByRole("navigation").locator("[aria-current=page]"),
  ).toHaveText("موادي")
})

test("a grade with no books, and a subject that is not there", async ({
  page,
}) => {
  await signUp(page, "/subjects", "الحادي عشر")
  await expect(page.getByRole("heading", { level: 2 })).toHaveText([
    "تاريخ الأردن",
  ])
  await page.goto("/subjects/11/الكيمياء")
  await expect(heading(page, "هذه المادة غير موجودة")).toBeVisible()
  await page.route("**/api/v1/library/books", (route) =>
    route.fulfill({ json: { books: [] } }),
  )
  await page.goto("/subjects")
  await expect(page.getByText("لا توجد كتب لصفّك بعد.")).toBeVisible()
})

test("the index: each book's lessons, their pages, and what is missing", async ({
  page,
}) => {
  await signUp(page, SUBJECT)
  const student = page.getByRole("region", { name: "فهرس كتاب الطالب" })
  const workbook = page.getByRole("region", { name: "فهرس كتاب التمارين" })
  await expect(student.getByRole("heading", { level: 3 })).toHaveText([
    "الوحدة 1 · وحدة تجريبية",
  ])
  const lesson = student.getByRole("link", { name: /^درس تجريبي/ })
  await expect(lesson).toContainText("الدرس 1 · من صفحة 11 إلى صفحة 15")
  await expect(lesson).not.toContainText("ناقص")
  await expect(student.getByRole("link", { name: /^درس تالٍ/ })).toContainText(
    "الدرس ناقص. الصفحات المجهّزة منه: 1 من 3",
  )
  await expect(student.getByText(/^لم يُجهَّز الكتاب كله بعد/)).toBeVisible()
  await check(page, "index")

  // An incomplete lesson opens on what there is of it, and says where it stops.
  await workbook.getByRole("link", { name: /^درس ناقص/ }).click()
  await expect(page).toHaveURL("/book/TEST_WB1/5")
  await expect(page.getByText("الصفحة السابقة غير مجهّزة بعد.")).toBeVisible()
  await expect(page.getByText("الصفحة التالية غير مجهّزة بعد.")).toBeVisible()
  await page.getByRole("link", { name: "ارجع إلى فهرس كتاب التمارين" }).click()
  await expect(page).toHaveURL("/book/TEST_WB1")
  await page.getByRole("link", { name: "ارجع إلى الرياضيات" }).click()
  await expect(page).toHaveURL(encodeURI(SUBJECT))
})

test("a page opens by the number printed on it, in the right book", async ({
  page,
}) => {
  await signUp(page, SUBJECT)
  const form = page.getByRole("form", { name: "فهرس كتاب الطالب" })
  const field = form.getByLabel("رقم الصفحة المطبوع في الكتاب")
  const open = form.getByRole("button", { name: "افتح الصفحة" })
  await open.click()
  await expect(field).toHaveAccessibleDescription(
    "اكتب رقم الصفحة المطبوع في الكتاب.",
  )
  // 4 is a sheet of the file, and no page has it printed.
  await field.fill("4")
  await open.click()
  await expect(field).toHaveAccessibleDescription(
    "صفحة 4 ليست بين الصفحات المجهّزة من هذا الكتاب.",
  )
  await check(page, "index-no-page")
  await field.fill("١٤")
  await field.press("Enter")
  await expect(page).toHaveURL("/book/TEST_SE1/4")
})

test("each book opens where the student stopped in it", async ({ page }) => {
  await signUp(page, "/book/TEST_SE1/2")
  await expect(heading(page, "درس تجريبي")).toBeVisible()
  await page.goto("/book/TEST_WB1/5")
  await expect(heading(page, "درس ناقص")).toBeVisible()

  // Back to the first book, in the middle of a question's sheet (D121).
  await page.goto("/subjects")
  await expect(tile(page, "TEST_WB1")).toContainText("صفحة 15 · درس ناقص")
  await expect(tile(page, "TEST_SE1")).toContainText("كمّل من مكانك")
  await expect(tile(page, "TEST_SE1")).toContainText("صفحة 12 · درس تجريبي")
  await tile(page, "TEST_SE1").click()
  await expect(page).toHaveURL("/book/TEST_SE1/2")
  await page.getByRole("link", { name: "الصفحة التالية" }).last().click()
  await expect(page).toHaveURL("/book/TEST_SE1/3")
  if (test.info().project.name === "phone")
    await page.getByRole("button", { name: "كبّر السؤال 1" }).click()
  await page.locator('[data-spot$="/pr1.q1"]').click()
  await expect(panel(page)).toBeVisible()

  // Left at once: what is shown next already knows the place.
  await page.getByRole("link", { name: "ارجع إلى فهرس كتاب الطالب" }).click()
  await expect(page.locator(".app-lead")).toContainText("صفحة 13، السؤال 1")
  await page.goto("/subjects")
  await expect(tile(page, "TEST_SE1")).toContainText("صفحة 13")
  await check(page, "resume")
  await tile(page, "TEST_SE1").click()
  await expect(page).toHaveURL("/book/TEST_SE1/3?open=pr1.q1")
  await expect(panel(page)).toBeVisible()

  await page.locator('[data-pair$="/pr1.q2"] [data-open=sheet]').click()
  await expect(screen(page)).toHaveAttribute("data-full-screen", "sheet")
  await page.goto("/subjects")
  await tile(page, "TEST_SE1").click()
  await expect(page).toHaveURL("/book/TEST_SE1/3?mathlab=pr1.q2")
  await expect(screen(page)).toHaveAttribute("data-full-screen", "sheet")
  await screen(page).getByRole("button", { name: "إغلاق" }).click()
  await expect(screen(page)).toHaveCount(0)

  // And the workbook is where it was.
  await page.goto("/subjects")
  await tile(page, "TEST_WB1").click()
  await expect(page).toHaveURL("/book/TEST_WB1/5")
})

test("hints: one at a time when asked, two at most, and still open after", async ({
  page,
}) => {
  const sent: string[] = []
  page.on("request", (request) => {
    if (request.url().endsWith("/hints/open"))
      sent.push(request.postData() ?? "")
  })
  await signUp(page, "/book/TEST_SE1/3?open=pr1.q1")
  const hints = panel(page).locator("[data-hint]")
  const first = panel(page).getByRole("button", {
    name: "التلميح الأول",
  })
  const second = panel(page).getByRole("button", { name: "التلميح الثاني" })
  await expect(first).toBeVisible()
  await expect(hints).toHaveCount(0)
  await expect(second).toHaveCount(0)
  expect(sent).toEqual([])

  // It did not arrive: said, and the same request can be sent again.
  await page.route("**/practice/hints/open", (route) => route.abort())
  await first.click()
  await expect(panel(page).getByRole("alert")).toHaveText(/لم يصل الطلب/)
  await expect(hints).toHaveCount(0)
  await page.unroute("**/practice/hints/open")
  await first.click()
  await expect(hints).toHaveText(/^التلميح الأولتلميح أول: ابدأ من/)
  await expect(hints.locator(".katex")).toHaveCount(1)
  await expect(hints.getByRole("heading")).toBeFocused()
  // The question stays on the page, and the solution stays blurred (D95, D96).
  await expect(page.locator('[data-spot$="/pr1.q1"]')).toBeVisible()
  await expect(panel(page).locator("[data-solution]")).toHaveCSS(
    "filter",
    "blur(6px)",
  )
  await page.evaluate(() => document.fonts.ready)
  await page.screenshot({
    path: `.screenshots/flow-hint-${test.info().project.name}.png`,
  })
  await second.click()
  await expect(hints).toHaveCount(2)
  await expect(panel(page).getByRole("button")).toHaveText(["إظهار الحل"])
  await expect(panel(page).locator("[data-solution]")).toHaveCSS(
    "filter",
    "blur(6px)",
  )

  // Opened hints are there again, on the page and where the student writes.
  await page.reload()
  await expect(hints).toHaveCount(2)
  await page.locator('[data-pair$="/pr1.q1"] [data-open=sheet]').click()
  await expect(screen(page).locator("[data-hint]")).toHaveCount(2)
  await page.screenshot({
    path: `.screenshots/flow-hint-sheet-${test.info().project.name}.png`,
  })
  expect(sent.map((body) => JSON.parse(body).level)).toEqual([1, 1, 2])

  // None prepared: no button that would lead to nothing.
  await page.goto("/book/TEST_SE1/3?open=pr1.q2")
  await expect(panel(page).locator("[data-solution]")).toBeAttached()
  await expect(panel(page).getByRole("button")).toHaveText(["إظهار الحل"])
})

test("a hint is reached from the sheet, where the student is trying", async ({
  page,
}) => {
  await signUp(page, "/book/TEST_SE1/3?mathlab=pr1.q1")
  await screen(page).getByRole("button", { name: "التلميح" }).click()
  await expect(screen(page).locator("[data-hint]")).toHaveCount(1)
  await expect(
    screen(page).getByRole("toolbar", { name: "أدوات الكتابة" }),
  ).toBeVisible()
  await page.goto("/book/TEST_SE1/1?mathlab=ex1")
  await expect(
    screen(page).getByRole("toolbar", { name: "أدوات الكتابة" }),
  ).toBeVisible()
  await expect(screen(page).locator("[data-hints]")).toHaveCount(0)
})

test("the end of a lesson comes after its last page, before the next", async ({
  page,
}) => {
  await signUp(page, "/book/TEST_SE1/4")
  await page.getByRole("link", { name: "الصفحة التالية" }).last().click()
  await expect(page).toHaveURL("/book/TEST_SE1/5")
  await expect(page.getByRole("link", { name: "الصفحة التالية" })).toHaveCount(
    0,
  )
  await page.getByRole("link", { name: "ختام الدرس" }).last().click()
  await expect(page).toHaveURL("/book/TEST_SE1/lesson/1")
  await expect(heading(page, "ختام الدرس")).toBeVisible()
  // The next lesson at once, with everything left undone (D120).
  await expect(row(page, "أسئلة لم تكتب لها حلًّا هنا")).toContainText("29 من 29")
  await expect(page.getByText(/^تستطيع المتابعة وإن بقيت/)).toBeVisible()
  const next = page.getByRole("link", { name: "الدرس التالي: درس تالٍ" })
  await next.click()
  await expect(page).toHaveURL("/book/TEST_SE1/6")

  // The end page is no page of the book: the place stays in the book.
  await page.goto("/book/TEST_SE1/5")
  await expect(heading(page, "درس تجريبي")).toBeVisible()
  await page.getByRole("link", { name: "ختام الدرس" }).last().click()
  await page.getByRole("link", { name: "رجوع" }).click()
  await expect(tile(page, "TEST_SE1")).toContainText("صفحة 15")

  // Straight from the index, of a lesson that is not complete either.
  await page.getByRole("link", { name: "ختام الدرس، درس تالٍ" }).click()
  await expect(page).toHaveURL("/book/TEST_SE1/lesson/6")
  await expect(
    page.getByText("ما بعد هذا الدرس في الكتاب غير مجهّز بعد."),
  ).toBeVisible()
  await expect(page.getByText(/^الدرس ناقص/)).toBeVisible()
  // There is no example in it, so nothing is said about examples.
  await expect(row(page, "أمثلة فتحت شرحها")).toHaveCount(0)
  await check(page, "end-incomplete")

  await page.goto("/book/TEST_SE1/lesson/2")
  await expect(heading(page, "هذا الدرس غير موجود")).toBeVisible()
})

test("the end of a lesson shows what was done, and no mastery", async ({
  page,
}) => {
  await signUp(page, "/book/TEST_SE1/lesson/1")
  await expect(row(page, "أمثلة فتحت شرحها")).toBeVisible()
  expect(await counts(page)).toEqual([
    "0 من 7",
    "0 من 29",
    "0 من 7",
    "0 من 29",
    "0 من 29",
    "29 من 29",
  ])
  await expect(page.locator("[data-mastery]")).toContainText(
    "لا نعرض تقديرًا لإتقانك بعد.",
  )
  await expect(page.getByText(/%/)).toHaveCount(0)
  for (const name of [
    "ملخّص الدرس",
    "الخرائط الذهنية",
    "اختبر نفسك",
    "امتحان الدرس",
    "أسئلة السنوات",
  ])
    await expect(
      page.getByRole("listitem").filter({ hasText: name }),
    ).toContainText("لم يُجهَّز بعد")
  await check(page, "end-fresh")

  // One example to its end, one question with a hint, its solution, a sheet.
  await page.goto("/book/TEST_SE1/1?video=ex2")
  await screen(page).getByRole("button", { name: "إيقاف", exact: true }).click()
  await screen(page).getByRole("slider", { name: "موضع الشرح" }).fill("4000")
  // Going back to the start does not undo having reached the end.
  await screen(page).getByRole("slider", { name: "موضع الشرح" }).fill("0")
  await screen(page).getByRole("button", { name: "إغلاق" }).click()
  await page.goto("/book/TEST_SE1/3?open=pr1.q1")
  await panel(page).getByRole("button", { name: "التلميح الأول" }).click()
  await expect(panel(page).locator("[data-hint]")).toHaveCount(1)
  const told = page.waitForResponse("**/practice/solutions/opened")
  await panel(page).getByRole("button", { name: "إظهار الحل" }).click()
  expect((await told).status()).toBe(200)
  await page.locator('[data-pair$="/pr1.q2"] [data-open=sheet]').click()
  await screen(page).getByRole("button", { name: "أضف سطرًا بالكيبورد" }).click()
  await expect(screen(page).locator("math-field")).toBeFocused()
  await page.keyboard.type("5")
  // The field takes a key a moment after it is pressed.
  await expect(screen(page).locator("math-field")).toHaveJSProperty(
    "value",
    "5",
  )
  const saved = page.waitForResponse(
    (response) =>
      response.url().endsWith("/practice/sheet") &&
      response.request().method() === "PUT",
  )
  await page.keyboard.press("Enter")
  expect((await saved).status()).toBe(200)
  await screen(page).getByRole("button", { name: "إغلاق" }).last().click()

  await page.goto("/book/TEST_SE1/lesson/1")
  await expect(row(page, "أمثلة فتحت شرحها")).toContainText("1 من 7")
  expect(await counts(page)).toEqual([
    "1 من 7",
    "1 من 29",
    "0 من 7",
    "1 من 29",
    "1 من 29",
    "28 من 29",
  ])
  await row(page, "أمثلة فتحت شرحها").locator("summary").click()
  await expect(row(page, "أمثلة فتحت شرحها").getByRole("link")).toHaveText(
    "مثال 2وصلت إلى آخره · صفحة 11",
  )
  await row(page, "أسئلة فتحت لها تلميحًا").locator("summary").click()
  const hinted = row(page, "أسئلة فتحت لها تلميحًا").getByRole("link")
  await expect(hinted).toHaveText("السؤال\u00a01تلميح واحد · صفحة 13")
  await check(page, "end-worked")
  await hinted.click()
  await expect(page).toHaveURL("/book/TEST_SE1/3?open=pr1.q1")
  await expect(panel(page)).toBeVisible()
})

test("a solution shown while offline is counted when the connection is back", async ({
  page,
}) => {
  await signUp(page, "/book/TEST_SE1/3?open=pr1.q1")
  await page.route("**/practice/solutions/opened", (route) => route.abort())
  await panel(page).getByRole("button", { name: "إظهار الحل" }).click()
  // The student waits for nothing.
  await expect(panel(page).locator("[data-solution]")).toHaveCSS(
    "filter",
    "none",
  )
  await page.locator('[data-rest$="/pr1.q2"] [data-show]').click()
  await expect(panel(page).locator("[data-solution]")).toContainText("دليل")
  await page.unroute("**/practice/solutions/opened")
  const told: string[] = []
  page.on("request", (request) => {
    if (request.url().endsWith("/solutions/opened"))
      told.push(...JSON.parse(request.postData() ?? "").activity_ids)
  })
  await expect
    .poll(() => told, { timeout: 12_000 })
    .toEqual(["TEST_SE1/p003/pr1.q1", "TEST_SE1/p003/pr1.q2"])
})
