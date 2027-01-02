import { randomUUID } from "node:crypto"
import { expect, type Page, test } from "@playwright/test"

import { call, makeAccount, subscribe } from "./student"

// The frame around each screen of a signed-in student (board J99): which of the
// four places is marked, where the assistant's key is, the panel that folds, and
// the settings. The dark colours are in look.spec.ts.
test.skip(!!process.env.API_PROXY_TARGET, "needs the stub's exams and book")

const [HOME, PLAN, SUBJECTS, PROGRESS] = ["لوحتي", "خطتي", "موادي", "تقدّمي"]
const MATHS = encodeURIComponent("الرياضيات")
const END = "/book/TEST_SE1/lesson/1"

type Frame = { tabs: number; marked: string[]; bar: boolean }

const frameOf = (page: Page): Promise<Frame> =>
  page.evaluate(() => {
    const seen = (one: Element) => (one as HTMLElement).checkVisibility()
    const tabs = [...document.querySelectorAll("nav[aria-label=التنقّل] a")]
    return {
      tabs: tabs.filter(seen).length,
      marked: tabs
        .filter((one) => seen(one) && one.ariaCurrent === "page")
        .map((one) => one.textContent ?? ""),
      bar: [...document.querySelectorAll("[data-assistant]")].some(seen),
    }
  })

async function stands(page: Page, path: string, tab?: string, bar = true) {
  await page.goto(path)
  await expect(page.getByRole("heading", { level: 1 })).toBeVisible()
  await expect(page.getByText("جارٍ التحميل…")).toHaveCount(0)
  const found = await frameOf(page)
  test.info().annotations.push({
    type: "frame",
    description: `${test.info().project.name} ${path} ${JSON.stringify(found)}`,
  })
  expect.soft(found, path).toEqual({ tabs: 4, marked: tab ? [tab] : [], bar })
}

async function enter(page: Page) {
  await makeAccount(page, `r_${randomUUID().replaceAll("-", "").slice(0, 12)}`)
  await subscribe(page, "plus")
  await call(page, "POST", "students/me/devices", { name: "هاتفي" })
}

test("the plan, the subjects and the book mark their places", async ({
  page,
}) => {
  await enter(page)
  await stands(page, "/", HOME)
  for (const path of ["/today", "/week", "/left/TEST_SE1", "/arrange"])
    await stands(page, path, PLAN)
  for (const path of [
    "/subjects",
    `/subjects/12/${MATHS}`,
    "/book/TEST_SE1",
    END,
    `${END}/summary`,
  ])
    await stands(page, path, SUBJECTS)
  // The open book has the whole screen, and the assistant all the same (J96).
  await page.goto("/book/TEST_SE1/1")
  await expect(page.locator("[data-spread]")).toBeVisible()
  expect(await frameOf(page)).toEqual({ tabs: 0, marked: [], bar: true })
  // Where there is no page to open, the places are there again.
  await stands(page, "/book/TEST_SE1/9", SUBJECTS)
  // Those of the account belong to none of the four.
  for (const path of ["/devices", "/plan", "/plan/consent", "/recovery-code"])
    await stands(page, path)
  // The assistant stays out of «اختبر نفسك» (D128).
  await stands(page, `${END}/test`, SUBJECTS, false)
})

test("the exams stand under «تقدّمي», and the exam itself has neither places nor assistant", async ({
  page,
}) => {
  await enter(page)
  await stands(page, "/exams", PROGRESS)
  // Nor is it where an exam is about to begin (D20).
  await stands(page, "/exams/TEST-LESSON", PROGRESS, false)

  await page.getByRole("button", { name: "ابدأ الامتحان" }).click()
  await expect(page.locator("[data-question]")).toBeVisible()
  await expect(page).toHaveURL(/\/exam\/[^/]+$/)
  expect(await frameOf(page)).toEqual({
    tabs: 0,
    marked: [],
    bar: false,
  })
  const attempt = new URL(page.url()).pathname.split("/").at(-1)
  await call(page, "PUT", `exams/attempts/${attempt}/answers`, {
    question_id: "q1",
    option_id: "b",
    sequence: 1,
  })
  await call(page, "POST", `exams/attempts/${attempt}/submit`, {})

  await stands(page, `/result/${attempt}`, PROGRESS)
  await stands(page, "/progress", PROGRESS)
  await stands(page, `/progress/12/${MATHS}`, PROGRESS)
  await stands(page, "/progress/mistakes", PROGRESS)
  await page.locator("[data-mistake]").first().click()
  await expect(page).toHaveURL(/\/mistakes\/.+/)
  await stands(page, new URL(page.url()).pathname, PROGRESS)
})

const panel = (page: Page) => page.locator(".fr-side")
const handle = (page: Page) =>
  page.getByRole("button", { name: /^(صغّر|كبّر) القائمة$/ })
const widthOf = async (page: Page) => (await panel(page).boundingBox())?.width
const mainLeft = (page: Page) =>
  page.evaluate(
    () => document.querySelector(".app-title")?.getBoundingClientRect().right,
  )

test.describe("the panel", () => {
  test.skip(
    ({ viewport }) => (viewport?.width ?? 0) <= 860,
    "a phone has a bar",
  )

  test("folds at its seam, the page takes the room, and the device remembers", async ({
    page,
  }) => {
    await enter(page)
    await expect(handle(page)).toHaveAccessibleName("صغّر القائمة")
    await expect(handle(page)).toHaveAttribute("aria-expanded", "true")
    expect(await widthOf(page)).toBe(232)
    expect(await mainLeft(page)).toBe(1280 - 232)
    // Half on the blue and half on the page, and over no word of either.
    const box = await handle(page).boundingBox()
    expect(box).toMatchObject({ x: 1280 - 232 - 14, width: 28, height: 28 })
    const name = await page.locator(".hm-title h1").boundingBox()
    expect((name?.x ?? 0) + (name?.width ?? 0)).toBeLessThanOrEqual(
      (box?.x ?? 0) + 14 - 22,
    )
    // Forty-four to the hand, on both sides of the seam.
    const hit = await handle(page).evaluate((node) => {
      const { x, y } = node.getBoundingClientRect()
      return [-20, 20].map((by) =>
        node.contains(document.elementFromPoint(x + 14 + by, y + 14)),
      )
    })
    expect(hit).toEqual([true, true])

    await handle(page).focus()
    await page.keyboard.press("Enter")
    await expect(handle(page)).toHaveAttribute("aria-expanded", "false")
    await expect(handle(page)).toHaveAccessibleName("كبّر القائمة")
    await expect.poll(() => widthOf(page)).toBe(72)
    await expect.poll(() => mainLeft(page)).toBe(1280 - 72)
    expect((await handle(page).boundingBox())?.x).toBe(1280 - 72 - 14)
    // Icons that say their names to whoever asks.
    const plan = panel(page).getByRole("link", { name: PLAN })
    await expect(plan.locator(".fr-name")).toHaveCSS("opacity", "0")
    await plan.hover()
    await expect(plan.locator(".fr-name")).toHaveCSS("opacity", "1")
    await page.screenshot({ path: ".screenshots/frame-folded-desktop.png" })

    await page.reload()
    await expect(handle(page)).toHaveAttribute("aria-expanded", "false")
    expect(await widthOf(page)).toBe(72)
    await plan.click()
    await expect(page).toHaveURL("/today")
    expect(await widthOf(page)).toBe(72)
    await handle(page).focus()
    await page.keyboard.press("Space")
    await expect.poll(() => widthOf(page)).toBe(232)
  })

  test("in a narrower window it opens over the page, and nothing of it is kept", async ({
    page,
  }) => {
    await page.setViewportSize({ width: 1024, height: 768 })
    await enter(page)
    await expect(handle(page)).toHaveAttribute("aria-expanded", "false")
    expect(await mainLeft(page)).toBe(1024 - 72)
    await handle(page).click()
    await expect.poll(() => widthOf(page)).toBe(232)
    // The page does not move under it.
    expect(await mainLeft(page)).toBe(1024 - 72)
    await page.screenshot({ path: ".screenshots/frame-over-desktop.png" })
    await page.keyboard.press("Escape")
    await expect.poll(() => widthOf(page)).toBe(72)
    await handle(page).click()
    await page.mouse.click(300, 700)
    await expect.poll(() => widthOf(page)).toBe(72)
    await handle(page).click()
    await panel(page).getByRole("link", { name: SUBJECTS }).click()
    await expect(page).toHaveURL("/subjects")
    await expect.poll(() => widthOf(page)).toBe(72)
    await page.setViewportSize({ width: 1280, height: 768 })
    await expect.poll(() => widthOf(page)).toBe(232)
  })

  test("its lines drift, and rest with less motion", async ({ page }) => {
    await enter(page)
    const names = () =>
      page
        .locator(".fr-waves svg")
        .evaluateAll((all) =>
          all.map((one) => getComputedStyle(one).animationName),
        )
    expect(await names()).toEqual(["fr-wave-left", "fr-wave-right"])
    await page.emulateMedia({ reducedMotion: "reduce" })
    expect(await names()).toEqual(["none", "none"])
    await handle(page).click()
    expect(await widthOf(page)).toBe(72)
  })
})

test("the assistant has one key: in the corner, and in the bar of a phone", async ({
  page,
}) => {
  const phone = (page.viewportSize()?.width ?? 0) <= 860
  await enter(page)
  for (const path of ["/", "/today", "/subjects", "/progress", "/devices"]) {
    await page.goto(path)
    const key = page.getByRole("button", { name: /مساعدك/ })
    await expect(key).toHaveCount(1)
    await expect(key.locator("[data-mark]")).toBeVisible()
    await expect(key).toHaveAccessibleName(phone ? "مساعدك" : "اسأل مساعدك")
    const box = await key.boundingBox()
    if (!box) throw new Error("no key")
    expect(Math.min(box.width, box.height)).toBeGreaterThanOrEqual(44)
    if (!phone) expect(box).toMatchObject({ x: 16, width: 56, height: 56 })
    // On a phone it is one of the bar's, and lies over nothing.
    expect(await key.evaluate((one) => !!one.closest(".fr-bar"))).toBe(phone)
  }
  await page.getByRole("button", { name: /مساعدك/ }).click()
  await expect(page.getByRole("dialog", { name: "مساعدك" })).toBeVisible()
})

test("its mark lives while it is seen, and rests otherwise", async ({
  page,
}) => {
  await enter(page)
  /** How many times it was drawn in half a second. */
  const drawn = () =>
    page.evaluate(
      () =>
        new Promise<number>((done) => {
          const part = document.querySelector("[data-mark] path")
          if (!part) throw new Error("no mark")
          let times = 0
          const seen = new MutationObserver(() => times++)
          seen.observe(part, { attributes: true, attributeFilter: ["d"] })
          setTimeout(() => {
            seen.disconnect()
            done(times)
          }, 500)
        }),
    )
  await expect.poll(drawn).toBeGreaterThan(2)
  expect(await drawn()).toBeLessThanOrEqual(12)

  // Under whatever lies over the page.
  await page.getByRole("button", { name: "الإعدادات" }).click()
  await expect(page.getByRole("dialog", { name: "الإعدادات" })).toBeVisible()
  await expect.poll(drawn).toBe(0)
  await page.keyboard.press("Escape")
  await expect.poll(drawn).toBeGreaterThan(2)

  // In a tab that is not the one in front.
  const hide = (hidden: boolean) =>
    page.evaluate((value) => {
      Object.defineProperty(document, "hidden", {
        configurable: true,
        get: () => value,
      })
      document.dispatchEvent(new Event("visibilitychange"))
    }, hidden)
  await hide(true)
  expect(await drawn()).toBe(0)
  await hide(false)
  await expect.poll(drawn).toBeGreaterThan(2)

  // Out of sight.
  const move = (by: string) =>
    page.evaluate((value) => {
      const mark = document.querySelector<SVGElement>("[data-mark]")
      if (mark) mark.style.translate = value
    }, by)
  await move("0 2000px")
  await expect.poll(drawn).toBe(0)
  await move("none")
  await expect.poll(drawn).toBeGreaterThan(2)

  await page.emulateMedia({ reducedMotion: "reduce" })
  await expect.poll(drawn).toBe(0)
  await expect(page.locator("[data-mark] path").first()).toHaveAttribute(
    "d",
    /^M-50 39\.4C/,
  )
})

test("the settings: what they hold, by keyboard, and out again", async ({
  page,
}) => {
  await enter(page)
  const opener = page.getByRole("button", { name: "الإعدادات" })
  await opener.focus()
  await page.keyboard.press("Enter")
  const settings = page.getByRole("dialog", { name: "الإعدادات" })
  await expect(settings).toBeVisible()
  await expect(settings.getByRole("button", { name: "إغلاق" })).toBeFocused()
  for (const [name, choices] of [
    ["المظهر", 3],
    ["مساعدك", 2],
  ] as const)
    await expect(
      settings.getByRole("radiogroup", { name }).getByRole("radio"),
    ).toHaveCount(choices)
  await expect(settings).toContainText("الثاني عشر")
  await expect(settings.getByRole("link")).toHaveText([
    /^الحقل/,
    "أجهزتي",
    "اشتراكي",
  ])
  // The focus goes round inside it.
  for (let i = 0; i < 9; i++) {
    await page.keyboard.press("Tab")
    expect(
      await page.evaluate(() => !!document.activeElement?.closest("dialog")),
    ).toBe(true)
  }
  await page.waitForTimeout(300)
  await page.screenshot({
    path: `.screenshots/frame-settings-${test.info().project.name}.png`,
  })
  await page.keyboard.press("Escape")
  await expect(settings).toHaveCount(0)
  await expect(opener).toBeFocused()
  await opener.click()
  await page.mouse.click(20, 20)
  await expect(settings).toHaveCount(0)
  await opener.click()
  await settings.getByRole("link", { name: "اشتراكي" }).click()
  await expect(page).toHaveURL("/plan")
  await expect(settings).toHaveCount(0)
})
