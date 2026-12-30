import { randomUUID } from "node:crypto"
import { expect, type Page, test } from "@playwright/test"

import { subscribe } from "./student"

// The explanation and MathLab over the page, on the made-up book. MathLab is
// tests/sheet-double.tsx here, which shows what the page gives it.
test.skip(!!process.env.API_PROXY_TARGET, "needs the stub's synthetic book")
test.use({
  baseURL: `http://localhost:${Number(process.env.WEB_PORT ?? 4199) + 1}`,
})

const EXAMPLE = "TEST_SE1/p001/ex1"
const LINES = ["ex1.q1.s1", "ex1.q1.s2", "ex1.q1.s3", "ex1.q2.s1", "ex1.q2.s2"]
/** Two seconds for each step in the stub, and 0.6 of them for writing. */
const [STEP, WRITING] = [2000, 1200]

const screen = (page: Page) => page.locator("dialog[data-full-screen]")
const scrubber = (page: Page) =>
  page.getByRole("slider", { name: "موضع الشرح" })
const press = (page: Page, name: string) =>
  screen(page).getByRole("button", { name, exact: true }).click()
const video = (page: Page, name: string) =>
  page.getByRole("button", { name: `فيديو الشرح، ${name}`, exact: true })
const mathLab = (page: Page, name: string) =>
  page.getByRole("button", { name: `MathLab، ${name}`, exact: true })

/**
 * An example with parts has its buttons on each part (D257). The whole of it is
 * opened by its address, without leaving the page.
 */
const whole = (page: Page, what: "video" | "mathlab") =>
  page.evaluate((what) => {
    history.pushState(history.state, "", `?${what}=ex1`)
    dispatchEvent(new PopStateEvent("popstate", { state: history.state }))
  }, what)

const given = async (page: Page) => {
  const shown = page.locator("[data-double]")
  await expect(shown).toBeVisible()
  return JSON.parse((await shown.getAttribute("data-double")) ?? "")
}

async function openBook(page: Page, path = "/book/TEST_SE1/1") {
  await page.goto("/signup")
  await page.getByLabel("اسمك").fill("أحمد")
  await page.getByRole("radio", { name: "الثاني عشر" }).check()
  await page
    .getByLabel("اسم المستخدم")
    .fill(`m_${randomUUID().replaceAll("-", "").slice(0, 12)}`)
  await page.getByLabel("كلمة المرور", { exact: true }).fill("sunflower")
  await page.getByRole("button", { name: "أنشئ الحساب" }).click()
  await expect(page).toHaveURL("/")
  await subscribe(page)
  await page.goto(path)
}

/** Asks the API itself, as this student. */
const api = (page: Page, path: string, body?: unknown) =>
  page.evaluate(
    async ([to, sent]) => {
      const csrf = document.cookie.match(/csrf_token=([^;]+)/)?.[1] ?? ""
      const response = await fetch(`/api/v1/practice/${to}`, {
        method: sent ? "PUT" : "GET",
        headers: {
          "X-CSRF-Token": csrf,
          "Idempotency-Key": crypto.randomUUID(),
        },
        body: sent,
      })
      return { status: response.status, body: await response.json() }
    },
    [path, body ? JSON.stringify(body) : undefined] as const,
  )
const stored = async (page: Page, kind: string, id = EXAMPLE) =>
  (await api(page, `${kind}?activity=${encodeURIComponent(id)}`)).body

/** Puts the explanation, stopped, at a moment of it. */
async function pauseAt(page: Page, at: number) {
  await expect(scrubber(page)).toBeVisible()
  const stop = screen(page).getByRole("button", { name: "إيقاف", exact: true })
  if (await stop.isVisible()) await stop.click()
  await scrubber(page).fill(String(at))
  await expect(scrubber(page)).toHaveValue(String(at))
}

async function picture(page: Page, name: string) {
  await page.evaluate(() => document.fonts.ready)
  await page.screenshot({
    path: `.screenshots/book-${name}-${test.info().project.name}.png`,
  })
}

test("sheets of the same minute are told apart, the oldest first", async ({
  page,
}) => {
  await openBook(page)
  const times = ["14:05:41", "14:05:09", "13:20:00"]
  await page.route("**/practice/sheet/archived?*", (route) =>
    route.fulfill({
      json: {
        activity_id: EXAMPLE,
        archived_sheets: times.map((time) => ({
          id: randomUUID(),
          saved_at: `2026-12-29T${time}+03:00`,
          archived_at: `2026-12-29T${time}+03:00`,
          restored_at: null,
        })),
      },
    }),
  )
  await whole(page, "mathlab")
  await page.getByLabel("double").fill("عمل")
  await expect(page.locator("[data-double]")).toHaveAttribute(
    "data-save",
    "saved",
  )
  await press(page, "إغلاق")
  await page.reload()
  await whole(page, "mathlab")
  await press(page, "كل أوراقي السابقة")
  await expect(
    screen(page)
      .getByRole("list", { name: "كل أوراقي السابقة" })
      .getByRole("button"),
  ).toHaveText([
    "ورقة 29 كانون الأول، 14:05 (2)",
    "ورقة 29 كانون الأول، 14:05 (1)",
    "ورقة 29 كانون الأول، 13:20",
  ])
  await picture(page, "sheets-one-minute")
})

test("the video fills the screen, plays, stops, and closes in place", async ({
  page,
}) => {
  await openBook(page)
  await video(page, "مثال 2").scrollIntoViewIfNeeded()
  await page.evaluate(() => window.scrollBy(0, 40))
  const before = await page.evaluate(() => window.scrollY)
  await video(page, "مثال 2").click()
  await expect(screen(page)).toHaveAttribute("data-full-screen", "video")
  const { width, height } = page.viewportSize() ?? { width: 0, height: 0 }
  expect(await screen(page).boundingBox()).toEqual({
    x: 0,
    y: 0,
    width,
    height,
  })
  await expect(screen(page).getByText(/^سبورة تجريبية/)).toBeVisible()
  await expect(screen(page).locator("[data-question]")).toContainText("أحسب")
  await expect(screen(page).locator("[data-watermark]")).toBeAttached()

  // It plays by itself, writes the first line, and stops when asked.
  const first = screen(page).locator('[data-step="1"]')
  await expect(first).toHaveAttribute("data-written", "true")
  await expect(
    screen(page).getByRole("button", { name: "بدي أكمّل لحالي" }),
  ).toHaveCount(0)
  await press(page, "إيقاف")
  const at = await scrubber(page).inputValue()
  await page.waitForTimeout(300)
  await expect(scrubber(page)).toHaveValue(at)
  await picture(page, "player-paused")

  // From there to the end: the page after's step, then the result.
  await press(page, "متابعة")
  await expect(screen(page).locator("[data-step]")).toHaveCount(2)
  await expect(screen(page).locator("[data-result]")).toBeVisible()
  await expect(
    screen(page).getByRole("button", { name: "من الأول" }),
  ).toBeVisible()
  await picture(page, "player-end")

  await press(page, "إغلاق")
  await expect(screen(page)).toHaveCount(0)
  await expect(page).toHaveURL("/book/TEST_SE1/1")
  expect(await page.evaluate(() => window.scrollY)).toBe(before)
  await expect(video(page, "مثال 2")).toBeFocused()

  // The phone's back button and Escape close it too.
  await video(page, "مثال 2").click()
  await expect(screen(page)).toBeVisible()
  await page.goBack()
  await expect(screen(page)).toHaveCount(0)
  await video(page, "مثال 2").click()
  await expect(screen(page)).toBeVisible()
  await page.keyboard.press("Escape")
  await expect(screen(page)).toHaveCount(0)
  expect(await page.evaluate(() => window.scrollY)).toBe(before)
})

test("one video for the whole example, with marks and the question", async ({
  page,
}) => {
  await openBook(page)
  await whole(page, "video")
  await expect(screen(page).locator("[data-mark]")).toHaveCount(4)
  const question = screen(page).locator("[data-question]")
  await pauseAt(page, 2 * STEP + WRITING)
  await expect(question).toContainText("السؤال 1")
  await expect(screen(page).locator("[data-step]")).toHaveCount(3)
  await expect(screen(page).locator("[data-result]")).toHaveCount(1)
  await pauseAt(page, 5 * STEP)
  await expect(question).toContainText("السؤال 2")
  await expect(screen(page).locator("[data-result]")).toHaveCount(2)
  // A broken formula and an unsure reading show the book's own print.
  const steps = screen(page).locator("[data-step]")
  await expect(
    steps.nth(3).locator("[data-math-error] img").last(),
  ).toBeVisible()
  await expect(steps.nth(4).locator("[data-unsettled]")).toBeVisible()
  await expect(screen(page).locator(".katex-error")).toHaveCount(0)

  // «راجع خطوة» plays that step again, and stops at its end.
  await press(page, "راجع خطوة")
  await press(page, "الخطوة 2")
  await expect(scrubber(page)).toHaveValue(String(2 * STEP))
  await expect(
    screen(page).getByRole("button", { name: "بدي أكمّل لحالي" }),
  ).toBeVisible()
})

test("it goes on from the place that was saved", async ({ page }) => {
  await openBook(page)
  await whole(page, "video")
  await pauseAt(page, 5000)
  await expect
    .poll(async () => (await stored(page, "explanation-position")).position_ms)
    .toBe(5000)
  await page.reload()
  await expect(scrubber(page)).toHaveValue("5000")
  await expect(screen(page).locator("[data-step]")).toHaveCount(3)
  await expect(
    screen(page).getByRole("button", { name: "متابعة" }),
  ).toBeVisible()

  // Another device went further: this one is told, and does not overwrite it.
  const now = await stored(page, "explanation-position")
  const further = { ...now, position_ms: 9000, client_sequence: 900 }
  expect((await api(page, "explanation-position", further)).status).toBe(200)
  await scrubber(page).fill("1000")
  await expect(
    screen(page).getByText(/^تابعت هذا الشرح من مكان ثانٍ/),
  ).toBeVisible()
  expect((await stored(page, "explanation-position")).position_ms).toBe(9000)
  await press(page, "كمّل من آخر موضع")
  await expect(scrubber(page)).toHaveValue("9000")
  await scrubber(page).fill("7000")
  await expect
    .poll(async () => (await stored(page, "explanation-position")).position_ms)
    .toBe(7000)
})

test("an explanation that changed since says so and begins again", async ({
  page,
}) => {
  await openBook(page)
  await whole(page, "video")
  await pauseAt(page, 5000)
  await expect
    .poll(async () => (await stored(page, "explanation-position")).position_ms)
    .toBe(5000)
  const changed = screen(page).getByText(
    "تغيّر هذا الشرح من آخر مرة، فبدأ من أوله.",
  )
  await expect(changed).toHaveCount(0)

  // Its page was loaded again with other content, so its version went up.
  await page.route("**/library/explanation?**", async (route) => {
    const answer = await route.fetch()
    await route.fulfill({ json: { ...(await answer.json()), version: 2 } })
  })
  await page.reload()
  await expect(changed).toBeVisible()
  await expect(
    screen(page).getByRole("button", { name: "إيقاف", exact: true }),
  ).toBeVisible()
  await expect
    .poll(async () => Number(await scrubber(page).inputValue()))
    .toBeLessThan(4000)
  await picture(page, "player-changed")

  // The place in the new version is a new one, and it is said only once.
  await pauseAt(page, 3000)
  await expect
    .poll(() => stored(page, "explanation-position"))
    .toMatchObject({ explanation_version: 2, position_ms: 3000 })
  await page.reload()
  await expect(scrubber(page)).toHaveValue("3000")
  await expect(changed).toHaveCount(0)
})

for (const [name, at, lines] of [
  ["before the first line is written", WRITING - 100, 0],
  ["half way, with a line half written", 2 * STEP + WRITING - 100, 2],
  ["at the end", 5 * STEP, 5],
] as const)
  test(`going on alone ${name}`, async ({ page }) => {
    await openBook(page)
    await whole(page, "video")
    await pauseAt(page, at)
    const written = screen(page).locator('[data-step][data-written="true"]')
    await expect(written).toHaveCount(lines)
    await press(page, "بدي أكمّل لحالي")

    await expect(screen(page)).toHaveAttribute("data-full-screen", "sheet")
    await expect(scrubber(page)).toBeHidden()
    const props = await given(page)
    expect(props.activityId).toBe(EXAMPLE)
    expect(props.prefill.map(({ id }: { id: string }) => id)).toEqual(
      LINES.slice(0, lines).map((key) => `TEST_SE1/p001/${key}`),
    )
    if (lines) {
      const [first] = props.prefill
      expect(first).toMatchObject({ text: "$a=2+3$", reason: "المعطى" })
    }
    expect(props.question).toBe(
      "أحسب قيمة كل مما يأتي:\nالسؤال 1: $a=2+3$\nالسؤال 2: $b=4\\times 2$",
    )
    expect(props.draft).toBeNull()
    expect(props.saveState).toBe("idle")

    // Back to the video: the same moment, still stopped.
    await press(page, "ارجع للفيديو")
    await expect(screen(page)).toHaveAttribute("data-full-screen", "video")
    await expect(scrubber(page)).toHaveValue(String(at))
    await expect(written).toHaveCount(lines)
  })

test("the sheet saves, says so, and comes back with its lines", async ({
  page,
}) => {
  await openBook(page)
  await whole(page, "video")
  await pauseAt(page, 2 * STEP)
  await press(page, "بدي أكمّل لحالي")
  const shown = page.locator("[data-double]")
  await page.getByLabel("double").fill("أول")
  await expect(shown).toHaveAttribute("data-save", "saved")
  await page.getByLabel("double").fill("أول\nثاني")
  await expect
    .poll(async () => (await stored(page, "sheet")).typed)
    .toEqual(["أول", "ثاني"])
  const sheet = await stored(page, "sheet")
  expect(sheet.revision).toBe(2)
  expect(sheet.started_from).toEqual({
    explanation_version: 1,
    position_ms: 2 * STEP,
    step_index: 3,
  })

  // A save that does not arrive is never called saved, and is sent again.
  await page.route("**/practice/sheet", (route) => route.abort())
  await page.getByLabel("double").fill("ثالث")
  await expect(shown).toHaveAttribute("data-save", "failed")
  await page.unroute("**/practice/sheet")
  await expect(shown).toHaveAttribute("data-save", "saved", { timeout: 9000 })
  expect((await stored(page, "sheet")).typed).toEqual(["ثالث"])

  // From the page: the same work, under the lines it was written under.
  await press(page, "إغلاق")
  await whole(page, "mathlab")
  const again = await given(page)
  expect(again.draft).toMatchObject({ revision: 3, typed: ["ثالث"] })
  expect(again.prefill).toHaveLength(2)
})

test("MathLab from the page is a clean sheet", async ({ page }) => {
  await openBook(page)
  await whole(page, "mathlab")
  await expect(screen(page)).toHaveAttribute("data-full-screen", "sheet")
  const props = await given(page)
  expect(props).toMatchObject({ activityId: EXAMPLE, prefill: [], draft: null })
  expect(props.question).toBe(
    "أحسب قيمة كل مما يأتي:\nالسؤال 1: $a=2+3$\nالسؤال 2: $b=4\\times 2$",
  )
  await expect(
    screen(page).getByRole("button", { name: "ارجع للفيديو" }),
  ).toHaveCount(0)
  await press(page, "إغلاق")
  await expect(mathLab(page, "مثال 1، الفرع 1")).toBeFocused()

  // On the page after, the same example is the same sheet.
  await page.goto("/book/TEST_SE1/2")
  await mathLab(page, "مثال 2").click()
  expect((await given(page)).activityId).toBe("TEST_SE1/p001/ex2")
  await press(page, "إغلاق")
  // The drawing of a question comes with it.
  await mathLab(page, "أتدرّب").click()
  await expect(screen(page).locator("[data-figures] img")).toBeVisible()
})

test("a question with no explanation says so and offers the sheet", async ({
  page,
}) => {
  await openBook(page)
  await video(page, "أتدرّب، الفرع a").click()
  await expect(
    screen(page).getByText("لم يُجهَّز شرح هذا السؤال بعد."),
  ).toBeVisible()
  await expect(scrubber(page)).toHaveCount(0)
  await picture(page, "not-prepared")
  await press(page, "حلّ لحالك")
  const props = await given(page)
  expect(props).toMatchObject({ prefill: [], draft: null })
  expect(props.question).toBe("أحسب:\n$c=7-1$")
})

test("two copies of a sheet: the student chooses, and both are kept", async ({
  page,
}) => {
  await openBook(page)
  await whole(page, "mathlab")
  const field = page.getByLabel("double")
  await field.fill("كتابتي")
  const shown = page.locator("[data-double]")
  await expect(shown).toHaveAttribute("data-save", "saved")
  const elsewhere = async (typed: string) => {
    const { revision } = await stored(page, "sheet")
    const answer = await api(page, "sheet", {
      activity_id: EXAMPLE,
      base_revision: revision,
      started_from: null,
      strokes: [],
      typed: [typed],
    })
    expect(answer.status).toBe(200)
  }

  await elsewhere("من جهاز ثانٍ")
  await field.fill("كتابتي وزيادة")
  const notice = page.locator("[data-conflict]")
  await expect(notice).toBeVisible()
  await expect(shown).toHaveAttribute("data-save", "failed")
  await expect(field).toHaveValue("كتابتي وزيادة")
  // Nothing goes over the other copy while the student has not chosen.
  await field.fill("كتابتي وزيادة ثانية")
  await page.waitForTimeout(300)
  expect((await stored(page, "sheet")).typed).toEqual(["من جهاز ثانٍ"])
  await picture(page, "sheet-conflict")
  await press(page, "كمّل على كتابتي هون")
  await expect(notice).toHaveCount(0)
  await expect(shown).toHaveAttribute("data-save", "saved")
  expect((await stored(page, "sheet")).typed).toEqual(["كتابتي وزيادة ثانية"])

  await elsewhere("مرة ثانية")
  await field.fill("آخر شي")
  await expect(notice).toBeVisible()
  await press(page, "افتح النسخة الثانية")
  await expect(field).toHaveValue("مرة ثانية")
  await expect(notice).toHaveCount(0)
  // The first of the two copies was put away, and can be opened.
  await press(page, "ارجع لحلّي السابق")
  await expect(field).toHaveValue("من جهاز ثانٍ")
})

test("«حلّ لحالك» is a clean sheet, and the last work comes back", async ({
  page,
}) => {
  await openBook(page)
  await whole(page, "video")
  await pauseAt(page, 5 * STEP)
  await press(page, "بدي أكمّل لحالي")
  await page.getByLabel("double").fill("حل قديم")
  await expect(page.locator("[data-double]")).toHaveAttribute(
    "data-save",
    "saved",
  )
  await press(page, "ارجع للفيديو")
  await press(page, "حلّ لحالك")
  expect(await given(page)).toMatchObject({ prefill: [], draft: null })
  await expect(screen(page).getByText(/حلّك السابق محفوظ/)).toBeVisible()
  await page.getByLabel("double").fill("حل جديد")
  await expect
    .poll(async () => (await stored(page, "sheet")).typed)
    .toEqual(["حل جديد"])
  expect((await stored(page, "sheet")).started_from).toBeNull()
  await press(page, "ارجع لحلّي السابق")
  const back = await given(page)
  expect(back.draft.typed).toEqual(["حل قديم"])
  expect(back.prefill).toHaveLength(5)

  // Closed and opened again: the other one is still there to go back to, in
  // both directions, each with the lines it was written under.
  for (const [typed, lines] of [
    ["حل جديد", 0],
    ["حل قديم", 5],
  ] as const) {
    await page.goto("/book/TEST_SE1/1?mathlab=ex1")
    await given(page)
    await press(page, "ارجع لحلّي السابق")
    const other = await given(page)
    expect(other.draft.typed).toEqual([typed])
    expect(other.prefill).toHaveLength(lines)
  }
})

test("another sheet is never written over, however slow the server is", async ({
  page,
}) => {
  await openBook(page)
  await mathLab(page, "أتدرّب، الفرع a").click()
  await page.getByLabel("double").fill("حل قديم")
  const shown = page.locator("[data-double]")
  await expect(shown).toHaveAttribute("data-save", "saved")
  await press(page, "إغلاق")
  await video(page, "أتدرّب، الفرع a").click()
  await press(page, "حلّ لحالك")
  await expect(screen(page).getByText(/^ورقة جديدة/)).toBeVisible()
  await page.getByLabel("double").fill("حل جديد")

  let answer = () => {}
  const waiting = new Promise<void>((resolve) => {
    answer = resolve
  })
  await page.route("**/practice/sheet/restore", async (route) => {
    await waiting
    await route.continue()
  })
  await press(page, "ارجع لحلّي السابق")
  // Neither sheet is there to read or write on until the right one has come.
  await expect(shown).toHaveCount(0)
  await expect(screen(page).getByText("جارٍ التحميل…")).toBeVisible()
  await page.waitForTimeout(300)
  await expect(shown).toHaveCount(0)
  answer()
  expect((await given(page)).draft.typed).toEqual(["حل قديم"])
  await page.unroute("**/practice/sheet/restore")

  // It did not work: the sheet that was there is back, with what was on it.
  await page.route("**/practice/sheet/restore", (route) => route.abort())
  await press(page, "ارجع لحلّي السابق")
  await expect(screen(page).getByRole("alert")).toHaveText(/لم يصل الطلب/)
  expect((await given(page)).draft.typed).toEqual(["حل قديم"])
  await page.unroute("**/practice/sheet/restore")
  await press(page, "ارجع لحلّي السابق")
  await expect(page.getByLabel("double")).toHaveValue("حل جديد")
})

test("every sheet put away can be opened, not the last one alone", async ({
  page,
}) => {
  await openBook(page)
  const field = page.getByLabel("double")
  const shown = page.locator("[data-double]")
  const all = screen(page).getByRole("button", { name: "كل أوراقي السابقة" })
  const sheets = screen(page)
    .getByRole("list", { name: "كل أوراقي السابقة" })
    .getByRole("button")
  for (const [index, work] of ["أولى", "ثانية", "ثالثة"].entries()) {
    await video(page, "أتدرّب، الفرع a").click()
    await press(page, "حلّ لحالك")
    // With one sheet put away there is nothing to choose among.
    if (index === 1) await expect(all).toHaveCount(0)
    await field.fill(work)
    await expect(shown).toHaveAttribute("data-save", "saved")
    await press(page, "إغلاق")
  }

  await mathLab(page, "أتدرّب، الفرع a").click()
  await expect(field).toHaveValue("ثالثة")
  await expect(all).toHaveAttribute("aria-expanded", "false")
  await all.click()
  await expect(sheets).toHaveCount(2)
  // Of one minute here, or of two when the clock turned between them.
  await expect(sheets.first()).toHaveText(
    /^ورقة \d+ .+، \d{2}:\d{2}( \(\d\))?$/,
  )
  expect(new Set(await sheets.allTextContents()).size).toBe(2)
  await picture(page, "sheets-put-away")

  // The oldest, which nothing could bring back before.
  await sheets.nth(1).click()
  await expect(field).toHaveValue("أولى")
  // The one that was open is among them now, and none is lost.
  await all.click()
  await expect(sheets).toHaveCount(2)
  await sheets.first().click()
  await expect(field).toHaveValue("ثالثة")
  await all.click()
  await sheets.nth(1).click()
  await expect(field).toHaveValue("ثانية")

  // The choice lasts after closing.
  await press(page, "إغلاق")
  await mathLab(page, "أتدرّب، الفرع a").click()
  await expect(field).toHaveValue("ثانية")
})

test("a refused save keeps the writing and leaves a way out", async ({
  page,
}) => {
  await openBook(page, "/book/TEST_SE1/1?mathlab=ex1")
  const shown = page.locator("[data-double]")
  const field = page.getByLabel("double")
  const refused = page.locator("[data-refused]")
  await field.fill("محفوظ")
  await expect(shown).toHaveAttribute("data-save", "saved")

  // Not about the work: it stops, says so, and is tried again when asked.
  let asked = 0
  await page.route("**/practice/sheet", (route) => {
    asked += 1
    return route.fulfill({ status: 403, json: {} })
  })
  await field.fill("محفوظ وزيادة")
  await expect(refused).toContainText("ما قدرنا نحفظ آخر تعديل")
  await expect(shown).toHaveAttribute("data-save", "failed")
  await expect(field).toHaveValue("محفوظ وزيادة")
  await picture(page, "sheet-refused")
  expect(asked).toBe(1)
  await press(page, "حاول مرة ثانية")
  await expect.poll(() => asked).toBe(2)
  await expect(refused).toBeVisible()
  // Closing and opening the sheet does not lose it.
  await press(page, "إغلاق")
  await whole(page, "mathlab")
  await expect(field).toHaveValue("محفوظ وزيادة")
  await page.unroute("**/practice/sheet")
  await press(page, "حاول مرة ثانية")
  await expect(refused).toHaveCount(0)
  await expect(shown).toHaveAttribute("data-save", "saved")
  expect((await stored(page, "sheet")).typed).toEqual(["محفوظ وزيادة"])

  // Too much: what happened, no endless retry, and the sheet stays open so
  // that something can be taken off it. Then it saves by itself.
  for (const [body, status, said] of [
    [{ code: "sheet_too_large" }, 413, "الورقة صارت أكبر"],
    [{ detail: [] }, 422, "ما قدرنا نحفظه"],
  ] as const) {
    asked = 0
    await page.route("**/practice/sheet", (route) => {
      asked += 1
      return route.fulfill({ status, json: body })
    })
    await field.fill(`كثير ${status}`)
    await expect(refused).toContainText(said)
    await expect(shown).toHaveAttribute("data-save", "idle")
    await expect(
      refused.getByRole("button", { name: "حاول مرة ثانية" }),
    ).toHaveCount(0)
    await page.waitForTimeout(300)
    expect(asked).toBe(1)
    await page.unroute("**/practice/sheet")
    await field.fill(`أقل ${status}`)
    await expect(refused).toHaveCount(0)
    await expect(shown).toHaveAttribute("data-save", "saved")
  }
  await field.fill("س".repeat(1001))
  await expect(refused).toContainText("في سطر مكتوب بالكيبورد أطول")
  await picture(page, "sheet-too-much")
  await field.fill("س".repeat(1000))
  await expect(shown).toHaveAttribute("data-save", "saved")
})

test("a lost connection stops the board and says so", async ({ page }) => {
  await openBook(page)
  await page.route("**/library/explanation?**", (route) => route.abort())
  await whole(page, "video")
  await expect(screen(page).getByText("لم يُفتح الشرح")).toBeVisible({
    timeout: 9000,
  })
  await page.unroute("**/library/explanation?**")
  await press(page, "حاول مرة ثانية")
  await expect(scrubber(page)).toBeVisible()

  await page.route("**/practice/explanation-position", (route) => route.abort())
  await pauseAt(page, 3000)
  await expect(screen(page).getByText(/^لم يُحفظ موضعك/)).toBeVisible()
  await page.unroute("**/practice/explanation-position")
  await expect(screen(page).getByText(/^لم يُحفظ موضعك/)).toHaveCount(0, {
    timeout: 9000,
  })
  expect((await stored(page, "explanation-position")).position_ms).toBe(3000)
})
