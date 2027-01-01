import { randomUUID } from "node:crypto"
import { expect, type Page, test } from "@playwright/test"

import { begun, expectPlayer, fromMenu, leave, positionOf } from "./explain"
import { smallTargets } from "./keys"
import { soloFaults } from "./solo"
import { call, makeAccount, subscribe } from "./student"

// «موادي», a subject, the lesson's end, its summary and «اختبر نفسك», on the
// made-up book in synthetic-book.mjs: each state of their boards that the app
// can reach, at the width of a phone and of a window.
test.skip(!!process.env.API_PROXY_TARGET, "needs the stub's synthetic book")
test.use({ reducedMotion: "reduce" } as object)

const SUBJECT = "/subjects/12/الرياضيات"
const END = "/book/TEST_SE1/lesson/1"
const TEST = `${END}/test`

async function open(
  page: Page,
  path: string,
  { grade = 12 as 11 | 12, plan = true } = {},
) {
  const name = `m_${randomUUID().replaceAll("-", "").slice(0, 12)}`
  await makeAccount(page, name, { grade })
  if (plan) await subscribe(page)
  await page.goto(path)
}

const small = (page: Page) => (page.viewportSize()?.width ?? 0) <= 860
const heading = (page: Page, name: string) =>
  page.getByRole("heading", { level: 1, name, exact: true })
const lead = (page: Page) => page.locator(".sj-facts")
const main = (page: Page) => page.locator(".app-key-main").first()
const subject = (page: Page, name: string) =>
  page.locator(`[data-subject="${name}"]`)
const book = (page: Page, id: string) => page.locator(`[data-book=${id}]`)
const door = (page: Page, name: string) =>
  page.locator(".sj-doors li").filter({ hasText: name })
const panel = (page: Page) => page.locator("[data-panel]")
const screen = (page: Page) => page.locator("dialog[data-full-screen]")

/** Where the student is in a book, and work on a question's sheet. */
const place = (page: Page, id: string, sheet: number, key?: string) =>
  call(page, "PUT", "practice/book-place", {
    book_id: id,
    page: sheet,
    activity_id: key ? `${id}/p00${sheet}/${key}` : null,
    view: key ? "question" : null,
  })
const write = (page: Page, activity_id: string) =>
  call(page, "PUT", "practice/sheet", {
    activity_id,
    base_revision: 0,
    started_from: null,
    strokes: [],
    typed: ["$5$"],
  })

/** What must hold on every screen of the family, and its picture. */
async function check(page: Page, name: string) {
  await page.evaluate(() => document.fonts.ready)
  const problems = await page.evaluate(() => {
    const found: string[] = []
    const root = document.documentElement
    if (root.scrollWidth > root.clientWidth) found.push("scrolls sideways")
    if (document.querySelectorAll("h1").length !== 1) found.push("not one h1")
    if (document.querySelectorAll("main").length !== 1)
      found.push("not one main")
    const sizes = new Set<string>()
    for (const node of document.querySelectorAll("main *, .app-title *")) {
      // The words of a drawn cover are as large as the cover.
      if (node.closest(".katex, [data-watermark], svg, .cv")) continue
      const style = getComputedStyle(node)
      sizes.add(style.fontSize)
      if (style.animationIterationCount === "infinite") found.push("a loop")
      if (
        (node.matches(".app-key, .app-title h1") &&
          node.scrollWidth >
            // A chip is wider to the thumb by two at each side.
            node.clientWidth + (node.matches(".bk-key") ? 2 : 1)) ||
        style.backgroundImage !== "none"
      )
        found.push(`cut, or a picture behind: ${node.outerHTML}`)
    }
    for (const size of sizes)
      if (!["14px", "16px", "18px", "20px", "24px", "28px"].includes(size))
        found.push(`text of ${size}`)
    if (document.querySelectorAll(".app-key-main").length > 1)
      found.push("too many blue keys")
    return found
  })
  problems.push(
    ...(await smallTargets(
      page,
      "a, button, input, summary",
      ".rd-leaf:not(.rd-phone), [data-leaf=wide], [data-leaf=whole]",
    )),
  )
  problems.push(...(await soloFaults(page)))
  expect(problems).toEqual([])
  await page.screenshot({
    path: `.screenshots/subjects-${name}-${test.info().project.name}.png`,
    fullPage: true,
  })
}

test("the shelf: what is ready by its covers, and once what is not", async ({
  page,
}) => {
  await open(page, "/subjects")
  await expect(heading(page, "موادي")).toBeVisible()
  await expect(page.locator(".hm-title p")).toHaveText(
    "الثاني عشر، العلوم والتكنولوجيا والهندسة",
  )
  await expect(page.locator("[data-subject]")).toHaveCount(1)
  const maths = subject(page, "الرياضيات")
  // The student's book has its cover. The workbook has none, and gets a drawn one.
  await expect(maths.locator("[data-cover=official] img")).toHaveCount(1)
  await expect(maths.locator("[data-cover=drawn]")).toContainText(
    "كتاب التمارين",
  )
  await expect(page.getByText("غير جاهزة بعد")).toHaveCount(1)
  await expect(page.locator("[data-coming]")).toHaveText([
    "الفيزياء",
    /الإنجليزي/,
  ])
  await expect(page.locator("[data-coming] a")).toHaveCount(0)
  // The cover of a book that is not loaded is known all the same.
  await expect(
    page.locator("[data-coming=الفيزياء] [data-cover=official]"),
  ).toHaveCount(1)
  await check(page, "shelf")
})

test("a cover that does not come leaves a drawn one, and no broken picture", async ({
  page,
}) => {
  await page.route("**/library/books/*/cover", (route) =>
    route.fulfill({ status: 404, json: { code: "no_cover" } }),
  )
  await open(page, "/subjects")
  const maths = subject(page, "الرياضيات")
  await expect(maths.locator("[data-cover=drawn]")).toHaveCount(2)
  await expect(maths).toContainText("كتاب الطالب")
  await expect(page.locator("[data-cover] img")).toHaveCount(0)
  await check(page, "shelf-drawn")
})

test("once the field's list is whole, the shelf is that list in its order", async ({
  page,
}) => {
  await page.route("**/api/v1/library/subjects", async (route) => {
    const { subjects } = await (await route.fetch()).json()
    const none = (title: string) => ({ title, exam: "required", books: [] })
    const json = {
      complete: true,
      subjects: [
        none("الكيمياء"),
        { ...subjects[0], exam: "choice" },
        none("الفيزياء"),
      ],
    }
    await route.fulfill({ json })
  })
  await open(page, "/subjects")
  await expect(page.locator("[data-subject]")).toHaveCount(1)
  // Nothing of our own is added to it, and the known cover stands.
  await expect(page.locator("[data-coming]")).toHaveText([
    /الكيمياء/,
    "الفيزياء",
  ])
  await expect(
    page.locator("[data-coming=الفيزياء] [data-cover=official]"),
  ).toHaveCount(1)
})

test("a pair opens side by side, each book with its own place, and then the book", async ({
  page,
}) => {
  await open(page, "/subjects")
  await subject(page, "الرياضيات").getByRole("link").click()
  await expect(page).toHaveURL(encodeURI(SUBJECT))
  await expect(heading(page, "الرياضيات")).toBeVisible()
  const [student, workbook] = [book(page, "TEST_SE1"), book(page, "TEST_WB1")]
  const [first, second] = [
    await student.boundingBox(),
    await workbook.boundingBox(),
  ]
  expect(first?.y).toBe(second?.y)
  expect(first?.x).toBeGreaterThan(second?.x ?? 0)
  await expect(student).toContainText("لم تفتحه بعد")
  await expect(student).toContainText("فيه 32 سؤالًا")
  await expect(student).toContainText("المجهّز منه 6 من 40 صفحة")
  await expect(main(page)).toHaveText("ابدأ من صفحة 11")
  await check(page, "pair-new")

  await place(page, "TEST_SE1", 3)
  await write(page, "TEST_SE1/p003/pr1.q1")
  await page.reload()
  await expect(student).toContainText("صفحة 13 من 40")
  await expect(student).toContainText("كتبت في سؤال واحد من 32")
  await expect(workbook).toContainText("لم تفتحه بعد")
  await check(page, "pair")

  await student.getByRole("link", { name: "فهرس كتاب الطالب" }).click()
  await expect(page).toHaveURL("/book/TEST_SE1")
  await page.goBack()
  await page.getByRole("link", { name: "تقدّمك في هذه المادة" }).click()
  await expect(page).toHaveURL(encodeURI("/progress/12/الرياضيات"))
  await page.goBack()
  await workbook.getByRole("link", { name: "ابدأ من صفحة 15" }).click()
  await expect(page).toHaveURL("/book/TEST_WB1/5")
  await page.goBack()
  await page.getByRole("link", { name: "كمّل من صفحة 13" }).click()
  await expect(page).toHaveURL("/book/TEST_SE1/3")
  await page.goBack()
  await page.getByRole("link", { name: "رجوع إلى موادي" }).click()
  await expect(page).toHaveURL("/subjects")
})

test("one book of a subject is ready, in the eleventh grade", async ({
  page,
}) => {
  await open(page, "/subjects", { grade: 11 })
  await expect(heading(page, "موادي")).toBeVisible()
  // What the eleventh sits is its own, ready or not.
  await expect(page.locator("[data-coming]")).toHaveText([
    /الرياضيات/,
    /اللغة العربية/,
    /الإنجليزي/,
    /التربية الإسلامية/,
  ])
  await check(page, "one-book")
  await subject(page, "تاريخ الأردن").getByRole("link").click()
  await expect(heading(page, "تاريخ الأردن")).toBeVisible()
  await expect(page.locator("[data-book]")).toHaveCount(1)
  await check(page, "subject-one-book")

  await page.goto("/subjects/11/الكيمياء")
  await expect(heading(page, "هذه المادة غير موجودة")).toBeVisible()
})

test("without a consent the books are there, and the trial lesson is the way in", async ({
  page,
}) => {
  await open(page, "/subjects", { plan: false })
  await subject(page, "الرياضيات").getByRole("link").click()
  await expect(main(page)).toHaveText("افتح الدرس التجريبي")
  await check(page, "trial")
  await main(page).click()
  await expect(page).toHaveURL("/book/TEST_SE1/1")
})

test("the lesson's end after its last page, with exercises left", async ({
  page,
}) => {
  await open(page, "/book/TEST_SE1/5")
  const saved = page.waitForResponse("**/practice/book-place")
  await saved
  await page.getByRole("link", { name: "ختام الدرس" }).first().click()
  await expect(page).toHaveURL(END)
  await expect(heading(page, "ختام الدرس")).toBeVisible()
  await expect(lead(page)).toContainText("وصلت آخر الدرس")
  await expect(lead(page)).toContainText("الصفحات 11 إلى 15")
  await expect(page.locator("[data-left]")).toHaveText("29 تمرينًا غير مكتمل")
  // Always the five (D124). What is not made yet says so, and is no link.
  await expect(page.locator(".sj-doors b")).toHaveText([
    "ملخّص الدرس",
    "الخرائط الذهنية",
    "اختبر نفسك",
    "امتحان الدرس",
    "أسئلة السنوات",
  ])
  for (const name of ["الخرائط الذهنية", "أسئلة السنوات"]) {
    await expect(door(page, name)).toContainText(/غير جاهزة بعد/)
    await expect(door(page, name).getByRole("link")).toHaveCount(0)
  }
  await expect(door(page, "اختبر نفسك")).toContainText(
    /\d+ .+ من كتابك: «أتحقَّق من فهمي»/,
  )
  await expect(page.locator(".sj-pages .sj-page")).toHaveCount(5)
  await expect(page.getByText(/%/)).toHaveCount(0)
  await check(page, "end-left")

  await page.getByRole("link", { name: "ارجع إلى الكتاب" }).click()
  await expect(page).toHaveURL("/book/TEST_SE1/5")
  await page.goto(END)
  await page.getByRole("link", { name: "الدرس التالي: درس تالٍ" }).click()
  await expect(page).toHaveURL("/book/TEST_SE1/6")
})

test("the lesson's end from the index, and of a lesson that is not whole", async ({
  page,
}) => {
  await open(page, END)
  await expect(lead(page)).toContainText("فتحته من الفهرس")
  await expect(page.getByText("درسته على الورق أو مع أستاذ؟")).toBeVisible()
  await page.getByRole("button", { name: "درسته خارج المنصة" }).click()
  await expect(
    page.getByText("تسجيل ما درسته خارج المنصة غير جاهز بعد."),
  ).toBeVisible()
  await check(page, "end-index")
  await main(page).click()
  await expect(page).toHaveURL(TEST)
  await page.getByRole("link", { name: "ارجع إلى ختام الدرس" }).click()

  await page.goto("/book/TEST_SE1/lesson/6")
  await expect(page.getByText(/^الدرس ناقص/)).toBeVisible()
  await expect(
    page.getByText("ما بعد هذا الدرس في الكتاب غير مجهّز بعد."),
  ).toBeVisible()
  for (const name of ["ملخّص الدرس", "اختبر نفسك"])
    await expect(door(page, name).getByRole("link")).toHaveCount(0)
  await check(page, "end-not-whole")

  await page.goto("/book/TEST_SE1/lesson/2")
  await expect(heading(page, "هذا الدرس غير موجود")).toBeVisible()
})

test("the lesson's end with one exercise left, and then with none", async ({
  page,
}) => {
  await open(page, END)
  const { body } = await call(
    page,
    "GET",
    "practice/lesson-work?book=TEST_SE1&first_page=1",
  )
  type Work = { activity_id: string; kind: string }
  const questions = (body.activities as Work[]).filter(
    ({ kind }) => kind === "question",
  )
  const last = questions.find(({ activity_id }) =>
    activity_id.endsWith("p003/pr1.q1"),
  )
  for (const one of questions)
    if (one !== last) await write(page, one.activity_id)
  await place(page, "TEST_SE1", 5)
  await page.reload()
  await expect(page.locator("[data-left]")).toHaveText("تمرين واحد غير مكتمل")
  await expect(page.locator(".sj-pages .sj-mark")).toHaveCount(1)
  await page.getByRole("link", { name: "صفحة 13، بقي السؤال\u00a01" }).click()
  await expect(page).toHaveURL("/book/TEST_SE1/3?open=pr1.q1")

  await page.goto(END)
  await write(page, last?.activity_id ?? "")
  await place(page, "TEST_SE1", 5)
  await page.reload()
  await expect(lead(page)).toContainText("أنهيت الدرس")
  await expect(page.getByText("كل تمارين الدرس مكتملة")).toBeVisible()
  await check(page, "end-done")
  await page.goto(TEST)
  await expect(lead(page)).toContainText("جرّبت الأسئلة كلها")
  await main(page).click()
  await expect(page).toHaveURL(END)
})

test("the summary is the book's own print, and the map says it is not ready", async ({
  page,
}) => {
  await open(page, END)
  await door(page, "ملخّص الدرس").getByRole("link").click()
  await expect(page).toHaveURL(`${END}/summary`)
  await expect(heading(page, "ملخّص الدرس")).toBeVisible()
  await expect(page.getByText(/شرحها المختصر غير جاهز/)).toBeVisible()
  const law = page.locator("[data-law=law1]")
  await expect(law.locator("h2 .katex")).toHaveCount(1)
  await expect(
    law.getByRole("img", { name: /كما طُبعت في صفحة 11/ }),
  ).toBeVisible()
  // One without a name goes by the word printed over it.
  await expect(page.locator("[data-law=law2] h2")).toHaveText("مفهوم أساسي")
  const review = page.getByRole("button", { name: "راجع معي" })
  await expect(review).toHaveAttribute("aria-disabled", "true")
  await expect(review).toHaveAccessibleDescription(
    "المراجعة مع مساعدك غير جاهزة بعد.",
  )
  // Under the pointer or the focus; on a phone it is always in sight.
  const why = page.locator("#review-waits")
  await expect(why).toHaveCSS("opacity", small(page) ? "1" : "0")
  await review.focus()
  await expect(why).toHaveCSS("opacity", "1")
  await review.blur()
  await check(page, "summary")
  await law.getByRole("link", { name: "مثال 2، صفحة 11" }).click()
  await expect(page).toHaveURL("/book/TEST_SE1/1?open=ex2")
  await page.goBack()

  await page.getByRole("link", { name: "الخريطة", exact: true }).click()
  await expect(heading(page, "الخريطة الذهنية")).toBeVisible()
  await expect(page.locator("[data-not-ready]")).toContainText("غير جاهزة بعد")
  await expect(page.locator(".sj-switch [aria-current=page]")).toHaveText(
    "الخريطة",
  )
  await check(page, "map")
  await page.getByRole("link", { name: "ارجع إلى ختام الدرس" }).click()
  await expect(page).toHaveURL(END)

  await page.goto("/book/TEST_SE1/lesson/6/summary")
  await expect(page.locator("[data-not-ready]")).toContainText(
    "ملخّص هذا الدرس غير جاهز بعد",
  )
})

test("«اختبر نفسك»: the boxes on their real pages, two hints, then the solution", async ({
  page,
}) => {
  await open(page, TEST)
  await expect(heading(page, "اختبر نفسك")).toBeVisible()
  await expect(lead(page)).toContainText("«أتحقَّق من فهمي» في كتابك")
  await expect(page.getByText(/في صفحتين/)).toBeVisible()
  // The assistant stays out of it (D128).
  await expect(page.locator("[data-assistant]")).toBeHidden()
  // The page opens at the questions of the box, and at nothing else on it.
  await expect(page.locator("[data-page-image]")).toBeAttached()
  await expect(page.locator("[data-pair]")).toHaveCount(2)
  await expect(page.locator('[data-pair*="/ex"]')).toHaveCount(0)
  await check(page, "test-open")

  await page.getByRole("button", { name: "صفحة 13" }).click()
  await expect(page).toHaveURL(`${TEST}?page=3`)
  const shown = '[data-spot$="p003/pr1.q1"]'
  if (small(page))
    await page.getByRole("button", { name: "كبّر السؤال 1" }).click()
  await page.locator(shown).click()
  const words = panel(page).locator("[data-solution]")
  await expect(words).toHaveCSS("filter", "blur(6px)")
  await panel(page).getByRole("button", { name: "التلميح الأول" }).click()
  await panel(page).getByRole("button", { name: "التلميح الثاني" }).click()
  await expect(panel(page).locator("[data-hint]")).toHaveCount(2)
  await expect(words).toHaveCSS("filter", "blur(6px)")
  await check(page, "test-hint")
  const told = page.waitForResponse("**/practice/solutions/opened")
  await panel(page).getByRole("button", { name: "إظهار الحل" }).click()
  expect((await told).status()).toBe(200)
  await expect(words).toHaveCSS("filter", "none")
  await check(page, "test-solution")
  if (small(page)) {
    await page.getByRole("button", { name: "الصفحة كاملة" }).click()
    await expect(page.locator("[data-leaf=whole]")).toBeVisible()
  }
  await page.getByRole("button", { name: "الصفحة السابقة" }).click()
  await expect(page).toHaveURL(`${TEST}?page=1`)
})

test("«اختبر نفسك»: the blue key brings the next question, and a try counts", async ({
  page,
}) => {
  await open(page, TEST)
  await expect(main(page)).toHaveText("ابدأ من صفحة 11")
  await main(page).click()
  // Its solution is not ready, so nothing opens: it is brought into sight.
  await expect(page.getByText(/^.*غير جاهزة بعد\.$/)).toBeVisible()
  await expect(
    page.locator('[data-pair$="p001/pr1.a"] [data-open=sheet]'),
  ).toBeInViewport()

  await page.locator('[data-pair$="p001/pr1.a"] [data-open=sheet]').click()
  await expect(screen(page)).toHaveAttribute("data-full-screen", "sheet")
  await fromMenu(page, "إدخال رياضي")
  await expect(screen(page).locator("math-field")).toBeFocused()
  await page.keyboard.type("5")
  await expect(screen(page).locator("math-field")).toHaveJSProperty(
    "value",
    "5",
  )
  await page.keyboard.press("Enter")
  await expect(screen(page).locator("[data-save-note]")).toHaveText("محفوظ")
  await leave(page)
  await expect(screen(page)).toHaveCount(0)
  await expect(lead(page)).toContainText(/جرّبت 1 من \d+/)
  await expect(
    page.locator('[data-pair$="p001/pr1.a"] [data-open=sheet]'),
  ).toBeFocused()
  await expect(main(page)).toHaveText("كمّل من صفحة 11")
  await main(page).click()
  await expect(
    page.locator('[data-pair$="p001/pr1.b"] [data-open=video]'),
  ).toBeFocused()

  // With those of the page tried, it goes to the next page and opens there.
  await write(page, "TEST_SE1/p001/pr1.b")
  await write(page, "TEST_SE1/p003/pr1.q1")
  await page.reload()
  await expect(main(page)).toHaveText("كمّل من صفحة 13")
  await main(page).click()
  const spot = page.locator('[data-spot$="p003/pr1.q2"]')
  await expect(spot).toHaveAttribute("aria-expanded", "true")
  await expect(spot).toBeInViewport()
  await page.locator('[data-spot$="p003/pr1.q1"]').click()
  await expect(panel(page).locator("[data-tried]")).toHaveText("محاولتك محفوظة")
})

/**
 * «اختبر نفسك» at the first question of its second page, opened with a hint.
 * The made-up book explains no question of a box, so the explanation of its
 * first example, at half its speed, answers for this one.
 */
async function atQuestion(page: Page) {
  await page.route("**/library/explanation?**", async (route) => {
    const asked = new URL(route.request().url()).searchParams.get("activity")
    const answer = await route.fetch({
      url: route.request().url().replace(/=.+$/, "=TEST_SE1/p001/ex1"),
    })
    const json = await answer.json()
    for (const step of json.steps) {
      step.start_ms *= 2
      step.end_ms *= 2
    }
    json.duration_ms *= 2
    await route.fulfill({ json: { ...json, activity_id: asked } })
  })
  await open(page, `${TEST}?page=3`)
  if (small(page))
    await page.getByRole("button", { name: "كبّر السؤال 1" }).click()
  await page.locator('[data-spot$="p003/pr1.q1"]').click()
  await panel(page).getByRole("button", { name: "التلميح الأول" }).click()
  await expect(panel(page).locator("[data-hint]")).toHaveCount(1)
}
const key = (page: Page, what: "video" | "sheet") =>
  page.locator(`[data-pair$="p003/pr1.q1"] [data-open=${what}]`)
const press = (page: Page, name: string) =>
  screen(page).getByRole("button", { name, exact: true }).click()

/** What the student left, and must find again. */
async function left(page: Page) {
  await expect(panel(page).locator("[data-hint]")).toHaveCount(1)
  return {
    url: page.url(),
    scroll: await page.evaluate(() => window.scrollY),
  }
}

test("«اختبر نفسك»: from the explanation to MathLab, back to the same moment, and out to the same question", async ({
  page,
}) => {
  await atQuestion(page)
  await key(page, "video").scrollIntoViewIfNeeded()
  const before = await left(page)
  await key(page, "video").click()
  await expect(page).toHaveURL(/video=pr1\.q1/)
  await expectPlayer(page, "before")
  await press(page, "شغّل الشرح")
  await expect(begun(page)).toHaveCount(2)
  await press(page, "أوقف")
  await expectPlayer(page, "paused")
  const at = await positionOf(page)
  await page.screenshot({
    path: `.screenshots/subjects-test-video-${test.info().project.name}.png`,
  })

  await screen(page)
    .getByRole("button", { name: /^كمّل الحل بنفسي/ })
    .click()
  await expect(screen(page)).toHaveAttribute("data-full-screen", "sheet")
  await expect(screen(page).locator("[data-ink]")).toBeVisible()
  // The hint opened on the page is open here too, one press away.
  await fromMenu(page, "تلميح")
  await expect(screen(page).locator("[data-hint]")).toHaveCount(1)
  // And the assistant has no key in «اختبر نفسك».
  await expect(screen(page).locator("[data-assistant]")).toHaveCount(0)
  await page.screenshot({
    path: `.screenshots/subjects-test-sheet-${test.info().project.name}.png`,
  })
  await press(page, "ارجع إلى الشرح")
  await expect(screen(page)).toHaveAttribute("data-full-screen", "video")
  await expectPlayer(page, "playing")
  // Never from the beginning again, nor from further on.
  const again = await positionOf(page)
  expect(again).toBeGreaterThanOrEqual(at)
  expect(again).toBeLessThan(at + 2500)
  await press(page, "أوقف")

  await leave(page)
  await expect(screen(page)).toHaveCount(0)
  expect(await left(page)).toEqual(before)
  await expect(key(page, "video")).toBeFocused()
})

test("«اختبر نفسك»: the phone's back button closes the full screen, whichever of the two is on it", async ({
  page,
}) => {
  await atQuestion(page)
  await key(page, "sheet").scrollIntoViewIfNeeded()
  const before = await left(page)
  for (const what of ["video", "sheet"] as const) {
    await key(page, what).click()
    await expect(screen(page)).toHaveAttribute("data-full-screen", what)
    await page.goBack()
    await expect(screen(page)).toHaveCount(0)
    expect(await left(page)).toEqual(before)
    await expect(key(page, what)).toBeFocused()
  }

  // The explanation took the place of the sheet: one step back closes both.
  await key(page, "sheet").click()
  await fromMenu(page, "فيديو الشرح")
  await expect(page).toHaveURL(/video=pr1\.q1/)
  await expectPlayer(page, "playing")
  await page.goBack()
  await expect(screen(page)).toHaveCount(0)
  expect(await left(page)).toEqual(before)

  // Opened from the page again, it plays only when it is asked to.
  await key(page, "video").click()
  await expect(screen(page).locator("[data-player]")).toHaveAttribute(
    "data-player",
    /^(before|paused)$/,
  )
  const stopped = await positionOf(page)
  await page.waitForTimeout(400)
  expect(await positionOf(page)).toBe(stopped)
})

test("by keyboard: back, then each book by its keys, the blue one first", async ({
  page,
}) => {
  await open(page, SUBJECT)
  await expect(main(page)).toBeVisible()
  const order = await page.evaluate(() => {
    const all = [
      ...document.querySelectorAll<HTMLElement>(
        ".app-title a, .app-title button, main a, main button",
      ),
    ].filter((one) => one.offsetParent && one.tabIndex >= 0)
    return all.map((one) => one.className.split(" active")[0])
  })
  expect(order).toEqual([
    "sh-back",
    "app-key app-key-main",
    "app-quiet",
    "app-key",
    "app-quiet",
    "app-quiet sh-progress",
  ])
  await main(page).focus()
  await page.keyboard.press("Enter")
  await expect(page).toHaveURL("/book/TEST_SE1/1")
})

test("a page closed to the student closes «اختبر نفسك» too", async ({
  page,
}) => {
  await open(page, END)
  await page.route("**/library/books/TEST_SE1/pages/1", (route) =>
    route.fulfill({
      status: 403,
      json: {
        code: "subscription_required",
        message: "هذا الدرس يحتاج إلى باقة.",
      },
    }),
  )
  await page.goto(TEST)
  await expect(page.locator("[data-locked]")).toContainText("يحتاج إلى باقة")
  await expect(page.locator("[data-leaf]")).toHaveCount(0)
})
