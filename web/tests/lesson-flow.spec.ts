import { randomUUID } from "node:crypto"
import { expect, type Page, test } from "@playwright/test"
import { fromMenu, leave, screen } from "./explain"
import { smallTargets } from "./keys"
import { makeAccount, subscribe } from "./student"

// The place in each book and the hints, on the made-up book in
// synthetic-book.mjs. The screens of «موادي» are in subjects.spec.ts.
test.skip(!!process.env.API_PROXY_TARGET, "needs the stub's synthetic book")

async function signUp(page: Page, path: string, grade = "الثاني عشر") {
  await makeAccount(
    page,
    `f_${randomUUID().replaceAll("-", "").slice(0, 12)}`,
    {
      grade: grade === "الثاني عشر" ? 12 : 11,
    },
  )
  await expect(page).toHaveURL("/")
  await subscribe(page)
  await page.goto(path)
}

const heading = (page: Page, name: string) =>
  page.getByRole("heading", { level: 1, name, exact: true })
const tile = (page: Page, book: string) => page.locator(`[data-book=${book}]`)
const MATHS = "/subjects/12/الرياضيات"
/** The key under a book, which goes on from its own place. */
const goOn = (page: Page, book: string) =>
  tile(page, book)
    .getByRole("link", { name: /^كمّل من صفحة/ })
    .click()
const panel = (page: Page) => page.locator("[data-panel]")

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
    const main = document.querySelectorAll("main .bg-button").length
    if (main > 1) found.push(`${main} primary buttons`)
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
    path: `.screenshots/flow-${name}-${test.info().project.name}.png`,
    fullPage: true,
  })
}

test("each book opens where the student stopped in it", async ({ page }) => {
  await signUp(page, "/book/TEST_SE1/2")
  await expect(heading(page, "درس تجريبي")).toBeVisible()
  await page.goto("/book/TEST_WB1/5")
  await expect(heading(page, "درس ناقص")).toBeVisible()

  // Back to the first book, in the middle of a question's sheet (D121).
  await page.goto(MATHS)
  await expect(tile(page, "TEST_WB1")).toContainText("صفحة 15 من 20")
  await expect(tile(page, "TEST_SE1")).toContainText("صفحة 12 من 40")
  await goOn(page, "TEST_SE1")
  await expect(page).toHaveURL("/book/TEST_SE1/2")
  // On a computer page 13 lies open beside it already.
  if (test.info().project.name === "phone") {
    await page.getByRole("button", { name: "الصفحة التالية" }).click()
    await expect(page).toHaveURL("/book/TEST_SE1/3")
  }
  await page.locator('[data-shown] [data-rest$="/pr1.q1"] [data-more]').click()
  await expect(panel(page)).toBeVisible()

  // Left at once: what is shown next already knows the place.
  await page.getByRole("link", { name: "رجوع إلى فهرس كتاب الطالب" }).click()
  await expect(
    page.getByRole("link", { name: "كمّل من مكانك صفحة 13" }),
  ).toBeVisible()
  await expect(page.locator(".bk-under-strip")).toContainText(
    "توقفت عند السؤال 1.",
  )
  await page.goto(MATHS)
  await expect(tile(page, "TEST_SE1")).toContainText("صفحة 13")
  await check(page, "resume")
  await goOn(page, "TEST_SE1")
  await expect(page).toHaveURL("/book/TEST_SE1/3?open=pr1.q1")
  await expect(panel(page)).toBeVisible()

  await page.keyboard.press("Escape")
  await expect(panel(page)).toHaveCount(0)
  await page
    .locator('[data-shown] [data-pair$="/pr1.q2"] [data-open=sheet]')
    .click()
  await expect(screen(page)).toHaveAttribute("data-full-screen", "sheet")
  await page.goto(MATHS)
  await goOn(page, "TEST_SE1")
  await expect(page).toHaveURL("/book/TEST_SE1/3?mathlab=pr1.q2")
  await expect(screen(page)).toHaveAttribute("data-full-screen", "sheet")
  await leave(page)
  await expect(screen(page)).toHaveCount(0)

  // And the workbook is where it was.
  await page.goto(MATHS)
  await goOn(page, "TEST_WB1")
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
  await expect(
    page.locator('[data-shown] [data-zone$="/pr1.q1"]'),
  ).toHaveAttribute("data-on", "true")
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
  await page
    .locator('[data-shown] [data-pair$="/pr1.q1"] [data-open=sheet]')
    .click()
  await fromMenu(page, "تلميح")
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
  // «تلميح» is the asking: the first comes at once, and the second does not.
  await fromMenu(page, "تلميح")
  await expect(screen(page).locator("[data-hint]")).toHaveCount(1)
  await expect(
    screen(page).getByRole("toolbar", { name: "أدوات الكتابة" }),
  ).toBeVisible()
  await page.goto("/book/TEST_SE1/1?mathlab=ex1")
  await expect(
    screen(page).getByRole("toolbar", { name: "أدوات الكتابة" }),
  ).toBeVisible()
  // An example has none, so there is no key that would lead to nothing.
  await screen(page).getByRole("button", { name: "المزيد" }).click()
  await expect(
    screen(page).locator("[data-menu]").getByRole("button", { name: "تلميح" }),
  ).toHaveCount(0)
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
  // What opened for the first lies over the next one: it is put away.
  await page.keyboard.press("Escape")
  await page.locator('[data-shown] [data-rest$="/pr1.q2"] [data-show]').click()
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
