import { randomUUID } from "node:crypto"
import { expect, type Locator, type Page, test } from "@playwright/test"

import {
  begun,
  expectPlayer,
  leave,
  positionOf,
  practice,
  savePosition,
  screen,
  stopAt,
} from "./explain"
import { makeFilm, serveFilm } from "./film"
import { smallTargets } from "./keys"
import { makeAccount, subscribe } from "./student"

// «فيديو الشرح» as a video player (D269, board J54), on the made-up book: the
// steps written as a film, and a tiny film made by tests/film.ts.
test.skip(!!process.env.API_PROXY_TARGET, "needs the stub's synthetic book")

const EXAMPLE = "TEST_SE1/p001/ex1"
const WHOLE = "/book/TEST_SE1/1?video=ex1"
/** Two seconds for each of five steps, 0.6 of them for writing. */
const [STEP, WRITING, END] = [2000, 1200, 10_000]

const key = (page: Page, name: string) =>
  screen(page).getByRole("button", { name, exact: true })
const video = (page: Page, name: string) =>
  page.getByRole("button", { name: `فيديو الشرح، ${name}`, exact: true })
/** The round key over the picture before it begins. */
const go = (page: Page) => key(page, "شغّل الشرح")
const alone = (page: Page) =>
  screen(page).getByRole("button", { name: /^كمّل الحل بنفسي/ })
const slider = (page: Page) => screen(page).getByRole("slider")
const mark = (page: Page, step: number) =>
  screen(page).locator(`[data-mark="${step}"]`)
const room = (page: Page) => screen(page).locator("[data-player]")
const picture = (page: Page) => screen(page).locator("[data-press]")
const small = (page: Page) => (page.viewportSize()?.width ?? 0) <= 700
const stored = async (page: Page) =>
  (
    await practice(
      page,
      `explanation-position?activity=${encodeURIComponent(EXAMPLE)}`,
    )
  ).body

async function openBook(page: Page, path = WHOLE) {
  await makeAccount(page, `p_${randomUUID().replaceAll("-", "").slice(0, 12)}`)
  await expect(page).toHaveURL("/")
  await subscribe(page)
  await page.goto(path)
}

async function shot(page: Page, name: string) {
  await page.evaluate(async () => {
    await document.fonts.ready
    await Promise.all(
      document
        .getAnimations()
        .filter((one) => one.effect?.getTiming().iterations !== Infinity)
        .map((one) => one.finished),
    )
  })
  expect(await smallTargets(page, "dialog button", ".vf-mark")).toEqual([])
  expect(
    await page.evaluate(
      () => document.documentElement.scrollWidth - window.innerWidth,
    ),
  ).toBeLessThanOrEqual(0)
  await page.screenshot({
    path: `.screenshots/player-${name}-${test.info().project.name}.png`,
  })
}

const middle = async (one: Locator) => {
  const box = (await one.boundingBox())!
  return { ...box, x: box.x + box.width / 2, y: box.y + box.height / 2 }
}

test("it fills the screen, plays, stops with two keys, and ends with three", async ({
  page,
}) => {
  await openBook(page, "/book/TEST_SE1/1")
  await video(page, "مثال 2").scrollIntoViewIfNeeded()
  await page.evaluate(() => window.scrollBy(0, 40))
  const before = await page.evaluate(() => window.scrollY)
  await video(page, "مثال 2").click()
  const { width, height } = page.viewportSize() ?? { width: 0, height: 0 }
  expect(await screen(page).boundingBox()).toEqual({
    x: 0,
    y: 0,
    width,
    height,
  })
  // The surface is a film's: 16 to 9, as wide as the screen gives.
  const surface = (await screen(page).locator(".vf-picture").boundingBox())!
  expect(surface.width / surface.height).toBeCloseTo(16 / 9, 1)
  expect(surface.width).toBeGreaterThan(width * 0.9)
  // The question is cut out of its page, and read out in words.
  await expect(screen(page).locator("[data-question]")).toContainText("أحسب")
  await expect(screen(page).locator("[data-question] img")).not.toHaveCount(0)
  await expect(screen(page).locator("[data-watermark]")).toBeAttached()

  // Nothing plays before it is asked for.
  await expectPlayer(page, "before")
  await expect(begun(page)).toHaveCount(0)
  await expect(screen(page).getByText(/^خطوتان\. أوقف الشرح/)).toBeVisible()
  await shot(page, "before")
  await go(page).click()
  await expectPlayer(page, "playing")
  await expect(alone(page)).toHaveCount(0)
  await expect(screen(page).locator('[data-step="1"]')).toHaveAttribute(
    "data-written",
    "true",
  )
  await key(page, "أوقف").click()
  await expectPlayer(page, "paused")
  const at = await positionOf(page)
  await page.waitForTimeout(300)
  expect(await positionOf(page)).toBe(at)
  // The picture dims, and offers the two ways on. It does not jump by itself.
  await expect(screen(page)).toHaveAttribute("data-full-screen", "video")
  await expect(alone(page)).toBeVisible()
  await expect(picture(page)).toHaveClass(/vf-dimmed/)
  await shot(page, "paused")

  await key(page, "كمّل الفيديو").click()
  await expectPlayer(page, "playing")
  await expect(begun(page)).toHaveCount(2)
  await expectPlayer(page, "done")
  const over = screen(page).locator("[data-over=done]")
  await expect(over).toContainText("انتهى الشرح.")
  await expect(over.getByRole("button")).toHaveText([
    "جرّب سؤال مشابه",
    "أعد الفيديو",
    "ارجع إلى صفحة 11",
  ])
  await shot(page, "end")
  // What is not built yet says so.
  await over.getByText("جرّب سؤال مشابه").click()
  await expect(room(page).locator("[data-told]")).toHaveText(
    "السؤال المشابه غير جاهز بعد.",
  )
  await over.getByText("أعد الفيديو").click()
  await expectPlayer(page, "playing")
  expect(await positionOf(page)).toBeLessThan(STEP)

  await leave(page)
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

test("the picture itself plays and stops, by mouse and by finger", async ({
  page,
}) => {
  await openBook(page)
  await expectPlayer(page, "before")
  const { x, y, height } = await middle(picture(page))
  const at = [x, y + height * 0.3] as const
  await page.mouse.click(...at)
  await expectPlayer(page, "playing")
  await page.mouse.click(...at)
  await expectPlayer(page, "paused")
  if (!small(page)) return
  await page.touchscreen.tap(...at)
  await expectPlayer(page, "playing")
  // The first touch only wakes the keys that left.
  await expect(room(page)).toHaveAttribute("data-idle", "true", {
    timeout: 8000,
  })
  await page.touchscreen.tap(...at)
  await page.waitForTimeout(150)
  await expectPlayer(page, "playing")
  await page.touchscreen.tap(...at)
  await expectPlayer(page, "paused")
})

test("the keys leave while it plays and come back with any sign of him", async ({
  page,
}) => {
  await openBook(page)
  await go(page).click()
  await expect(room(page)).toHaveAttribute("data-idle", "true", {
    timeout: 8000,
  })
  const keys = screen(page).locator(".vf-controls")
  // On an upright phone they stand under the picture, and stay.
  await expect(keys).toHaveCSS("opacity", small(page) ? "1" : "0")
  const { x, y } = await middle(picture(page))
  await page.mouse.move(x, y)
  await page.mouse.move(x + 20, y)
  await expect(room(page)).not.toHaveAttribute("data-idle")
  await expect(keys).toHaveCSS("opacity", "1")
  // Stopped, they stay.
  await page.keyboard.press("Space")
  await page.waitForTimeout(3000)
  await expect(room(page)).not.toHaveAttribute("data-idle")
})

test("by keyboard: the bar, the arrows, F, M, and the line of time", async ({
  page,
}) => {
  await openBook(page)
  await expectPlayer(page, "before")
  await page.keyboard.press("ArrowRight")
  expect(await positionOf(page)).toBe(5000)
  await expectPlayer(page, "paused")
  await page.keyboard.press("ArrowLeft")
  expect(await positionOf(page)).toBe(0)
  await page.keyboard.press("Space")
  await expectPlayer(page, "playing")
  await page.keyboard.press("Space")
  await expectPlayer(page, "paused")
  await slider(page).focus()
  await page.keyboard.press("Home")
  expect(await positionOf(page)).toBe(0)
  await page.keyboard.press("ArrowUp")
  expect(await positionOf(page)).toBe(5000)
  await expect(slider(page)).toHaveAttribute("aria-valuenow", "5")
  await expect(slider(page)).toHaveAttribute(
    "aria-valuetext",
    /^0:05، الخطوة 3/,
  )
  await page.keyboard.press("End")
  await expectPlayer(page, "done")
  // There is no sound to turn off yet, and it says so.
  await page.keyboard.press("m")
  await expect(room(page).locator("[data-told]")).toHaveText(
    "هذا الشرح بلا صوت بعد.",
  )
  await page.keyboard.press("f")
  await expect(room(page)).toHaveAttribute("data-full", "true")
  await expect(key(page, "اخرج من ملء الشاشة")).toBeVisible()
  await shot(page, "full")
  await page.keyboard.press("f")
  await expect(room(page)).not.toHaveAttribute("data-full")

  // Every key is reached by Tab, in the order of the line, and seen.
  await slider(page).focus()
  const order: string[] = []
  for (let i = 0; i < 12; i++) {
    await page.keyboard.press("Tab")
    const on = page.locator(":focus")
    order.push((await on.getAttribute("aria-label")) ?? (await on.innerText()))
    await expect(on).toHaveCSS("outline-style", "solid")
  }
  expect(order.slice(0, 5).map((name) => name.slice(0, 8))).toEqual(
    [1, 2, 3, 4, 5].map((step) => `الخطوة ${step}`),
  )
  expect(order.slice(5)).toEqual([
    "أعد الفيديو",
    "ارجع 10 ثوانٍ",
    "الصوت",
    "حلّ لحالك",
    "النص",
    "السرعة 1",
    "ملء الشاشة",
  ])
  // A mark pressed from there plays its step.
  await mark(page, 2).focus()
  await page.keyboard.press("Enter")
  await expectPlayer(page, "playing")
  expect(await positionOf(page)).toBeGreaterThanOrEqual(STEP)
  expect(await positionOf(page)).toBeLessThan(2 * STEP)
})

test("the line of time: a mark for each step, a press, and a drag", async ({
  page,
}) => {
  await openBook(page)
  await expect(screen(page).locator("[data-mark]")).toHaveCount(5)
  await expect(mark(page, 2)).toHaveAttribute("aria-label", /^الخطوة 2.*0:02$/)
  await stopAt(page, EXAMPLE, 500)
  // Near a mark is the beginning of its step.
  const third = await middle(mark(page, 3))
  await page.mouse.click(third.x + 6, third.y)
  expect(await positionOf(page)).toBe(2 * STEP)
  await expectPlayer(page, "paused")
  await expect.poll(async () => (await stored(page)).position_ms).toBe(2 * STEP)
  // Away from one it is the moment itself, from left to right.
  const line = await middle(slider(page))
  const left = line.x - line.width / 2
  await page.mouse.click(left + line.width * 0.5, line.y)
  expect(await positionOf(page)).toBeCloseTo(END / 2, -2)

  // A drag follows, names the step it is over, and the picture goes with it.
  await page.mouse.move(left + line.width * 0.5, line.y)
  await page.mouse.down()
  await page.mouse.move(left + line.width * 0.7, line.y, { steps: 5 })
  await expectPlayer(page, "drag")
  await expect(screen(page).locator(".vf-tip")).toContainText("الخطوة 4")
  await expect(alone(page)).toHaveCount(0)
  await expect(begun(page)).toHaveCount(4)
  await shot(page, "drag")
  await page.mouse.up()
  await expectPlayer(page, "paused")
  expect(await positionOf(page)).toBeCloseTo(0.7 * END, -2)
  // While it plays, it plays on from there.
  await key(page, "شغّل").click()
  const second = await middle(mark(page, 2))
  await page.mouse.click(second.x, second.y)
  await expectPlayer(page, "playing")
  expect(await positionOf(page)).toBeLessThan(2 * STEP)
  await key(page, "ارجع 10 ثوانٍ").click()
  expect(await positionOf(page)).toBeLessThan(STEP)
  await expectPlayer(page, "playing")
  if (!small(page)) return
  const fourth = await middle(mark(page, 4))
  await page.touchscreen.tap(fourth.x + 15, fourth.y)
  expect(await positionOf(page)).toBeGreaterThanOrEqual(3 * STEP)
  expect(await positionOf(page)).toBeLessThan(3 * STEP + 1000)
})

test("the words of the step, and the speed", async ({ page }) => {
  await openBook(page)
  await stopAt(page, EXAMPLE, 1000)
  const words = screen(page).locator("[data-caption]")
  const shown = key(page, "النص")
  await expect(shown).toHaveAttribute("aria-pressed", "false")
  await expect(words).toHaveCount(0)
  await shown.click()
  await expect(words).toContainText("المعطى")
  await expect(words.locator(".katex")).toHaveCount(1)
  await shot(page, "words")
  await shown.click()
  await expect(words).toHaveCount(0)

  for (const speed of [1, 1.25, 1.5, 0.75])
    await key(page, `السرعة ${speed}`).click()
  await key(page, "السرعة 1").click()
  await key(page, "السرعة 1.25").click()
  // At one and a half, a second of his is a second and a half of the film.
  await key(page, "شغّل").click()
  const pace = await room(page).evaluate(async (node) => {
    const now = () => Number(node.getAttribute("data-position"))
    const frame = () => new Promise(requestAnimationFrame)
    await frame()
    const [from, began] = [now(), performance.now()]
    while (performance.now() - began < 1200) await frame()
    return (now() - from) / (performance.now() - began)
  })
  expect(pace).toBeGreaterThan(1.3)
  expect(pace).toBeLessThan(1.7)
})

test("«كمّل بنفسي» is always with the keys, and the sheet knows the step", async ({
  page,
}) => {
  await openBook(page)
  await go(page).click()
  await expect(begun(page)).toHaveCount(2)
  await key(page, "كمّل بنفسي").click()
  await expect(screen(page)).toHaveAttribute("data-full-screen", "sheet")
  await expect(screen(page).locator("[data-stopped]")).toContainText(
    "الخطوة 2 من 5",
  )
  await expect(screen(page).locator("[data-prefill] li")).toHaveCount(1)
  await key(page, "ارجع إلى الشرح").click()
  await expectPlayer(page, "playing")
  expect(await positionOf(page)).toBeGreaterThanOrEqual(STEP)
  await expect
    .poll(async () => (await stored(page)).position_ms)
    .toBeGreaterThanOrEqual(STEP)
})

test("one explanation for the whole example, and its unsure lines as printed", async ({
  page,
}) => {
  await openBook(page)
  const steps = screen(page).locator("[data-step]")
  await expect(steps).toHaveCount(5)
  await stopAt(page, EXAMPLE, 2 * STEP + WRITING)
  await expect(begun(page)).toHaveCount(3)
  await expect(steps.nth(0)).toContainText("السؤال 1")
  await expect(steps.nth(3)).toContainText("السؤال 2")
  await expect(steps.nth(2)).toHaveAttribute("aria-current", "step")
  // The line that is written now is in the picture, whatever came before it.
  await expect(steps.nth(2)).toBeInViewport()
  await stopAt(page, EXAMPLE, END)
  await expectPlayer(page, "done")
  // A broken formula and an unsure reading show the book's own print.
  await expect(
    steps.nth(3).locator("[data-math-error] img").last(),
  ).toBeAttached()
  await expect(steps.nth(4).locator("[data-unsettled]")).toBeAttached()
  await expect(screen(page).locator(".katex-error")).toHaveCount(0)
})

test("it goes on from the place that was saved", async ({ page }) => {
  await openBook(page)
  await stopAt(page, EXAMPLE, 5000)
  await expect(begun(page)).toHaveCount(3)
  await expectPlayer(page, "paused")
  await expect(key(page, "كمّل الفيديو")).toBeVisible()

  // Another device went further: this one is told, and does not overwrite it.
  await savePosition(page, EXAMPLE, 9000)
  await key(page, "ارجع 10 ثوانٍ").click()
  await expect(
    screen(page).getByText(/^تابعت هذا الشرح من مكان ثانٍ/),
  ).toBeVisible()
  expect((await stored(page)).position_ms).toBe(9000)
  await key(page, "كمّل من آخر موضع").click()
  await expect.poll(() => positionOf(page)).toBe(9000)
  await page.keyboard.press("ArrowLeft")
  await expect.poll(async () => (await stored(page)).position_ms).toBe(4000)
})

test("an explanation that changed since says so and begins again", async ({
  page,
}) => {
  await openBook(page)
  await stopAt(page, EXAMPLE, 5000)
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
  await expectPlayer(page, "before")
  expect(await positionOf(page)).toBe(0)
  await shot(page, "changed")

  // The place in the new version is a new one, and it is said only once.
  await go(page).click()
  await expect(begun(page)).toHaveCount(2)
  await key(page, "أوقف").click()
  const at = await positionOf(page)
  await expect
    .poll(() => stored(page))
    .toMatchObject({ explanation_version: 2, position_ms: at })
  await page.reload()
  await expect.poll(() => positionOf(page).catch(() => -1)).toBe(at)
  await expect(changed).toHaveCount(0)
})

test("a question with no explanation says so and keeps the ways on", async ({
  page,
}) => {
  await openBook(page, "/book/TEST_SE1/1")
  await video(page, "أتدرّب، الفرع a").click()
  await expectPlayer(page, "none")
  await expect(
    screen(page).getByRole("heading", { name: "لا يوجد شرح بعد" }),
  ).toBeVisible()
  await expect(screen(page)).toContainText("لم نُجهّز فيديو لهذا السؤال.")
  // Its own cut-out from the page, and the way back to the page.
  await expect(screen(page).locator("[data-question] img")).not.toHaveCount(0)
  await shot(page, "none")
  await key(page, "ارجع إلى صفحة 11").click()
  await expect(screen(page)).toHaveCount(0)
})

test("a lost connection stops it and says so", async ({ page }) => {
  await openBook(page, "/book/TEST_SE1/1")
  await page.route("**/library/explanation?**", (route) => route.abort())
  await page.goto(WHOLE)
  await expect(screen(page).getByText("لم يُفتح الشرح")).toBeVisible({
    timeout: 9000,
  })
  await page.unroute("**/library/explanation?**")
  await key(page, "حاول مرة ثانية").click()
  await expectPlayer(page, "before")

  // D122: nothing of the board or of the page while nothing arrives.
  await page.route("**/practice/explanation-position", (route) => route.abort())
  await go(page).click()
  await expect(begun(page)).toHaveCount(2)
  await key(page, "أوقف").click()
  const at = await positionOf(page)
  await expectPlayer(page, "off")
  await expect(
    screen(page).getByRole("heading", { name: "لا يوجد إنترنت" }),
  ).toBeVisible()
  await expect(screen(page).locator("[data-board]")).toBeHidden()
  await expect(screen(page).locator("[data-question] img:visible")).toHaveCount(
    0,
  )
  await shot(page, "offline")
  await page.unroute("**/practice/explanation-position")
  await key(page, "حاول مرة ثانية").click()
  await expectPlayer(page, "paused")
  expect(await positionOf(page)).toBe(at)
  await expect.poll(async () => (await stored(page)).position_ms).toBe(at)
})

test("with less motion a line comes whole, and nothing fades", async ({
  page,
}) => {
  await page.emulateMedia({ reducedMotion: "reduce" })
  await openBook(page)
  await stopAt(page, EXAMPLE, WRITING / 2)
  const line = screen(page).locator('[data-step="1"] [data-formula]')
  // Half way through the writing nothing of it is half there.
  expect(
    await line.evaluate((one) =>
      [...one.querySelectorAll(".katex-base > :not(.katex-strut)")].map(
        (sign) => getComputedStyle(sign).visibility,
      ),
    ),
  ).not.toContain("visible")
  await stopAt(page, EXAMPLE, WRITING)
  await expect(screen(page).locator('[data-step="1"]')).toHaveAttribute(
    "data-written",
    "true",
  )
  await expect(screen(page).locator(".vf-controls")).toHaveCSS(
    "transition-duration",
    "0s",
  )
})

test("the room is dark in both looks, and the line over it follows", async ({
  page,
}) => {
  await openBook(page)
  const top = screen(page).locator(".vf-top")
  const stage = screen(page).locator(".vf-picture")
  await expect(top).toHaveCSS("background-color", "rgb(255, 255, 255)")
  await expect(stage).toHaveCSS("background-color", "rgb(16, 35, 63)")
  await key(page, "الوضع الداكن").click()
  await expect(top).toHaveCSS("background-color", "rgb(19, 39, 74)")
  await expect(stage).toHaveCSS("background-color", "rgb(16, 35, 63)")
  await stopAt(page, EXAMPLE, 3000)
  await shot(page, "dark")
  await expect(key(page, "الوضع الفاتح")).toBeVisible()
})

test.describe("a recorded explanation", () => {
  const FILM = "/films/test.webm"
  const CUES = `WEBVTT

00:00.000 --> 00:02.000
هذه جملة أولى

00:02.000 --> 00:08.000
وهذه <i>جملة</i> ثانية
`
  /** The steps of the example, each where it begins in the film. */
  async function openFilm(page: Page, captions = true) {
    await makeAccount(
      page,
      `f_${randomUUID().replaceAll("-", "").slice(0, 12)}`,
    )
    await subscribe(page)
    const film = await makeFilm(page, 8)
    const asked = await serveFilm(page, `**${FILM}`, film)
    await page.route("**/films/test.vtt", (route) =>
      route.fulfill({ contentType: "text/vtt", body: CUES }),
    )
    await page.route("**/library/explanation?**", async (route) => {
      const answer = await (await route.fetch()).json()
      const starts = [0, 1000, 2500, 4000, 6000, 8000]
      await route.fulfill({
        json: {
          ...answer,
          status: "published",
          duration_ms: 8000,
          video_url: FILM,
          captions_url: captions ? "/films/test.vtt" : null,
          steps: answer.steps.map((step: object, index: number) => ({
            ...step,
            start_ms: starts[index],
            end_ms: starts[index + 1],
          })),
        },
      })
    })
    await page.goto(WHOLE)
    await expectPlayer(page, "before")
    return asked
  }
  const film = (page: Page) => screen(page).locator("video")
  const state = (page: Page) =>
    film(page).evaluate((node: HTMLVideoElement) => ({
      paused: node.paused,
      time: node.currentTime,
      muted: node.muted,
      rate: node.playbackRate,
      error: node.error?.message,
    }))

  test("the same keys drive the file: play, stop, marks, speed, sound", async ({
    page,
  }) => {
    await openFilm(page)
    await expect(film(page)).toBeVisible()
    await expect(screen(page).locator("[data-board]")).toHaveCount(0)
    await expect(film(page)).not.toHaveAttribute("controls")
    await go(page).click()
    await expectPlayer(page, "playing")
    await expect.poll(async () => (await state(page)).time).toBeGreaterThan(0.5)
    expect(await state(page)).toMatchObject({ paused: false })
    await page.keyboard.press("Space")
    await expectPlayer(page, "paused")
    expect((await state(page)).paused).toBe(true)
    await expect(alone(page)).toBeVisible()
    await shot(page, "film")

    const fourth = await middle(mark(page, 4))
    await page.mouse.click(fourth.x, fourth.y)
    await expect.poll(async () => (await state(page)).time).toBeCloseTo(4, 1)
    expect(await positionOf(page)).toBeCloseTo(4000, -2)
    await expect(alone(page)).toContainText("من الخطوة 4")
    await key(page, "السرعة 1").click()
    await key(page, "الصوت").click()
    expect(await state(page)).toMatchObject({ rate: 1.25, muted: true })
    await expect(key(page, "الصوت")).toHaveAttribute("aria-pressed", "false")
    await page.keyboard.press("m")
    expect(await state(page)).toMatchObject({ muted: false })

    // To its end, which the file itself tells.
    await page.keyboard.press("ArrowRight")
    await expectPlayer(page, "done")
    await key(page, "أعد الفيديو").first().click()
    await expectPlayer(page, "playing")
    expect((await state(page)).time).toBeLessThan(2)
  })

  test("its own words, drawn clear of the keys, and the place is kept", async ({
    page,
  }) => {
    await openFilm(page)
    await key(page, "النص").click()
    await go(page).click()
    const words = screen(page).locator("[data-caption]")
    await expect(words).toHaveText("هذه جملة أولى")
    await expect(words).toHaveText("وهذه جملة ثانية")
    await key(page, "أوقف").click()
    await expectPlayer(page, "paused")
    await expect
      .poll(async () => (await stored(page)).position_ms)
      .toBe(await positionOf(page))
    const at = await positionOf(page)
    expect(at).toBeGreaterThan(1900)
    await page.reload()
    await expectPlayer(page, "paused")
    await expect
      .poll(async () => (await state(page)).time * 1000)
      .toBeCloseTo(at, -1)

    // And to MathLab from there, and back into the film.
    await alone(page).click()
    await expect(screen(page).locator("[data-stopped]")).toContainText(
      /الخطوة [23] من 5/,
    )
    expect((await state(page)).paused).toBe(true)
    await key(page, "ارجع إلى الشرح").click()
    await expectPlayer(page, "playing")
    expect((await state(page)).time * 1000).toBeGreaterThanOrEqual(at - 20)
  })

  test("a file without words has those of its steps, and one that does not come says so", async ({
    page,
  }) => {
    await openFilm(page, false)
    await key(page, "النص").click()
    await go(page).click()
    await expect(screen(page).locator("[data-caption]")).toContainText("المعطى")
    await key(page, "أوقف").click()
    await page.unroute(`**${FILM}`)
    await page.route(`**${FILM}`, (route) => route.abort())
    await page.reload()
    await expectPlayer(page, "off")
    await expect(
      screen(page).getByRole("heading", { name: "لم يصل الفيديو" }),
    ).toBeVisible()
    await page.unroute(`**${FILM}`)
    const again = await makeFilm(page, 8)
    await serveFilm(page, `**${FILM}`, again)
    await key(page, "حاول مرة ثانية").click()
    await expectPlayer(page, "paused")
  })
})

test("an upright phone turns the picture to fill the screen", async ({
  page,
}) => {
  test.skip(!small(page), "a wide screen has nothing to turn")
  // As on an iPhone, where nothing but a `<video>` can fill the screen.
  await page.addInitScript(() => {
    Object.defineProperty(Element.prototype, "requestFullscreen", {
      value: undefined,
    })
  })
  await openBook(page)
  await stopAt(page, EXAMPLE, 2000)
  await key(page, "ملء الشاشة").click()
  await expect(room(page)).toHaveAttribute("data-full", "true")
  const { width, height } = page.viewportSize()!
  const turned = (await screen(page).locator(".vf-turn").boundingBox())!
  expect([turned.width, turned.height]).toEqual([width, height])
  await shot(page, "turned")
  // The line of time now runs from the top down.
  const line = (await slider(page).boundingBox())!
  expect(line.height).toBeGreaterThan(line.width)
  await page.touchscreen.tap(
    line.x + line.width / 2,
    line.y + line.height * 0.75,
  )
  expect(await positionOf(page)).toBeCloseTo(0.75 * END, -2)
  // Escape puts the page back, and does not close it.
  await page.keyboard.press("Escape")
  await expect(room(page)).not.toHaveAttribute("data-full")
  await expect(screen(page)).toBeVisible()
})
