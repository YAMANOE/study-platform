// What a page turn asks of the server: the image no larger than the screen
// shows, the place once the student stays, and patience when the server says
// "too many". The stub's book is made up, and its answers are changed here.
import { randomUUID } from "node:crypto"
import { type Browser, expect, type Page, test } from "@playwright/test"

import { drawn, leaf, small } from "./leaf"
import { makeAccount, subscribe } from "./student"

test.skip(!!process.env.API_PROXY_TARGET, "needs the stub's synthetic book")

const BOOK = "**/library/books/TEST_SE1/pages"
const WIDTHS = [828, 1241]
const image = (page: Page) => page.locator("[data-leaf] [data-page-image]")

async function signUp(page: Page) {
  await makeAccount(page, `i_${randomUUID().replaceAll("-", "").slice(0, 12)}`)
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
  page.on("request", (request) => {
    const width = new URL(request.url()).searchParams.get("width")
    // The strip of the lesson's pages asks for its own small ones.
    if (width && width !== "240") asked.push(width)
  })
  return asked
}

/** The page's picture has come, at the width it is asked for now. */
const shown = (page: Page) => drawn(page)

async function open(browser: Browser, width: number, scale: number) {
  const context = await browser.newContext({
    viewport: { width, height: 844 },
    deviceScaleFactor: scale,
    reducedMotion: "reduce",
  })
  const page = await context.newPage()
  await signUp(page)
  return page
}

const held = async (page: Page, width: number) => {
  let release = () => {}
  const gate = new Promise<void>((done) => {
    release = done
  })
  await page.route(`${BOOK}/*/image?width=${width}`, async (route) => {
    await gate
    await route.fallback()
  })
  return release
}

// How many pictures a page asks for, and how wide, is in reader.spec.ts.
test("the page comes with its keys at once, and the softer print stays until the larger is here", async ({
  browser,
}) => {
  const page = await open(browser, 390, 2)
  await withWidths(page)
  const soft = await held(page, 828)
  await page.goto("/book/TEST_SE1/1")
  await expect(leaf(page)).toBeVisible()
  await page.waitForTimeout(300)
  // Nothing is pressed on a page that is not there yet.
  await expect(page.locator("[data-leaf] .rd-key")).toHaveCount(0)
  soft()
  await shown(page)
  await expect(page.locator("[data-leaf] .rd-key").first()).toBeVisible()

  const before = await image(page).getAttribute("src")
  const sharp = await held(page, 1241)
  const larger = page.waitForRequest("**/image?width=1241")
  await page.locator("[data-zoom]").click()
  await larger
  // On the screen in the meantime: the print there was, only softer.
  await expect(image(page)).toHaveAttribute("src", before ?? "")
  await expect(page.locator("[data-leaf] .rd-key").first()).toBeVisible()
  sharp()
  await expect(image(page)).not.toHaveAttribute("src", before ?? "")
  await shown(page)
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
  await page.getByRole("button", { name: "الصفحة التالية" }).click()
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
  const last = small(page) ? 3 : 4
  await turn(page, last)
  expect(saved).toEqual([])
  await page.clock.runFor(3000)
  await expect.poll(() => saved).toEqual([last])

  // Leaving the book at once says where: the next screen shows it.
  await page.getByRole("button", { name: "الصفحة السابقة" }).click()
  await expect(page).toHaveURL(`/book/TEST_SE1/${last - 1}`)
  await page.getByRole("link", { name: "رجوع إلى فهرس كتاب الطالب" }).click()
  await expect.poll(() => saved).toEqual([last, last - 1])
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
  let asked = 0
  // It can be asked for ahead, as soon as the pages before it have come.
  await page.route(`${BOOK}/3`, (route) => {
    asked += 1
    return asked === 1 ? route.fulfill(tooMany(20)) : route.fallback()
  })
  await page.goto("/book/TEST_SE1/1")
  await shown(page)
  await turn(page, 2)
  await expect.poll(() => asked).toBe(1)
  // On a computer it is the page beside this one, and on a phone the next.
  if (small(page)) await turn(page, 3)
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
  await expect(page).toHaveURL(`/book/TEST_SE1/${small(page) ? 3 : 2}`)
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
