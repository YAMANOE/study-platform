import { randomUUID } from "node:crypto"
import { expect, type Locator, type Page, test } from "@playwright/test"

// Everything here is the made-up book in synthetic-book.mjs.
test.skip(!!process.env.API_PROXY_TARGET, "needs the stub's synthetic book")

const spot = (page: Page, name: string) =>
  page
    .locator("[data-spot]")
    .and(page.getByRole("button", { name, exact: true }))
const panel = (page: Page) => page.locator("[data-panel]")
const spotNames = (page: Page) =>
  page
    .locator("[data-spot]")
    .evaluateAll((all) => all.map((one) => one.getAttribute("aria-label")))

async function box(locator: Locator) {
  const found = await locator.boundingBox()
  if (!found) throw new Error("not on the page")
  return found
}

/** Where things are, all read at one moment, whatever is still scrolling. */
const layout = (page: Page) =>
  page.evaluate(() => {
    const at = (query: string) => {
      const found = document.querySelector(query)?.getBoundingClientRect()
      return { top: found?.top ?? 0, bottom: found?.bottom ?? 0 }
    }
    const stage = at("[data-stage]")
    return {
      height: stage.bottom - stage.top,
      nextInside: at('[data-spot-box$="/ex1.q2"]').top - stage.top,
      next: at('[data-spot-box$="/ex1.q2"]'),
      print: at('[data-spot-box$="/ex1.q1"]'),
      panel: at("[data-panel]"),
    }
  })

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
  await page.goto(path)
}

async function picture(page: Page, name: string) {
  await page.evaluate(() => document.fonts.ready)
  await page.screenshot({
    path: `.screenshots/book-${name}-${test.info().project.name}.png`,
  })
}

test("my subjects: two books, and a lesson opens its first page", async ({
  page,
  baseURL,
}) => {
  const outside: string[] = []
  page.on("request", (request) => {
    const url = request.url()
    if (!url.startsWith(`${baseURL}/`) && !url.startsWith("data:"))
      outside.push(url)
  })
  await openBook(page, "/subjects")
  await expect(page.getByRole("heading", { level: 2 })).toHaveText([
    "الرياضيات · كتاب الطالب",
    "الرياضيات · كتاب التمارين",
  ])
  await expect(page.getByText("لم يُجهَّز درس من هذا الكتاب بعد.")).toBeVisible()
  await expect(page.getByRole("link", { name: "درس ناقص" })).toHaveCount(0)
  await picture(page, "subjects")

  await page.getByRole("link", { name: "درس تجريبي" }).click()
  await expect(page).toHaveURL("/book/TEST_SE1/1")
  await expect(
    page.getByRole("heading", { level: 1, name: "درس تجريبي" }),
  ).toBeVisible()
  await expect(page.getByText("صفحة 11", { exact: true })).toBeVisible()
  await expect(page.getByText("لم يراجع معلّم هذا المحتوى بعد.")).toBeVisible()
  await expect(page.getByRole("img", { name: /^صفحة 11 من/ })).toBeVisible()
  await expect(page.locator("[data-watermark] text")).toHaveText(/^ط-\d+$/)

  // Typesetting maths loads fonts: from this site only.
  await spot(page, "مثال 1، السؤال 1").click()
  await expect(panel(page).locator(".katex").first()).toBeVisible()
  await page.evaluate(() => document.fonts.ready)
  expect(outside).toEqual([])
})

test("spots: in reading order by keyboard, with a ring and 44px", async ({
  page,
}) => {
  await openBook(page)
  const names = [
    "مثال 1",
    "مثال 1، السؤال 1",
    "مثال 1، السؤال 2",
    "أتدرّب، السؤال a",
    "أتدرّب، السؤال b",
    "مثال 2",
  ]
  await expect(page.locator("[data-spot]")).toHaveCount(names.length)
  expect(await spotNames(page)).toEqual(names)
  for (const name of names) {
    const { width, height } = await box(spot(page, name))
    expect(width).toBeGreaterThanOrEqual(44)
    expect(height).toBeGreaterThanOrEqual(44)
  }

  await page.getByRole("button", { name: "200%" }).focus()
  for (const name of names) {
    await page.keyboard.press("Tab")
    // The scroller itself can take a stop before the first spot.
    if (
      name === names[0] &&
      !(await spot(page, name).evaluate((e) => e === document.activeElement))
    )
      await page.keyboard.press("Tab")
    await expect(spot(page, name)).toBeFocused()
    await expect(spot(page, name)).toHaveCSS(
      "outline",
      "3px solid rgb(15, 87, 184)",
    )
  }
  await page.keyboard.press("Enter")
  await expect(panel(page)).toContainText("الشرح التفاعلي")
  await page.keyboard.press("Escape")
  await expect(panel(page)).toHaveCount(0)
  await expect(spot(page, "مثال 2")).toBeFocused()
})

test("an example opens in its place and pushes the page down", async ({
  page,
}) => {
  await openBook(page)
  const first = spot(page, "مثال 1، السؤال 1")
  await expect(first).toBeVisible()
  const closed = await layout(page)

  await first.click()
  await expect(panel(page)).toHaveCount(1)
  await expect(first).toHaveAttribute("aria-expanded", "true")
  const open = await layout(page)
  const gap = open.panel.top - open.print.bottom
  expect(gap).toBeGreaterThanOrEqual(0)
  expect(gap).toBeLessThan(30)
  // Everything below moved by what was put in; nothing is covered.
  const added = open.height - closed.height
  expect(added).toBeGreaterThan(open.panel.bottom - open.panel.top)
  expect(open.nextInside).toBeCloseTo(closed.nextInside + added, 0)
  expect(open.next.top).toBeGreaterThan(open.panel.bottom)
  await picture(page, "example")

  // Another one: the first closes, and the tapped one is the open one.
  await spot(page, "أتدرّب، السؤال a").click()
  await expect(panel(page)).toHaveAttribute("data-panel", "practice")
  await expect(panel(page)).toHaveCount(1)
  await expect(first).toHaveAttribute("aria-expanded", "false")

  await panel(page).getByRole("button", { name: "إغلاق" }).click()
  await expect(panel(page)).toHaveCount(0)
  const again = await layout(page)
  expect(again.height).toBeCloseTo(closed.height, 0)
  expect(again.nextInside).toBeCloseTo(closed.nextInside, 0)
})

test("the explanation: one step at a time, then the result", async ({
  page,
}) => {
  await openBook(page)
  await spot(page, "مثال 1، السؤال 1").click()
  const steps = panel(page).locator("[data-step]")
  const result = panel(page).locator("[data-result]")
  const more = panel(page).getByRole("button", { name: "متابعة" })
  await expect(panel(page).locator("[data-statement]")).toContainText(
    "أحسب قيمة كل مما يأتي:",
  )
  await expect(steps).toHaveCount(1)
  await expect(steps).toContainText("المعطى")
  await expect(steps.locator("[dir=ltr]").first()).toHaveCSS("direction", "ltr")
  await more.click()
  await expect(steps).toHaveCount(2)
  await expect(result).toHaveCount(0)
  await more.click()
  await expect(steps).toHaveCount(3)
  await expect(result).toContainText("الناتج")
  await expect(more).toHaveCount(0)

  await panel(page)
    .getByRole("button", { name: /^فيديو الشرح/ })
    .click()
  await expect(
    panel(page).getByText("هذا مكان الفيديو، ولم يُسجّل بعد."),
  ).toBeVisible()
  await expect(steps.first()).toBeHidden()
  await panel(page)
    .getByRole("button", { name: /^الشرح التفاعلي/ })
    .click()
  await panel(page).getByRole("button", { name: "حلّ لحالك" }).click()
  await expect(panel(page).locator("[data-sheet]")).toBeVisible()
  await expect(steps.first()).toBeHidden()
})

test("an example that runs over two pages is one explanation", async ({
  page,
}) => {
  await openBook(page)
  await spot(page, "مثال 2").click()
  await panel(page).getByRole("button", { name: "متابعة" }).click()
  await expect(panel(page).locator("[data-step]")).toHaveCount(2)
  await expect(panel(page).locator("[data-result]")).toBeVisible()

  await page.getByRole("link", { name: "الصفحة التالية" }).first().click()
  await expect(page).toHaveURL("/book/TEST_SE1/2")
  await expect(panel(page)).toHaveCount(0)
  await spot(page, "مثال 2").click()
  await expect(panel(page).locator("[data-statement]")).toContainText("أحسب")
  await expect(panel(page).locator("[data-step]")).toHaveCount(1)
})

test("a broken formula or an unsure reading shows the page instead", async ({
  page,
}) => {
  await openBook(page)
  await spot(page, "مثال 1، السؤال 2").click()
  const step = panel(page).locator("[data-step]")
  await expect(step.first().locator("[data-math-error] img")).toBeVisible()
  await expect(panel(page).locator(".katex-error")).toHaveCount(0)
  await panel(page).getByRole("button", { name: "متابعة" }).click()
  await expect(step.nth(1).getByRole("img")).toBeVisible()
  await expect(step.nth(1).locator("[data-unsettled]")).toBeVisible()
  await expect(step.nth(1)).not.toContainText("غير مؤكد")
})

test("a question without a solution says so and invents nothing", async ({
  page,
}) => {
  await openBook(page)
  await spot(page, "أتدرّب، السؤال b").click()
  await expect(
    panel(page).getByText("لم يُجهَّز حلّ هذا السؤال بعد."),
  ).toBeVisible()
  await expect(page.getByRole("button", { name: "إظهار الحل" })).toHaveCount(0)
  await expect(panel(page).getByText("التلميح")).toHaveCount(0)
  await panel(page).getByRole("button", { name: "ورقة الحل" }).click()
  await expect(panel(page).locator("[data-sheet]")).toBeVisible()
  await expect(panel(page).getByText(/غير جاهزين بعد/)).toBeVisible()
})

test("a solution stays blurred until it is asked for", async ({ page }) => {
  await openBook(page, "/book/TEST_SE1/3")
  await spot(page, "السؤال 1").click()
  const solution = panel(page).locator("[data-solution]")
  await expect(solution).toHaveCSS("filter", "blur(9px)")
  await expect(solution).toHaveAttribute("aria-hidden", "true")
  // The page and its panel pass under the floating tab bar, not over it.
  if (test.info().project.name === "phone") {
    const covered = await page
      .getByRole("navigation", { name: "التنقّل" })
      .getByRole("link")
      .evaluateAll(
        (links) =>
          links.filter((link) => {
            const { x, y, width, height } = link.getBoundingClientRect()
            const top = document.elementFromPoint(x + width / 2, y + height / 2)
            return !link.contains(top)
          }).length,
      )
    expect(covered).toBe(0)
  }
  await picture(page, "solution-blurred")
  await panel(page).getByRole("button", { name: "إظهار الحل" }).click()
  await expect(solution).toHaveCSS("filter", "none")
  await expect(solution).toHaveAttribute("aria-hidden", "false")
  await expect(solution).toContainText("حلّ المنصة")
  await expect(solution).toContainText("ما في جواب موثّق من دليل المعلّم")
  await picture(page, "solution-shown")

  // Two hints at most, each when asked for (D96).
  const hints = panel(page).locator("[data-hint]")
  await expect(hints).toHaveCount(0)
  await panel(page)
    .getByRole("button", { name: "التلميح", exact: true })
    .click()
  await expect(hints).toHaveCount(1)
  await panel(page)
    .getByRole("button", { name: "التلميح الثاني والأخير" })
    .click()
  await expect(hints).toHaveCount(2)
  await expect(page.getByText("تلميح لا يظهر")).toHaveCount(0)

  // Another question starts blurred again, with the guide's answer first.
  await spot(page, "السؤال 2").click()
  await expect(solution).toHaveCSS("filter", "blur(9px)")
  await expect(solution.locator("h3")).toHaveText([
    "جواب دليل المعلّم",
    "شرح المنصة",
  ])
})

test("figure parts: what is printed, and a meaning only when there is one", async ({
  page,
}) => {
  await openBook(page, "/book/TEST_SE1/2")
  await spot(page, "المحور x").click()
  await expect(panel(page)).toContainText("شو هاي؟")
  await expect(panel(page)).toContainText("لم يُجهَّز شرح هذا الجزء بعد.")
  await picture(page, "part")
  await panel(page).getByRole("button", { name: "النقطة" }).click()
  await expect(spot(page, "النقطة P")).toHaveAttribute("aria-expanded", "true")

  await page.goto("/book/TEST_SE1/3")
  await spot(page, "المستقيم").click()
  await expect(panel(page)).toContainText("خط مستقيم في رسمة تجريبية.")
  await expect(panel(page)).not.toContainText("لم يُجهَّز")
})

test("zoom: the page grows and scrolls, the panel stays in view", async ({
  page,
}) => {
  await openBook(page)
  const stage = page.locator("[data-stage]")
  const { width } = await box(stage)
  await page.getByRole("button", { name: "200%" }).click()
  expect((await box(stage)).width).toBeCloseTo(width * 2, 0)
  await spot(page, "مثال 1، السؤال 1").focus()
  await page.keyboard.press("Enter")
  const scroller = page.locator("[data-scroller]")
  for (const left of [0, -10_000]) {
    await scroller.evaluate((node, x) => node.scrollTo({ left: x }), left)
    const opened = await box(panel(page))
    const view = await box(scroller)
    expect(opened.x).toBeGreaterThanOrEqual(view.x)
    expect(opened.x + opened.width).toBeLessThanOrEqual(view.x + view.width)
  }
  expect(
    await page.evaluate(
      () => document.documentElement.scrollWidth - window.innerWidth,
    ),
  ).toBeLessThanOrEqual(0)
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

  await page.goto("/subjects")
  await page.route("**/pages/1", (route) => route.abort())
  await page.getByRole("link", { name: "درس تجريبي" }).click()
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
        .evaluate((image: HTMLImageElement) => image.naturalWidth),
    )
    .toBeGreaterThan(0)
})
