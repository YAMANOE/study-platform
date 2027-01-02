import { randomUUID } from "node:crypto"
import { expect, type Page, test } from "@playwright/test"
import {
  practice as api,
  expectPlayer,
  leave,
  positionOf,
  screen,
  stopAt,
} from "./explain"

import { makeAccount, subscribe } from "./student"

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
  await makeAccount(page, `m_${randomUUID().replaceAll("-", "").slice(0, 12)}`)
  await expect(page).toHaveURL("/")
  await subscribe(page)
  await page.goto(path)
}

const stored = async (page: Page, kind: string, id = EXAMPLE) =>
  (await api(page, `${kind}?activity=${encodeURIComponent(id)}`)).body

/** Puts the explanation of the whole example, stopped, at a moment of it. */
const pauseAt = (page: Page, at: number) => stopAt(page, EXAMPLE, at)

/** «أوراقك السابقة»: the sheets put away, the last one first. */
const sheets = (page: Page) =>
  screen(page).getByRole("list", { name: "أوراقك السابقة" }).getByRole("button")
const takeOld = (page: Page, nth = 0) => sheets(page).nth(nth).click()
/** The blue key over the stopped picture. */
const alone = (page: Page) =>
  screen(page).getByRole("button", { name: /^كمّل الحل بنفسي/ })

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
  await leave(page)
  await page.reload()
  await whole(page, "mathlab")
  await expect(sheets(page)).toHaveText([
    "ورقة 29 كانون الأول، 14:05 (2)",
    "ورقة 29 كانون الأول، 14:05 (1)",
    "ورقة 29 كانون الأول، 13:20",
  ])
})

for (const [name, at, lines, step] of [
  ["before the first line is written", WRITING - 100, 0, 1],
  ["half way, with a line half written", 2 * STEP + WRITING - 100, 2, 3],
  ["at the end", 5 * STEP, 5, 5],
] as const)
  test(`going on alone ${name}`, async ({ page }) => {
    await openBook(page)
    await whole(page, "video")
    await pauseAt(page, at)
    const written = screen(page).locator('[data-step][data-written="true"]')
    await expect(written).toHaveCount(lines)
    if (at === 5 * STEP) {
      // Seen to its end, there is nothing to go on from but a clean sheet.
      await press(page, "حلّ لحالك")
      const props = await given(page)
      expect(props).toMatchObject({ prefill: [], draft: null })
      expect(props.stopped).toBeUndefined()
      await press(page, "فيديو الشرح")
      await expectPlayer(page, "done")
      return
    }
    await expect(alone(page)).toContainText(`من الخطوة ${step}`)
    await alone(page).click()

    await expect(screen(page)).toHaveAttribute("data-full-screen", "sheet")
    await expect(screen(page).locator("[data-board]")).toBeHidden()
    const props = await given(page)
    expect(props.activityId).toBe(EXAMPLE)
    expect(props.prefill.map(({ id }: { id: string }) => id)).toEqual(
      LINES.slice(0, lines).map((key) => `TEST_SE1/p001/${key}`),
    )
    // The very step he stopped at, of all of them.
    expect(props.stopped).toEqual({ step, of: 5 })
    if (lines) {
      const [first] = props.prefill
      expect(first).toMatchObject({ text: "$a=2+3$", reason: "المعطى" })
    }
    expect(props.question).toBe(
      "أحسب قيمة كل مما يأتي:\nالسؤال 1: $a=2+3$\nالسؤال 2: $b=4\\times 2$",
    )
    expect(props.draft).toBeNull()
    expect(props.saveState).toBe("idle")

    // «ارجع إلى الشرح»: on from the very moment it was left at.
    await press(page, "ارجع إلى الشرح")
    await expect(screen(page)).toHaveAttribute("data-full-screen", "video")
    await expectPlayer(page, "playing")
    await press(page, "أوقف")
    expect(await positionOf(page)).toBeGreaterThanOrEqual(at)
    expect(await positionOf(page)).toBeLessThan(at + 2500)
  })

test("the sheet saves, says so, and comes back with its lines", async ({
  page,
}) => {
  await openBook(page)
  await whole(page, "video")
  await pauseAt(page, 2 * STEP)
  await alone(page).click()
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
  await leave(page)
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
  // The explanation takes its place, and one step back still closes both.
  await press(page, "فيديو الشرح")
  await expect(page).toHaveURL("/book/TEST_SE1/1?video=ex1")
  await expectPlayer(page, "playing")
  await press(page, "أوقف")
  await leave(page)
  await expect(page).toHaveURL("/book/TEST_SE1/1")
  await expect(video(page, "مثال 1، الفرع 1")).toBeFocused()

  // Closed by the phone's back button instead, it does not play by itself next time.
  await whole(page, "mathlab")
  await press(page, "فيديو الشرح")
  await expectPlayer(page, "playing")
  await page.goBack()
  await expect(screen(page)).toHaveCount(0)
  await whole(page, "video")
  await expectPlayer(page, "paused")
  await leave(page)

  // On the page after, the same example is the same sheet.
  await page.goto("/book/TEST_SE1/2")
  await page
    .getByRole("button", { name: "حلّ لحالك على MathLab، مثال 2" })
    .click()
  expect((await given(page)).activityId).toBe("TEST_SE1/p001/ex2")
  await leave(page)
  // The drawing of a question comes with it.
  await mathLab(page, "أتدرّب").click()
  await expect(
    screen(page).locator("[data-question] .ml-drawings img"),
  ).toBeVisible()
})

test("a question with no explanation offers a clean sheet", async ({
  page,
}) => {
  await openBook(page)
  await video(page, "أتدرّب، الفرع a").click()
  await expectPlayer(page, "none")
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
  await takeOld(page)
  await expect(field).toHaveValue("من جهاز ثانٍ")
})

test("«حلّ لحالك» is a clean sheet, and the last work comes back", async ({
  page,
}) => {
  await openBook(page)
  await whole(page, "video")
  await pauseAt(page, 5 * STEP - 500)
  await alone(page).click()
  await page.getByLabel("double").fill("حل قديم")
  await expect(page.locator("[data-double]")).toHaveAttribute(
    "data-save",
    "saved",
  )
  await press(page, "ارجع إلى الشرح")
  await expectPlayer(page, "done")
  await press(page, "حلّ لحالك")
  expect(await given(page)).toMatchObject({ prefill: [], draft: null })
  await expect(screen(page).getByText(/حلّك السابق محفوظ/)).toBeVisible()
  await page.getByLabel("double").fill("حل جديد")
  await expect
    .poll(async () => (await stored(page, "sheet")).typed)
    .toEqual(["حل جديد"])
  expect((await stored(page, "sheet")).started_from).toBeNull()
  await takeOld(page)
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
    await takeOld(page)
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
  await leave(page)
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
  await takeOld(page)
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
  await takeOld(page)
  await expect(screen(page).getByRole("alert")).toHaveText(/لم يصل الطلب/)
  expect((await given(page)).draft.typed).toEqual(["حل قديم"])
  await page.unroute("**/practice/sheet/restore")
  await takeOld(page)
  await expect(page.getByLabel("double")).toHaveValue("حل جديد")
})

test("every sheet put away can be opened, not the last one alone", async ({
  page,
}) => {
  await openBook(page)
  const field = page.getByLabel("double")
  const shown = page.locator("[data-double]")
  for (const [index, work] of ["أولى", "ثانية", "ثالثة"].entries()) {
    await video(page, "أتدرّب، الفرع a").click()
    await press(page, "حلّ لحالك")
    await expect(shown).toBeVisible()
    await expect(sheets(page)).toHaveCount(index)
    await field.fill(work)
    await expect(shown).toHaveAttribute("data-save", "saved")
    await leave(page)
  }

  await mathLab(page, "أتدرّب، الفرع a").click()
  await expect(field).toHaveValue("ثالثة")
  await expect(sheets(page)).toHaveCount(2)
  // Of one minute here, or of two when the clock turned between them.
  await expect(sheets(page).first()).toHaveText(
    /^ورقة \d+ .+، \d{2}:\d{2}( \(\d\))?$/,
  )
  expect(new Set(await sheets(page).allTextContents()).size).toBe(2)
  // The oldest, which nothing could bring back before.
  await takeOld(page, 1)
  await expect(field).toHaveValue("أولى")
  // The one that was open is among them now, and none is lost.
  await expect(sheets(page)).toHaveCount(2)
  await sheets(page).first().click()
  await expect(field).toHaveValue("ثالثة")
  await takeOld(page, 1)
  await expect(field).toHaveValue("ثانية")

  // The choice lasts after closing.
  await leave(page)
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
  expect(asked).toBe(1)
  await press(page, "حاول مرة ثانية")
  await expect.poll(() => asked).toBe(2)
  await expect(refused).toBeVisible()
  // Closing and opening the sheet does not lose it.
  await leave(page)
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
  await field.fill("س".repeat(1000))
  await expect(shown).toHaveAttribute("data-save", "saved")
})
