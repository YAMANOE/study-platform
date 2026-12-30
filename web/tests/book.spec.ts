import { randomUUID } from "node:crypto"
import { expect, type Page, test } from "@playwright/test"

import { drawn, layer, leaf, small } from "./leaf"
import { subscribe } from "./student"

// Everything here is the made-up book in synthetic-book.mjs.
test.skip(!!process.env.API_PROXY_TARGET, "needs the stub's synthetic book")

const spot = (page: Page, key: string) => page.locator(`[data-spot$="/${key}"]`)
const rest = (page: Page, key: string) => page.locator(`[data-rest$="/${key}"]`)
const door = (page: Page, key: string, open: "video" | "sheet") =>
  page.locator(`[data-pair$="/${key}"] [data-open=${open}]`)
const panel = (page: Page) => page.locator("[data-panel]")
const solution = (page: Page) => page.locator("[data-solution]")
const screen = (page: Page) => page.locator("dialog[data-full-screen]")
const hint = (page: Page, level: number) =>
  panel(page).locator(`[data-hint="${level}"]`)
const press = (page: Page, name: string) =>
  panel(page).getByRole("button", { name, exact: true }).click()
const topOf = (page: Page, key: string) =>
  spot(page, key).evaluate((one) => one.getBoundingClientRect().top)
const sideways = (page: Page) =>
  page.evaluate(() => document.documentElement.scrollWidth - innerWidth)

async function openBook(page: Page, path = "/book/TEST_SE1/1") {
  await page.goto("/signup")
  await page.getByLabel("اسمك").fill("أحمد")
  await page.getByRole("radio", { name: "الثاني عشر" }).check()
  await page
    .getByLabel("اسم المستخدم")
    .fill(`b_${randomUUID().replaceAll("-", "").slice(0, 12)}`)
  await page.getByLabel("كلمة المرور", { exact: true }).fill("sunflower")
  await page.getByRole("button", { name: "أنشئ الحساب" }).click()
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
    if (!url.startsWith(`${baseURL}/`) && !url.startsWith("data:"))
      outside.push(url)
  })
  await openBook(page, "/subjects/12/الرياضيات")
  await page.getByRole("link", { name: /^درس تجريبي/ }).click()
  await expect(page).toHaveURL("/book/TEST_SE1/1")
  await expect(
    page.getByRole("heading", { level: 1, name: "درس تجريبي" }),
  ).toBeVisible()
  await expect(page.getByText("صفحة 11", { exact: true })).toBeVisible()
  await expect(page.getByText("لم يراجع معلّم هذا المحتوى بعد.")).toBeVisible()
  await expect(page.getByRole("img", { name: /^صفحة 11 من/ })).toBeAttached()
  await expect(leaf(page).locator("[data-watermark]")).toHaveText(/^ط-\d+$/)

  // Typesetting maths loads fonts: from this site only.
  await page.goto("/book/TEST_SE1/3?open=pr1.q1")
  await expect(solution(page).locator(".katex").first()).toBeAttached()
  await page.evaluate(() => document.fonts.ready)
  expect(outside).toEqual([])
})

for (const [book, number, ids] of [
  ["TEST_SE1", 1, ["ex1.q1", "ex1.q2", "pr1.a", "pr1.b", "ex2"]],
  ["TEST_SE1", 2, ["ex2", "pr1"]],
  ["TEST_SE1", 3, ["pr1.q1", "pr1.q2"]],
  ["TEST_SE1", 4, Array.from({ length: 23 }, (_, at) => `pr1.q${at + 1}`)],
  ["TEST_SE1", 5, ["ex1", "pr1.a", "ex2.q1", "ex2.q2", "ex2.q3"]],
  ["TEST_SE1", 6, ["q1", "pr1.a", "pr1.b"]],
  ["TEST_H11", 2, ["q1.a", "q1.b"]],
  ["TEST_H11", 3, ["q1", "q2", "ex1"]],
  [
    "TEST_H11",
    4,
    ["pr1.q1", "pr1.q2", "pr1.q3", "pr1.q4", "pr1.q5", "pr1.q6", "q7"],
  ],
] as const)
  test(`${book} ${number}: two buttons above each, on no print and on no other`, async ({
    page,
  }) => {
    await openBook(page, `/book/${book}/${number}`)
    const { away, least, ...found } = await layer(page, book, number)
    expect(found).toEqual({
      ids,
      doors: 2 * ids.length,
      onPrint: [],
      overlapping: 0,
      outside: 0,
      sideways: 0,
    })
    // As measured on the design: words 32 high, and icons of 28 on a phone.
    expect(least).toBeGreaterThanOrEqual(small(page) ? 28 : 32)
    for (const [index, distance] of away.entries()) {
      expect(distance, ids[index]).toBeGreaterThanOrEqual(0)
      expect(distance, ids[index]).toBeLessThan(40)
    }
    await picture(page, `layer-${book}-${number}`)
  })

test("a note beside an example stays whole, and only the example's column opens", async ({
  page,
}) => {
  await openBook(page, "/book/TEST_SE1/5")
  await drawn(page)
  await expect(page.locator("[data-split]")).toHaveCount(1)
  // The note is one piece of the picture, as tall as it is printed.
  const whole = await page
    .locator("[data-split] > :first-child svg.bk-slice")
    .evaluateAll((all) =>
      (all as SVGSVGElement[]).map(({ viewBox }) => viewBox.baseVal.height),
    )
  expect(whole).toHaveLength(1)
  expect(whole[0]).toBeGreaterThan(0.29 * 1400)
})

test("a solved example has its buttons, and nothing opens under it", async ({
  page,
}) => {
  await openBook(page)
  await expect(door(page, "ex1.q1", "video")).toBeVisible()
  await expect(page.locator("[data-spot]")).toHaveCount(0)
  await expect(page.locator("[data-rest], [data-blurred]")).toHaveCount(0)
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
  if (small(page))
    await page.getByRole("button", { name: "كبّر السؤال 1" }).click()
  // At rest it is there, blurred, and it is not read out.
  await expect(rest(page, "pr1.q1").locator("[data-blurred]")).toBeVisible()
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
  await picture(page, "solution")
  expect(await sideways(page)).toBeLessThanOrEqual(0)
})

test("the solution at once, a question of the guide, and no hint where none is", async ({
  page,
}) => {
  await openBook(page, "/book/TEST_SE1/3?view=larger")
  await rest(page, "pr1.q2").locator("[data-show]").click()
  await expect(solution(page)).toHaveCSS("filter", "none")
  await expect(solution(page).locator("h3")).toHaveText([
    "جواب دليل المعلّم",
    "شرح المنصة",
  ])
  await expect(solution(page)).toContainText("دليل تجريبي، صفحة 1")

  // Another question closes it, and stays where it was pressed.
  const before = await topOf(page, "pr1.q1")
  await spot(page, "pr1.q1").click()
  await expect(panel(page)).toHaveCount(1)
  await expect(spot(page, "pr1.q2")).toHaveAttribute("aria-expanded", "false")
  expect(await topOf(page, "pr1.q1")).toBeCloseTo(before, 0)

  // The first is as it was left: its solution is shown again.
  await spot(page, "pr1.q2").click()
  await expect(solution(page)).toHaveCSS("filter", "none")
  await page.keyboard.press("Escape")
  await expect(panel(page)).toHaveCount(0)
  await expect(spot(page, "pr1.q2")).toBeFocused()

  await page.goto("/book/TEST_SE1/3?view=larger")
  await rest(page, "pr1.q2").locator("[data-more]").click()
  await expect(panel(page).getByRole("status")).toHaveText(
    "لا يوجد تلميح لهذا السؤال بعد.",
  )
  await expect(panel(page).getByRole("button")).toHaveText(["إظهار الحل"])
})

test("one key shows the solutions of all the branches, and closes them", async ({
  page,
}) => {
  await openBook(page, "/book/TEST_SE1/6?view=larger")
  await page
    .getByRole("button", { name: "إظهار حل الفرعين", exact: true })
    .click()
  await expect(panel(page)).toHaveCount(2)
  for (const one of await solution(page).all())
    await expect(one).toHaveCSS("filter", "none")
  await picture(page, "branches")
  const close = page.getByRole("button", { name: "إغلاق حل الفروع" })
  await expect(close).toHaveAttribute("aria-pressed", "true")
  await close.click()
  await expect(panel(page)).toHaveCount(0)
})

test("back from the video and from MathLab to the same page, question and state", async ({
  page,
}) => {
  await openBook(page, "/book/TEST_SE1/3?view=larger")
  await rest(page, "pr1.q1").locator("[data-more]").click()
  await expect(hint(page, 1)).toBeVisible()
  await press(page, "إظهار الحل")
  await expect(solution(page)).toHaveCSS("filter", "none")
  const url = page.url()
  for (const [open, leave] of [
    ["video", () => page.goBack()],
    ["sheet", () => page.goBack()],
    [
      "video",
      () => screen(page).getByRole("button", { name: "إغلاق" }).click(),
    ],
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

test("turning, the strip of the lesson, and «توقفت هنا» at the next visit", async ({
  page,
}) => {
  await openBook(page)
  const strip = page.getByRole("navigation", { name: "صفحات الدرس" })
  await expect(strip.getByRole("link")).toHaveCount(5)
  await expect(strip.locator("[aria-current=page]")).toHaveText("11")
  await page.getByRole("link", { name: "الصفحة التالية" }).click()
  await expect(page).toHaveURL("/book/TEST_SE1/2")
  await expect(strip.locator("[aria-current=page]")).toHaveText("12")
  await strip.getByRole("link", { name: "صفحة 15" }).click()
  await expect(page).toHaveURL("/book/TEST_SE1/5")
  // After the lesson's last page comes its end (D120).
  await expect(page.getByRole("link", { name: "الصفحة التالية" })).toHaveCount(
    0,
  )
  await expect(page.getByRole("link", { name: "ختام الدرس" })).toBeVisible()
  await page.getByRole("link", { name: "الصفحة السابقة" }).click()
  await expect(page).toHaveURL("/book/TEST_SE1/4")
  await strip.getByRole("link", { name: "صفحة 11" }).click()

  // The sheet of a part of an example is where the student stops.
  const saved = page.waitForResponse("**/practice/book-place")
  await door(page, "ex1.q2", "sheet").click()
  await saved
  await screen(page).getByRole("button", { name: "إغلاق" }).click()
  if (!small(page))
    await expect(page.locator("[data-saved-place]")).toHaveText(
      "مكانك محفوظ عند مثال 1، الفرع 2",
    )
  await page.getByRole("link", { name: "ارجع إلى فهرس كتاب الطالب" }).click()
  await expect(page).toHaveURL("/book/TEST_SE1")
  await expect(page.locator("[data-saved-place]")).toHaveText("توقفت هنا")
  await expect(page.locator(".app-lead")).toContainText(
    "صفحة 11، مثال 1، الفرع 2",
  )
  await page.getByRole("link", { name: "كمّل من مكانك" }).click()
  await expect(page).toHaveURL("/book/TEST_SE1/1")
  await expect(page.locator("[data-stay]")).toHaveText("توقفت هنا")
  await picture(page, "stay")
  const { onPrint, overlapping } = await layer(page, "TEST_SE1", 1)
  expect({ onPrint, overlapping }).toEqual({ onPrint: [], overlapping: 0 })
})

test("a phone: the whole page first, then larger at what was pressed", async ({
  page,
}) => {
  test.skip(!small(page), "a computer shows the page at its size")
  await page.emulateMedia({ reducedMotion: "reduce" })
  await openBook(page, "/book/TEST_SE1/3")
  await drawn(page)
  await expect(leaf(page)).toHaveAttribute("data-leaf", "whole")
  // Two icons, named once over the page.
  await expect(page.locator(".bk-legend")).toHaveText("فيديو الشرحMathLab")
  await page.getByRole("button", { name: "كبّر السؤال 2" }).click()
  await expect(leaf(page)).toHaveAttribute("data-leaf", "larger")
  await expect(spot(page, "pr1.q2")).toBeFocused()
  const part = page.locator("[data-part-of-page]").filter({
    has: page.locator('[data-pair$="/pr1.q2"]'),
  })
  const { y } = (await part.boundingBox()) ?? { y: -1 }
  expect(y).toBeGreaterThanOrEqual(55)
  for (const key of await part.getByRole("button").all()) {
    const box = await key.boundingBox()
    expect(box?.height).toBeGreaterThanOrEqual(48)
  }
  await picture(page, "larger")
  expect(await sideways(page)).toBeLessThanOrEqual(0)

  // The phone's back button makes it whole again.
  await page.goBack()
  await expect(leaf(page)).toHaveAttribute("data-leaf", "whole")
  // A press beside the questions opens the nearest piece: here the figure.
  const box = await leaf(page).boundingBox()
  const figure = await page.locator("svg.bk-slice").last().boundingBox()
  if (!box || !figure) throw new Error("not on the page")
  await page
    .locator("svg.bk-slice")
    .last()
    .click({
      position: { x: box.width / 2, y: figure.height / 3 },
    })
  await expect(spot(page, "f1")).toBeFocused()
  await page.getByRole("button", { name: "كاملة" }).click()
  await expect(leaf(page)).toHaveAttribute("data-leaf", "whole")
  // An address that opens a question opens it where it can be read.
  await page.goto("/book/TEST_SE1/3?open=pr1.q1")
  await expect(leaf(page)).toHaveAttribute("data-leaf", "larger")
  await expect(panel(page)).toBeInViewport()
})

test("figure parts: what is printed, and a meaning only when there is one", async ({
  page,
}) => {
  await openBook(page, "/book/TEST_SE1/2?view=larger")
  await page.getByRole("button", { name: "أجزاء الرسمة" }).click()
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
    "ختام الدرس",
  ])
  await picture(page, "contents-card")
  await lesson.click()
  await expect(card).toHaveCount(0)

  // A number shows its line, and says what is there or what there is.
  const number = page.getByLabel("عندك رقم الصفحة؟")
  await number.fill("99")
  await expect(number).toHaveAccessibleDescription(
    "صفحات هذا الكتاب من 11 إلى 30.",
  )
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
  await expect(page.locator(".app-canvas").getByRole("link")).toHaveText([
    /الغلاف/,
    /الوحدة 1/,
    /درس الخريطة/,
    /اختبار الوحدة/,
    /ملحقات/,
  ])
  await page.getByRole("link", { name: /درس الخريطة/ }).click()
  await expect(page).toHaveURL("/book/TEST_H11/3")
})

test("the account and the assistant's bar", async ({ page }) => {
  await openBook(page)
  await page.getByText("أحمد").click()
  await expect(page.getByRole("link", { name: "أجهزتي" })).toBeVisible()
  await page.keyboard.press("Escape")
  await expect(page.getByRole("link", { name: "أجهزتي" })).toBeHidden()
  await page.getByRole("button", { name: "اسأل مساعدك" }).click()
  await expect(page.getByText("مساعدك غير جاهز بعد.")).toBeVisible()
  await page.getByText("أحمد").click()
  await page.getByRole("button", { name: "تسجيل الخروج" }).click()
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

/** What each step shows from top to bottom, and the space around it. */
const stepBlocks = (page: Page, inside: string) =>
  page.locator(`${inside} [data-step-block]`).evaluateAll((blocks) => {
    const boxes = blocks.map((one) => one.getBoundingClientRect())
    return blocks.map((block, index) => {
      const reason = block.querySelector("[data-reason]")
      const line = block.lastElementChild as Element
      return {
        reason: reason?.textContent ?? null,
        inner: reason
          ? line.getBoundingClientRect().top -
            reason.getBoundingClientRect().bottom
          : 0,
        outer: index ? boxes[index].top - boxes[index - 1].bottom : null,
      }
    })
  })

test("the board and MathLab agree at every pause, a reason above its line", async ({
  page,
}) => {
  await openBook(page, "/book/TEST_SE1/5?video=ex2")
  const dialog = page.locator("dialog[data-full-screen]")
  const slider = dialog.getByRole("slider", { name: "موضع الشرح" })
  await dialog.getByRole("button", { name: "إيقاف", exact: true }).click()
  const maths = (all: Element[]) =>
    all.map((one) => one.querySelector("annotation")?.textContent)

  // Two seconds a line, and its writing takes the first 1.2 of them. Each of
  // the three pauses is in the middle of writing the second line of a part.
  for (const [part, at, whole] of [
    [1, 2900, 1],
    [2, 6900, 3],
    [3, 10_900, 5],
  ]) {
    await slider.fill(String(at))
    const steps = dialog.locator("[data-step]")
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
    const board = await stepBlocks(page, "[data-board]")

    await dialog.getByRole("button", { name: "بدي أكمّل لحالي" }).click()
    const box = dialog.locator("[data-prefill] li")
    await expect(box).toHaveCount(whole)
    expect(await box.evaluateAll(maths)).toEqual(finished)
    const sheet = await stepBlocks(page, "[data-prefill]")
    if (part === 2) await picture(page, "sheet-half-written")

    // The same rule in both: the reason first, close to its own line and far
    // from the one before it.
    expect(sheet.map(({ reason }) => reason)).toEqual(
      board.slice(0, whole).map(({ reason }) => reason),
    )
    for (const { reason, inner, outer } of [...board, ...sheet]) {
      expect(reason).toMatch(/^(المعطى|بالجمع) \d$/)
      expect(inner).toBeGreaterThanOrEqual(0)
      expect(inner).toBeLessThan(4)
      if (outer !== null) expect(outer).toBeGreaterThanOrEqual(16)
    }
    await dialog.getByRole("button", { name: "ارجع للفيديو" }).click()
    await expect(slider).toHaveValue(String(at))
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
  await page.getByRole("link", { name: /^درس تجريبي/ }).click()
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
        .locator("image")
        .evaluate((image) => !!image.getAttribute("href")),
    )
    .toBe(true)
})
