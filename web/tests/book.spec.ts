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
      nextInside: at('[data-spot-box$="/pr1.q2"]').top - stage.top,
      next: at('[data-spot-box$="/pr1.q2"]'),
      print: at('[data-spot-box$="/pr1.q1"]'),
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
  await spot(page, "أتدرّب، السؤال a").click()
  await expect(panel(page).locator(".katex").first()).toBeVisible()
  await page.evaluate(() => document.fonts.ready)
  expect(outside).toEqual([])
})

test("spots: in reading order by keyboard, with a ring and 44px", async ({
  page,
}) => {
  await openBook(page)
  // The solved examples open nothing in the page (D253).
  const names = ["أتدرّب، السؤال a", "أتدرّب، السؤال b"]
  await expect(page.locator("[data-spot]")).toHaveCount(names.length)
  expect(await spotNames(page)).toEqual(names)
  for (const name of names) {
    const { width, height } = await box(spot(page, name))
    expect(width).toBeGreaterThanOrEqual(44)
    expect(height).toBeGreaterThanOrEqual(44)
  }

  const video = (name: string) =>
    page.getByRole("button", { name: `فيديو الشرح، ${name}`, exact: true })
  const sheet = (name: string) =>
    page.getByRole("button", { name: `MathLab، ${name}`, exact: true })
  const order = [
    video("مثال 1"),
    sheet("مثال 1"),
    spot(page, names[0]),
    spot(page, names[1]),
    video(names[0]),
    sheet(names[0]),
    video(names[1]),
    sheet(names[1]),
    video("مثال 2"),
    sheet("مثال 2"),
  ]
  await page.getByRole("button", { name: "200%" }).focus()
  for (const [index, one] of order.entries()) {
    await page.keyboard.press("Tab")
    // The scroller itself can take a stop before the first button.
    if (
      index === 0 &&
      !(await one.evaluate((e) => e === document.activeElement))
    )
      await page.keyboard.press("Tab")
    await expect(one).toBeFocused()
    await expect(one).toHaveCSS("outline", "3px solid rgb(15, 87, 184)")
  }
  await spot(page, names[1]).focus()
  await page.keyboard.press("Enter")
  await expect(panel(page)).toHaveAttribute("data-panel", "practice")
  await page.keyboard.press("Escape")
  await expect(panel(page)).toHaveCount(0)
  await expect(spot(page, names[1])).toBeFocused()
})

for (const [number, examples, questions] of [
  [1, 2, 2],
  [2, 1, 1],
  [3, 0, 2],
  [4, 0, 23],
  [5, 2, 1],
])
  test(`page ${number}: two buttons for each, clear of print and of each other`, async ({
    page,
  }) => {
    await openBook(page, `/book/TEST_SE1/${number}`)
    await expect(page.locator("[data-pair]")).toHaveCount(examples + questions)
    await expect(page.locator("[data-pair][data-kind=example]")).toHaveCount(
      examples,
    )
    for (const zoom of ["100%", "150%"]) {
      await page.getByRole("button", { name: zoom }).click()
      const found = await page.evaluate(() => {
        const rects = (query: string) =>
          [...document.querySelectorAll(query)].map((one) =>
            one.getBoundingClientRect(),
          )
        const meet = (a: DOMRect, b: DOMRect) =>
          Math.min(a.right, b.right) - Math.max(a.left, b.left) > 0.5 &&
          Math.min(a.bottom, b.bottom) - Math.max(a.top, b.top) > 0.5
        const buttons = rects("[data-open]")
        const stage = rects("[data-stage]")[0]
        return {
          buttons: buttons.length,
          small: buttons.filter((one) => one.width < 44 || one.height < 44)
            .length,
          overlapping: buttons.filter((one, at) =>
            buttons.some((other, index) => index !== at && meet(one, other)),
          ).length,
          outside: buttons.filter(
            (one) => one.left < stage.left || one.right > stage.right,
          ).length,
          onPrint: rects("[data-chip]").filter((chip) =>
            rects("[data-spot-box]").some((print) => meet(chip, print)),
          ).length,
        }
      })
      expect(found).toEqual({
        buttons: 2 * (examples + questions),
        small: 0,
        overlapping: 0,
        outside: 0,
        onPrint: 0,
      })
    }
    await page.getByRole("button", { name: "100%" }).click()
    await picture(page, `buttons-${number}`)
  })

test("beside a note, and in a frame no element records, print stays whole", async ({
  page,
}) => {
  await openBook(page, "/book/TEST_SE1/5")
  await expect(page.locator("[data-pair]")).toHaveCount(3)
  await expect(page.getByRole("img", { name: /^صفحة 15/ })).toBeVisible()
  await page.waitForFunction(() =>
    [...document.images].every((one) => one.complete && one.naturalWidth > 0),
  )
  const found = await page.evaluate(() => {
    const images = [
      ...document.querySelectorAll<HTMLImageElement>("[data-stage] img"),
    ]
    const pieces = images.map((image) => ({
      whole: image.getBoundingClientRect(),
      seen: (image.parentElement as HTMLElement).getBoundingClientRect(),
    }))
    /** Where a point of the page is on the screen. */
    const at = (x: number, y: number) => {
      for (const { whole, seen } of pieces) {
        const left = whole.left + x * whole.width
        const top = whole.top + y * whole.height
        const inside =
          left >= seen.left &&
          left <= seen.right &&
          top >= seen.top - 0.5 &&
          top <= seen.bottom + 0.5
        if (inside) return top
      }
      return Number.NaN
    }
    // The dark pixels of the page under each pair of buttons.
    const canvas = document.createElement("canvas")
    canvas.width = images[0].naturalWidth
    canvas.height = images[0].naturalHeight
    const context = canvas.getContext("2d")
    context?.drawImage(images[0], 0, 0)
    const ink = (chip: DOMRect) =>
      pieces.reduce((sum, { whole, seen }) => {
        const scale = canvas.width / whole.width
        const left = Math.max(chip.left, seen.left)
        const top = Math.max(chip.top, seen.top)
        const width = Math.min(chip.right, seen.right) - left
        const height = Math.min(chip.bottom, seen.bottom) - top
        if (width < 1 || height < 1) return sum
        const { data } = (context as CanvasRenderingContext2D).getImageData(
          (left - whole.left) * scale,
          (top - whole.top) * scale,
          width * scale,
          height * scale,
        )
        return (
          sum + data.filter((value, i) => i % 4 === 0 && value < 200).length
        )
      }, 0)
    const chip = (key: string) =>
      document
        .querySelector(`[data-pair$="/${key}"] [data-chip]`)
        ?.getBoundingClientRect() as DOMRect
    const height = pieces[0].whole.height
    return {
      example: chip("ex1"),
      question: chip("pr1.a"),
      ink: [ink(chip("ex1")), ink(chip("pr1.a"))],
      above: at(0.3, 0.24),
      below: at(0.3, 0.27),
      asked: at(0.2, 0.6),
      frame: at(0.2, 0.6125),
      note: (at(0.8, 0.41) - at(0.8, 0.14)) / height,
    }
  })
  // The example's buttons are right above it, under the paragraph before it.
  expect(found.example.top).toBeGreaterThan(found.above)
  expect(found.example.bottom).toBeLessThan(found.below)
  // The question's are under it and over the frame, on neither.
  expect(found.question.top).toBeGreaterThan(found.asked)
  expect(found.question.bottom).toBeLessThan(found.frame)
  expect(found.ink).toEqual([0, 0])
  // The note is in one piece, as tall as it is printed.
  expect(found.note).toBeCloseTo(0.27, 3)

  // A question under the note still opens its panel under itself.
  await spot(page, "أتحقّق، السؤال a").click()
  await expect(panel(page)).toBeVisible()
})

test("a solved example has its buttons and no solution under it", async ({
  page,
}) => {
  await openBook(page)
  await expect(spot(page, "مثال 1")).toHaveCount(0)
  // Its printed place answers no tap.
  const { x, y, width, height } = await box(page.locator("[data-stage]"))
  await page.mouse.click(x + width / 2, y + height * 0.33)
  await expect(panel(page)).toHaveCount(0)
  await expect(page.locator("[data-step]")).toHaveCount(0)
  await expect(page).toHaveURL("/book/TEST_SE1/1")
})

test("a question opens in its place and pushes the page down", async ({
  page,
}) => {
  await openBook(page, "/book/TEST_SE1/3")
  const first = spot(page, "السؤال 1")
  await expect(first).toBeVisible()
  const closed = await layout(page)

  await first.click()
  await expect(panel(page)).toHaveCount(1)
  await expect(first).toHaveAttribute("aria-expanded", "true")
  const open = await layout(page)
  // Its two buttons stay between it and the panel.
  const gap = open.panel.top - open.print.bottom
  expect(gap).toBeGreaterThanOrEqual(0)
  expect(gap).toBeLessThan(80)
  // Everything below moved by what was put in; nothing is covered.
  const added = open.height - closed.height
  expect(added).toBeGreaterThan(open.panel.bottom - open.panel.top)
  expect(open.nextInside).toBeCloseTo(closed.nextInside + added, 0)
  expect(open.next.top).toBeGreaterThan(open.panel.bottom)

  // Another one: the first closes, and the tapped one is the open one.
  await spot(page, "السؤال 2").click()
  await expect(panel(page)).toHaveAttribute("data-panel", "practice")
  await expect(panel(page)).toHaveCount(1)
  await expect(first).toHaveAttribute("aria-expanded", "false")

  await panel(page).getByRole("button", { name: "إغلاق" }).click()
  await expect(panel(page)).toHaveCount(0)
  const again = await layout(page)
  expect(again.height).toBeCloseTo(closed.height, 0)
  expect(again.nextInside).toBeCloseTo(closed.nextInside, 0)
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
  await expect(panel(page).locator("[data-solution]")).toHaveCount(0)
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
  await expect(solution.locator("h3")).toHaveText(["شرح المنصة"])
  await expect(solution.locator(".katex").first()).toBeVisible()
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
  await expect(solution).toContainText("دليل تجريبي، صفحة 1")

  // D18: the other branches together, from a button under this one.
  const branches = panel(page).locator("[data-branch]")
  await expect(branches).toHaveCount(0)
  await panel(page)
    .getByRole("button", { name: "إظهار حلول كل الفروع" })
    .click()
  await expect(branches).toHaveCount(1)
  await expect(branches).toContainText("السؤال 1")
})

test("a long formula breaks before a sign between terms, or scrolls in its box", async ({
  page,
}) => {
  await openBook(page, "/book/TEST_SE1/3")
  await spot(page, "السؤال 1").click()
  await panel(page).getByRole("button", { name: "إظهار الحل" }).click()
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
  const phone = test.info().project.name === "phone"
  expect(long.length > 1).toBe(phone)
  expect(await lines(3)).toEqual(phone ? ["w", "="] : ["w"])
  const product = formulas.nth(3)
  const hint = page.locator("[data-solution] [data-scroll-hint]")
  await expect(hint).toHaveCount(phone ? 1 : 0)
  if (phone) {
    await expect(hint).toBeVisible()
    await product.focus()
    await page.keyboard.press("ArrowRight")
    await expect
      .poll(() => product.evaluate((one) => one.scrollLeft))
      .toBeGreaterThan(0)
  }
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

  // And in the solution under a question.
  await page.goto("/book/TEST_SE1/3?open=pr1.q1")
  await panel(page).getByRole("button", { name: "إظهار الحل" }).click()
  const solution = await stepBlocks(page, "[data-solution]")
  expect(solution.map(({ reason }) => !!reason)).toEqual([
    true,
    false,
    true,
    true,
  ])
  for (const { inner, outer } of solution) {
    expect(inner).toBeGreaterThanOrEqual(0)
    expect(inner).toBeLessThan(4)
    if (outer !== null) expect(outer).toBeGreaterThanOrEqual(16)
  }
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
  await spot(page, "أتدرّب، السؤال a").focus()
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
