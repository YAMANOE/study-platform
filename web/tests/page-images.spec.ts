// What a page turn asks of the server: the image no larger than the screen
// shows, the place once the student stays, and patience when the server says
// "too many". The stub's book is made up, and its answers are changed here.
import { randomUUID } from "node:crypto"
import { type Browser, expect, type Page, test } from "@playwright/test"

import { subscribe } from "./student"

test.skip(!!process.env.API_PROXY_TARGET, "needs the stub's synthetic book")

const BOOK = "**/library/books/TEST_SE1/pages"
const WIDTHS = [828, 1241]
const stage = (page: Page) => page.locator("[data-stage]")
const zoom = (page: Page, percent: number) =>
  page.getByRole("button", { name: `${percent}%` }).click()

async function signUp(page: Page) {
  await page.goto("/signup")
  await page.getByLabel("اسمك").fill("أحمد")
  await page.getByRole("radio", { name: "الثاني عشر" }).check()
  await page
    .getByLabel("اسم المستخدم")
    .fill(`i_${randomUUID().replaceAll("-", "").slice(0, 12)}`)
  await page.getByLabel("كلمة المرور", { exact: true }).fill("sunflower")
  await page.getByRole("button", { name: "أنشئ الحساب" }).click()
  await expect(page).toHaveURL("/")
  await subscribe(page)
}

/** Pages that name their widths, as the real API does. Answers what was asked. */
async function withWidths(page: Page) {
  const asked: string[] = []
  await page.route(`${BOOK}/*`, async (route) => {
    const response = await route.fetch()
    const json = await response.json()
    await route.fulfill({
      response,
      json: response.ok() ? { ...json, image_widths: WIDTHS } : json,
    })
  })
  await page.route(`${BOOK}/*/image?width=*`, async (route) => {
    const url = new URL(route.request().url())
    asked.push(url.searchParams.get("width") ?? "")
    await route.continue({ url: url.origin + url.pathname })
  })
  return asked
}

const shown = (page: Page) =>
  page.waitForFunction(() => {
    const images = [
      ...document.querySelectorAll<HTMLImageElement>("[data-stage] img"),
    ]
    return images.length > 0 && images.every((one) => one.naturalWidth > 0)
  })

/** The spots and the page's height, as parts of the screen. */
const places = (page: Page) =>
  page.evaluate(() =>
    ["[data-stage]", "[data-spot-box]", "[data-pair]"].flatMap((query) =>
      [...document.querySelectorAll(query)].map((one) => {
        const { x, y, width, height } = one.getBoundingClientRect()
        return [x, y, width, height].map(Math.round)
      }),
    ),
  )

for (const [width, scale, first, zoomed] of [
  [390, 2, "828", "1241"],
  [390, 3, "1241", "1241"],
  [1280, 1, "1241", "1241"],
] as const)
  test(`${width} px at ${scale} pixels each asks for one image of the right width`, async ({
    browser,
  }) => {
    const page = await open(browser, width, scale)
    const asked = await withWidths(page)
    await page.goto("/book/TEST_SE1/1")
    await shown(page)
    expect(asked).toEqual([first])

    await zoom(page, 200)
    await expect.poll(() => new Set(asked)).toEqual(new Set([first, zoomed]))
    await shown(page)
    // Back again: what is there already is enough.
    await zoom(page, 100)
    await shown(page)
    expect(asked).toEqual([...new Set([first, zoomed])])
    await page.context().close()
  })

async function open(browser: Browser, width: number, scale: number) {
  const context = await browser.newContext({
    viewport: { width, height: 844 },
    deviceScaleFactor: scale,
  })
  const page = await context.newPage()
  await signUp(page)
  return page
}

test("nothing moves when the image arrives, and the old one stays until the larger is here", async ({
  browser,
}) => {
  const page = await open(browser, 390, 2)
  await withWidths(page)
  let release = () => {}
  const held = async (width: number) => {
    const gate = new Promise<void>((done) => {
      release = done
    })
    await page.route(`${BOOK}/*/image?width=${width}`, async (route) => {
      await gate
      await route.fallback()
    })
  }
  await held(828)
  await page.goto("/book/TEST_SE1/1")
  await expect(page.locator("[data-spot-box]").first()).toBeAttached()
  await page.evaluate(() => document.fonts.ready)
  const before = await places(page)
  release()
  await shown(page)
  expect(await places(page)).toEqual(before)
  expect(before.length).toBeGreaterThan(3)

  await held(1241)
  const larger = page.waitForRequest("**/image?width=1241")
  await zoom(page, 200)
  await larger
  // On the screen in the meantime: the print there was, only softer.
  await shown(page)
  const waiting = await places(page)
  release()
  await expect(stage(page).locator("img").first()).toHaveAttribute(
    "src",
    /width=1241$/,
  )
  await shown(page)
  expect(await places(page)).toEqual(waiting)
  // Every piece keeps the page's own shape.
  const off = await stage(page).evaluate((node) => {
    const { width } = node.getBoundingClientRect()
    return [...node.querySelectorAll("img")].map((one) => {
      const box = one.getBoundingClientRect()
      return Math.abs(box.height - (width * 1400) / 1000)
    })
  })
  expect(Math.max(...off)).toBeLessThan(1)
  await page.context().close()
})

const placesSaved = (page: Page) => {
  const saved: number[] = []
  page.on("request", (request) => {
    if (request.url().endsWith("/practice/book-place"))
      saved.push(request.postDataJSON().page)
  })
  return saved
}
const turn = async (page: Page, to: number) => {
  await page.getByRole("link", { name: "الصفحة التالية" }).first().click()
  await expect(page).toHaveURL(`/book/TEST_SE1/${to}`)
}

test("a page turned past is not saved as the place, and one stayed on is", async ({
  page,
}) => {
  await signUp(page)
  const saved = placesSaved(page)
  await page.clock.install()
  await page.goto("/book/TEST_SE1/1")
  await shown(page)
  await turn(page, 2)
  await turn(page, 3)
  expect(saved).toEqual([])
  await page.clock.runFor(1600)
  await expect.poll(() => saved).toEqual([3])

  // Leaving the book at once says where: the next screen shows it.
  await page.getByRole("link", { name: "الصفحة السابقة" }).first().click()
  await expect(page).toHaveURL("/book/TEST_SE1/2")
  await page.getByRole("link", { name: "رجوع" }).click()
  await expect.poll(() => saved).toEqual([3, 2])
})

test("closing the tab, or turning to another app, saves the page on the screen", async ({
  page,
}) => {
  await signUp(page)
  const saved = placesSaved(page)
  await page.clock.install()
  await page.goto("/book/TEST_SE1/2")
  await shown(page)
  await page.evaluate(() => {
    Object.defineProperty(document, "visibilityState", { value: "hidden" })
    document.dispatchEvent(new Event("visibilitychange"))
  })
  await expect.poll(() => saved).toEqual([2])
})

const NOTE = "فتحت صفحات كثيرة بسرعة. انتظر قليلًا، وتظهر الصفحة وحدها."
const tooMany = (seconds: number) => ({
  status: 429,
  headers: { "Retry-After": String(seconds) },
  json: { detail: "Too many requests" },
})

test("a page refused for turning too fast opens by itself when the server says", async ({
  page,
}) => {
  await signUp(page)
  await page.clock.install()
  await page.goto("/book/TEST_SE1/1")
  await shown(page)
  let asked = 0
  // The page after was read along with this one, so the one after that.
  await page.route(`${BOOK}/3`, (route) => {
    asked += 1
    return asked === 1 ? route.fulfill(tooMany(20)) : route.fallback()
  })
  await turn(page, 2)
  await expect.poll(() => asked).toBe(1)
  await page.getByRole("link", { name: "الصفحة التالية" }).first().click()
  await page.clock.runFor(1100)
  await expect(page.getByText("جارٍ التحميل…")).toBeVisible()
  await expect(page.locator("[data-too-fast]")).toHaveCount(0)
  await page.clock.runFor(3500)
  await expect(page.locator("[data-too-fast]")).toHaveText(NOTE)
  await page.screenshot({
    path: `.screenshots/book-too-fast-${test.info().project.name}.png`,
  })
  expect(asked).toBe(1)

  await page.clock.runFor(17_000)
  await expect(page).toHaveURL("/book/TEST_SE1/3")
  await shown(page)
  await expect(page.locator("[data-too-fast]")).toHaveCount(0)
  await expect(page.getByText(/لم تُفتح الصفحة|لم تصل/)).toHaveCount(0)
  expect(asked).toBe(2)
})

test("an image refused for asking too often comes by itself, and nothing is called broken", async ({
  page,
}) => {
  await signUp(page)
  await page.clock.install()
  let asked = 0
  await page.route(`${BOOK}/1/image`, (route) => {
    asked += 1
    // The page's own request, and the question why it failed.
    return asked <= 2 ? route.fulfill(tooMany(10)) : route.fallback()
  })
  await page.goto("/book/TEST_SE1/1")
  await expect.poll(() => asked).toBe(2)
  await page.clock.runFor(3500)
  await expect(page.locator("[data-too-fast]")).toHaveText(NOTE)
  await expect(page.getByText(/لم تصل صورة الصفحة/)).toHaveCount(0)

  await page.clock.runFor(7000)
  await shown(page)
  await expect(page.locator("[data-too-fast]")).toHaveCount(0)
  expect(asked).toBe(3)
})
