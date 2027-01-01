import { randomUUID } from "node:crypto"
import { expect, type Page, test } from "@playwright/test"
import {
  begun,
  expectPlayer,
  leave as leaveScreen,
  positionOf,
  screen,
  stopAt,
} from "./explain"

import { drawn, layer, leaf, small } from "./leaf"
import { makeAccount, pressAccount, subscribe } from "./student"

// Everything here is the made-up book in synthetic-book.mjs.
test.skip(!!process.env.API_PROXY_TARGET, "needs the stub's synthetic book")

/** On a page that lies open: those around it are drawn too, out of reach. */
const rest = (page: Page, key: string) =>
  page.locator(`[data-shown] [data-rest$="/${key}"]`)
const zone = (page: Page, key: string) =>
  page.locator(`[data-shown] [data-zone$="/${key}"]`)
const door = (page: Page, key: string, open: "video" | "sheet") =>
  page.locator(`[data-shown] [data-pair$="/${key}"] [data-open=${open}]`)
const panel = (page: Page) => page.locator("[data-panel]")
const solution = (page: Page) => page.locator("[data-solution]")
const hint = (page: Page, level: number) =>
  panel(page).locator(`[data-hint="${level}"]`)
const press = (page: Page, name: string) =>
  panel(page).getByRole("button", { name, exact: true }).click()
const topOf = (page: Page, key: string) =>
  zone(page, key).evaluate((one) => one.getBoundingClientRect().top)
const sideways = (page: Page) =>
  page.evaluate(() => document.documentElement.scrollWidth - innerWidth)

async function openBook(page: Page, path = "/book/TEST_SE1/1") {
  await makeAccount(page, `b_${randomUUID().replaceAll("-", "").slice(0, 12)}`)
  await expect(page).toHaveURL("/")
  await subscribe(page)
  await page.goto(path)
}

async function picture(page: Page, name: string) {
  await page.evaluate(() => document.fonts.ready)
  await page.screenshot({
    path: `.screenshots/book-${name}-${test.info().project.name}.png`,
  })
}

test("a lesson of the index opens its first page, with nothing from outside", async ({
  page,
  baseURL,
}) => {
  const outside: string[] = []
  page.on("request", (request) => {
    const url = request.url()
    // A picture that was fetched from here is shown from memory.
    if (!url.startsWith(`${baseURL}/`) && !/^(data|blob):/.test(url))
      outside.push(url)
  })
  await openBook(page, "/subjects/12/الرياضيات")
  await page.getByRole("link", { name: "ابدأ من صفحة 11" }).click()
  await expect(page).toHaveURL("/book/TEST_SE1/1")
  await expect(
    page.getByRole("heading", { level: 1, name: "درس تجريبي" }),
  ).toBeVisible()
  await expect(page.getByLabel("رقم الصفحة")).toHaveValue("11")
  await expect(page.getByRole("img", { name: /^صفحة 11 من/ })).toBeAttached()
  await expect(leaf(page).locator("[data-watermark]")).toHaveText(/^ط-\d+$/)
  await page.getByRole("button", { name: "الصفحات" }).click()
  await expect(page.getByText("لم يراجع معلّم هذا المحتوى بعد.")).toBeVisible()

  // Typesetting maths loads fonts: from this site only.
  await page.goto("/book/TEST_SE1/3?open=pr1.q1")
  await expect(solution(page).locator(".katex").first()).toBeAttached()
  await page.evaluate(() => document.fonts.ready)
  expect(outside).toEqual([])
})

test("a phone: a note beside an example stays whole, and only the example's column opens", async ({
  page,
}) => {
  test.skip(!small(page), "a computer shows the page as it is")
  await openBook(page, "/book/TEST_SE1/5")
  await drawn(page)
  // The note is one piece of the picture, as tall as it is printed.
  const { width } = (await leaf(page).boundingBox()) ?? { width: 0 }
  const beside = await leaf(page)
    .locator("svg.rd-slice")
    .evaluateAll(
      (all, width) =>
        (all as SVGSVGElement[])
          .map(({ viewBox }) => viewBox.baseVal)
          .filter(({ x, height }) => x > width * 0.5 && height > 1)
          .map(({ height }) => height),
      width,
    )
  expect(beside).toHaveLength(1)
  expect(beside[0]).toBeGreaterThan(0.29 * 1.4 * width)
})

test("a solved example has its buttons, and nothing opens under it", async ({
  page,
}) => {
  await openBook(page)
  await expect(door(page, "ex1.q1", "video")).toBeVisible()
  await expect(page.locator("[data-shown] [data-spot]")).toHaveCount(0)
  await expect(page.locator("[data-shown] [data-rest]")).toHaveCount(0)
})

test("hint one, hint two, then the solution, each when it is asked for", async ({
  page,
}) => {
  const asked: string[] = []
  page.on("request", (request) => {
    const url = new URL(request.url()).pathname
    if (/hints\/open|solutions\/opened/.test(url))
      asked.push(
        `${url.split("/practice/")[1]} ${request.postDataJSON().level ?? ""}`.trim(),
      )
  })
  await openBook(page, "/book/TEST_SE1/3")
  await expect(rest(page, "pr1.q1").getByRole("button")).toHaveCount(2)
  await expect(panel(page)).toHaveCount(0)
  await picture(page, "rest")

  await rest(page, "pr1.q1")
    .getByRole("button", { name: "تلميح، السؤال 1" })
    .click()
  await expect(hint(page, 1)).toContainText("تلميح أول")
  await expect(hint(page, 1).getByRole("heading")).toHaveText("التلميح الأول")
  await expect(hint(page, 1).locator(".katex")).toHaveCount(1)
  await expect(hint(page, 2)).toHaveCount(0)
  await expect(solution(page)).toHaveCSS("filter", "blur(6px)")
  await expect(solution(page)).toHaveAttribute("aria-hidden", "true")
  await picture(page, "hint")

  await press(page, "التلميح الثاني")
  await expect(hint(page, 2)).toHaveText("التلميح الثانيتلميح ثانٍ")
  await expect(solution(page)).toHaveCSS("filter", "blur(6px)")
  expect(asked).toEqual(["hints/open 1", "hints/open 2"])

  await press(page, "إظهار الحل")
  await expect(solution(page)).toHaveCSS("filter", "none")
  await expect(solution(page)).toBeFocused()
  // Whose it is, and that the teacher's book has not confirmed it (D256).
  await expect(solution(page).locator("h3")).toHaveText(["حلّ المنصة"])
  await expect(solution(page).locator("[data-source]")).toHaveText(
    "لم يُطابَق بعد مع كتاب المعلّم.",
  )
  expect(asked).toEqual(["hints/open 1", "hints/open 2", "solutions/opened"])
  await expect(panel(page).getByRole("button")).toHaveCount(0)
  await expect(page.locator("[data-box]")).toBeInViewport({ ratio: 0.6 })
  await picture(page, "solution")
  expect(await sideways(page)).toBeLessThanOrEqual(0)
})

test("the solution at once, a question of the guide, and no hint where none is", async ({
  page,
}) => {
  await openBook(page, "/book/TEST_SE1/3")
  const show = rest(page, "pr1.q2").locator("[data-show]")
  await show.click()
  await expect(solution(page)).toHaveCSS("filter", "none")
  await expect(solution(page).locator("h3")).toHaveText([
    "جواب دليل المعلّم",
    "شرح المنصة",
  ])
  await expect(solution(page)).toContainText("دليل تجريبي، صفحة 1")
  await expect(show).toHaveAttribute("aria-expanded", "true")

  // Another question takes its place, and the page does not move for it.
  const before = await topOf(page, "pr1.q1")
  await rest(page, "pr1.q1").locator("[data-more]").click()
  await expect(panel(page)).toHaveCount(1)
  await expect(show).toHaveAttribute("aria-expanded", "false")
  expect(await topOf(page, "pr1.q1")).toBeCloseTo(before, 0)

  // The first is as it was left: its solution is shown again.
  await page.keyboard.press("Escape")
  await expect(panel(page)).toHaveCount(0)
  await expect(rest(page, "pr1.q1").locator("[data-more]")).toBeFocused()
  await show.click()
  await expect(solution(page)).toHaveCSS("filter", "none")
  // The key that opened it puts it away too.
  await show.click()
  await expect(panel(page)).toHaveCount(0)

  await page.reload()
  await rest(page, "pr1.q2").locator("[data-more]").click()
  await expect(panel(page).getByRole("status")).toHaveText(
    "لا يوجد تلميح لهذا السؤال بعد.",
  )
  await expect(panel(page).getByRole("button")).toHaveText(["إظهار الحل"])
})

test("one key shows the solutions of all the branches", async ({ page }) => {
  await openBook(page, "/book/TEST_SE1/6")
  await rest(page, "pr1.a").locator("[data-more]").click()
  await page
    .getByRole("button", { name: "إظهار حل الفرعين", exact: true })
    .click()
  await expect(panel(page)).toHaveCount(2)
  for (const one of await solution(page).all())
    await expect(one).toHaveCSS("filter", "none")
  await expect(page).toHaveURL("/book/TEST_SE1/6?open=pr1.a%2Cpr1.b")
  await picture(page, "branches")
  await page.getByRole("button", { name: "إغلاق", exact: true }).click()
  await expect(panel(page)).toHaveCount(0)
})

test("back from the video and from MathLab to the same page, question and state", async ({
  page,
}) => {
  await openBook(page, "/book/TEST_SE1/3")
  await rest(page, "pr1.q1").locator("[data-more]").click()
  await expect(hint(page, 1)).toBeVisible()
  await press(page, "إظهار الحل")
  await expect(solution(page)).toHaveCSS("filter", "none")
  const url = page.url()
  for (const [open, leave] of [
    ["video", () => page.goBack()],
    ["sheet", () => page.goBack()],
    ["video", () => leaveScreen(page)],
  ] as const) {
    await door(page, "pr1.q1", open).scrollIntoViewIfNeeded()
    const at = await topOf(page, "pr1.q1")
    await door(page, "pr1.q1", open).click()
    await expect(screen(page)).toHaveAttribute("data-full-screen", open)
    await expect(screen(page).locator("header")).toContainText("السؤال 1")
    await leave()
    await expect(screen(page)).toHaveCount(0)
    await expect(page).toHaveURL(url)
    await expect(hint(page, 1)).toBeVisible()
    await expect(solution(page)).toHaveCSS("filter", "none")
    expect(await topOf(page, "pr1.q1")).toBeCloseTo(at, 0)
    await expect(door(page, "pr1.q1", open)).toBeFocused()
  }
})

test("the lesson's end beside its last page, and «توقفت هنا» at the next visit", async ({
  page,
}) => {
  await openBook(page, "/book/TEST_SE1/5")
  // After the lesson's last page comes its end (D120).
  await expect(page.getByRole("link", { name: "ختام الدرس" })).toBeVisible()
  await page.goto("/book/TEST_SE1/1")
  await expect(page.getByRole("link", { name: "ختام الدرس" })).toHaveCount(0)

  // The sheet of a part of an example is where the student stops.
  const saved = page.waitForResponse("**/practice/book-place")
  await door(page, "ex1.q2", "sheet").click()
  await saved
  await leaveScreen(page)
  await page.getByRole("button", { name: "الصفحات" }).click()
  await expect(page.locator("[data-saved-place]")).toHaveText(
    "مكانك محفوظ عند مثال 1، الفرع 2",
  )
  // From here the lesson's end is open from any of its pages.
  await expect(page.getByRole("link", { name: "ختام الدرس" })).toBeVisible()
  await page.keyboard.press("Escape")
  await page.getByRole("link", { name: "رجوع إلى فهرس كتاب الطالب" }).click()
  await expect(page).toHaveURL("/book/TEST_SE1")
  await expect(page.locator(".bk-under-strip")).toContainText(
    "توقفت عند مثال 1، الفرع 2.",
  )
  await page.getByRole("link", { name: "كمّل من مكانك صفحة 11" }).click()
  await expect(page).toHaveURL("/book/TEST_SE1/1")
  await expect(page.locator("[data-stay]")).toHaveText("توقفت هنا")
  await expect(zone(page, "ex1.q2")).toHaveAttribute("data-on", "true")
  await picture(page, "stay")
  const { onPrint, overlapping } = await layer(page, 1)
  expect({ onPrint, overlapping }).toEqual({ onPrint: [], overlapping: [] })
})

test("an address that opens a question opens it in sight", async ({ page }) => {
  await openBook(page, "/book/TEST_SE1/3?open=pr1.q1")
  await expect(panel(page)).toBeInViewport()
  await expect(zone(page, "pr1.q1")).toHaveAttribute("data-on", "true")
  expect(await sideways(page)).toBeLessThanOrEqual(0)
})

test("figure parts: what is printed, and a meaning only when there is one", async ({
  page,
}) => {
  await openBook(page, "/book/TEST_SE1/2")
  await leaf(page).getByRole("button", { name: "أجزاء الرسمة" }).click()
  await panel(page)
    .getByRole("button", { name: /^المحور/ })
    .click()
  await expect(panel(page)).toContainText("شو هاي؟")
  await expect(panel(page)).toContainText("لم يُجهَّز شرح هذا الجزء بعد.")
  await expect(page).toHaveURL(/open=f1\.x/)
  await picture(page, "part")
  await panel(page)
    .getByRole("button", { name: /^النقطة/ })
    .click()
  await expect(
    panel(page).getByRole("button", { name: /^النقطة/ }),
  ).toHaveAttribute("aria-pressed", "true")

  await page.goto("/book/TEST_SE1/3?open=f1.l")
  await expect(panel(page)).toContainText("خط مستقيم في رسمة تجريبية.")
  await expect(panel(page)).not.toContainText("لم يُجهَّز")
})

test("the book's own contents page: each line opens what it names", async ({
  page,
}) => {
  await openBook(page, "/book/TEST_SE1")
  await expect(page.getByRole("heading", { level: 1 })).toHaveText(
    "فهرس كتاب الطالب",
  )
  await expect(
    page.getByRole("link", { name: "ابدأ من أول درس" }),
  ).toBeVisible()
  await expect(
    page.getByRole("img", { name: "قائمة المحتويات، صفحة 30" }),
  ).toBeVisible()
  const lines = page.locator("[data-line]")
  if (small(page)) {
    // A printed line is too low for a finger, so a unit opens larger.
    await expect(lines).toHaveCount(0)
    await page
      .getByRole("button", { name: "كبّر الوحدة 1، وحدة تجريبية" })
      .click()
    await expect(
      page.getByRole("button", { name: "الصفحة كاملة" }),
    ).toBeVisible()
  }
  await expect(lines).toHaveCount(4)
  for (const line of await lines.all()) {
    const box = await line.boundingBox()
    expect(box?.height).toBeGreaterThanOrEqual(44)
  }
  if (small(page)) {
    // A line shown larger is as wide as the page: nothing is left empty.
    const hit = lines.first().locator(".bk-print-hit")
    const empty = await hit.evaluate((one) => {
      const own = [...one.querySelectorAll("svg:not(.app-icon)")]
      const drawn = own.reduce(
        (sum, cut) => sum + cut.getBoundingClientRect().width,
        0,
      )
      return one.getBoundingClientRect().width - drawn
    })
    expect(empty).toBeLessThanOrEqual(5)
  }
  await picture(page, "contents")
  await expect(
    page.getByRole("button", { name: "اختبار نهاية الوحدة، غير مجهّزة بعد" }),
  ).toHaveAttribute("aria-disabled", "true")

  const lesson = page.getByRole("button", {
    name: "الدرس 1، درس تجريبي، صفحة 11",
  })
  await lesson.click()
  const card = page.getByRole("group", { name: "درس تجريبي" })
  await expect(card.getByRole("link")).toHaveText([
    "افتح الدرس، صفحة 11",
    "ملخّص الدرس",
    "الخرائط الذهنية",
    "ختام الدرس",
  ])
  await picture(page, "contents-card")
  await lesson.click()
  await expect(card).toHaveCount(0)

  // A number shows its line, and says what is there or what there is.
  const number = page.getByLabel("رقم الصفحة المطبوع على صفحة الكتاب")
  await page.getByRole("button", { name: "افتحها" }).click()
  await expect(number).toBeFocused()
  await expect(number).toHaveAccessibleDescription(
    "اكتب الرقم المطبوع على صفحة الكتاب.",
  )
  await number.fill("99")
  await expect(number).toHaveAccessibleDescription("الكتاب من 11 لـ 30.")
  await number.fill("25")
  await expect(number).toHaveAccessibleDescription("صفحة 25 غير مجهّزة بعد.")
  await number.fill("١٤")
  await expect(number).toHaveAccessibleDescription("صفحة 14 في «درس تجريبي».")
  await expect(page.locator(".bk-found")).toHaveAttribute("data-line", "11")
  expect(await sideways(page)).toBeLessThanOrEqual(0)
  await number.press("Enter")
  await expect(page).toHaveURL("/book/TEST_SE1/4")
})

test("a book with no contents page lists its lessons", async ({ page }) => {
  await openBook(page, "/book/TEST_H11")
  await expect(page.locator(".app-sheet").getByRole("link")).toHaveText([
    /الغلاف/,
    /الوحدة 1/,
    /درس الخريطة/,
    /اختبار الوحدة/,
    /ملحقات/,
  ])
  await page.getByRole("link", { name: /درس الخريطة/ }).click()
  await expect(page).toHaveURL("/book/TEST_H11/3")
})

test("the assistant's key, and the way out of the account", async ({
  page,
}) => {
  await openBook(page)
  await page.getByRole("button", { name: /مساعدك$/ }).click()
  await expect(page.getByRole("dialog", { name: "مساعدك" })).toBeVisible()
  // The open book has no key of the settings over it.
  await page.goto("/subjects")
  await pressAccount(page, "تسجيل الخروج")
  await expect(page).toHaveURL("/login")
})

test("a long formula breaks before a sign between terms, or scrolls in its box", async ({
  page,
}) => {
  await openBook(page, "/book/TEST_SE1/3?open=pr1.q1")
  await press(page, "إظهار الحل")
  await expect(solution(page)).toHaveCSS("filter", "none")
  await page.evaluate(() => document.fonts.ready)
  const formulas = page.locator("[data-solution] [data-formula]")
  await expect(formulas).toHaveCount(4)
  await expect(page.locator("[data-solution] bdi[dir=ltr] .katex")).toHaveCount(
    await page.locator("[data-solution] .katex").count(),
  )
  /** The first sign of each line the formula takes on the screen. */
  const lines = (index: number) =>
    formulas.nth(index).evaluate((formula) => {
      const starts: string[] = []
      let right = Number.POSITIVE_INFINITY
      for (const piece of formula.querySelectorAll(".katex-base")) {
        const box = piece.getBoundingClientRect()
        if (box.left < right - 3)
          starts.push([...(piece.textContent ?? "").replace(/\u200b/g, "")][0])
        right = box.right
      }
      return starts
    })
  const long = await lines(2)
  expect(long[0]).toBe("h")
  for (const sign of long.slice(1)) expect("=+−").toContain(sign)
  // One product: nowhere to break, so it scrolls where there is no room.
  expect(long.length).toBeGreaterThan(1)
  expect(await lines(3)).toEqual(["w", "="])
  const product = formulas.nth(3)
  const hint = page.locator("[data-solution] [data-scroll-hint]")
  await expect(hint).toHaveCount(1)
  await product.focus()
  await page.keyboard.press("ArrowRight")
  await expect
    .poll(() => product.evaluate((one) => one.scrollLeft))
    .toBeGreaterThan(0)
  expect(
    await page.evaluate(
      () => document.documentElement.scrollWidth - window.innerWidth,
    ),
  ).toBeLessThanOrEqual(0)
  await panel(page).scrollIntoViewIfNeeded()
  await product.scrollIntoViewIfNeeded()
  await picture(page, "solution-long")
})

/** The reason in each row, once the writing beside it is there too. */
const rowsOf = (page: Page, inside: string) =>
  page
    .locator(`${inside} li:not([data-begun=false]):has([data-formula])`)
    .evaluateAll((rows) =>
      rows.map((row) => row.querySelector("[data-reason]")?.textContent ?? ""),
    )

test("the board and MathLab agree at every pause, a reason above its line", async ({
  page,
}) => {
  const id = "TEST_SE1/p005/ex2"
  await openBook(page, "/book/TEST_SE1/5?video=ex2")
  await expectPlayer(page, "before")
  const dialog = page.locator("dialog[data-full-screen]")
  const maths = (all: Element[]) =>
    all.map(
      (one) => one.querySelector("[data-formula] annotation")?.textContent,
    )

  // Two seconds a line, and its writing takes the first 1.2 of them. Each of
  // the three pauses is in the middle of writing the second line of a part.
  for (const [part, at, whole] of [
    [1, 2900, 1],
    [2, 6900, 3],
    [3, 10_900, 5],
  ]) {
    await stopAt(page, id, at)
    const steps = begun(page)
    await expect(steps).toHaveCount(whole + 1)
    // What a student sees as finished: not one sign of the line is missing.
    const finished = await steps.evaluateAll((all) =>
      all
        .filter((one) =>
          [
            ...one.querySelectorAll<HTMLElement>(
              ".katex-base > :not(.katex-strut)",
            ),
          ].every((sign) => getComputedStyle(sign).visibility === "visible"),
        )
        .map((one) => one.querySelector("[data-formula] annotation"))
        .map((one) => one?.textContent),
    )
    expect(finished).toHaveLength(whole)
    const pale = (step: number) =>
      steps
        .nth(step)
        .locator("[data-formula]")
        .evaluate((one) => getComputedStyle(one.closest("[style]") ?? one))
        .then(({ opacity }) => opacity)
    expect([await pale(whole - 1), await pale(whole)]).toEqual(["1", "0.5"])
    const written = dialog.locator("[data-step][data-written=true]")
    await expect(written).toHaveCount(whole)
    if (part === 2) await picture(page, "player-half-written")
    const board = await rowsOf(page, "[data-board]")

    await dialog.getByRole("button", { name: /^كمّل الحل بنفسي/ }).click()
    const box = dialog.locator("[data-prefill] li")
    await expect(box).toHaveCount(whole)
    expect(await box.evaluateAll(maths)).toEqual(finished)
    const sheet = await rowsOf(page, "[data-prefill]")
    if (part === 2) await picture(page, "sheet-half-written")

    // The same in both: each reason stands in the row of its own line.
    expect(sheet).toEqual(board.slice(0, whole))
    await expect(dialog.locator("[data-stopped]")).toContainText(
      `الخطوة ${whole + 1} من 6`,
    )
    for (const reason of board) expect(reason).toMatch(/(المعطى|بالجمع) \d$/)
    // Back to the explanation: it goes on from the very point it was left at.
    await dialog.getByRole("button", { name: "ارجع إلى الشرح" }).click()
    await expectPlayer(page, "playing")
    expect(await positionOf(page)).toBeGreaterThanOrEqual(at)
    expect(await positionOf(page)).toBeLessThan(at + 1500)
    await dialog.getByRole("button", { name: "أوقف", exact: true }).click()
  }

  // And in the solution under a question, on the same line or straight over it.
  await page.goto("/book/TEST_SE1/3?open=pr1.q1")
  await press(page, "إظهار الحل")
  expect(
    await solution(page)
      .locator("[data-step-block]")
      .evaluateAll((all) =>
        all.map((one) => !!one.querySelector("[data-reason]")),
      ),
  ).toEqual([true, false, true, true])
})

test("missing pages and books, a lost connection, and signed out", async ({
  page,
}) => {
  await page.goto("/book/TEST_SE1/1")
  await expect(page).toHaveURL("/login")
  await openBook(page, "/book/TEST_SE1/9")
  const title = page.getByRole("heading", { level: 1 })
  await expect(title).toHaveText("هذه الصفحة غير مجهّزة بعد")
  await page.goto("/book/NOTHING/1")
  await expect(title).toHaveText("هذا الكتاب غير موجود")

  await page.goto("/subjects/12/الرياضيات")
  await page.route("**/pages/1", (route) => route.abort())
  await page.getByRole("link", { name: /^(ابدأ|كمّل) من صفحة 11$/ }).click()
  await expect(title).toHaveText("لم تُفتح الصفحة")
  await expect(page.getByRole("alert").last()).toHaveText(/لم يصل الطلب/)
  await page.unroute("**/pages/1")

  await page.route("**/pages/1/image", (route) => route.abort())
  await page.getByRole("button", { name: "حاول مرة ثانية" }).click()
  await expect(page.getByText(/لم تصل صورة الصفحة/)).toBeVisible()
  await page.unroute("**/pages/1/image")
  await page.getByRole("button", { name: "حاول مرة ثانية" }).click()
  await expect(page.getByText(/لم تصل صورة الصفحة/)).toHaveCount(0)
  await expect
    .poll(() =>
      page
        .getByRole("img", { name: /^صفحة 11/ })
        .evaluate((image) => (image as HTMLImageElement).naturalWidth > 1),
    )
    .toBe(true)
})
