import { randomUUID } from "node:crypto"
import { type Browser, expect, type Page, test } from "@playwright/test"

import { leave, screen } from "./explain"
import { smallTargets } from "./keys"
import { drawn, expectOpen, layer, leaf, openPages, small } from "./leaf"
import { makeAccount, subscribe } from "./student"

// The open book (board J96, D267): how it turns, what it sounds like, how it
// grows, and where its keys stand. Everything here is the made-up book in
// synthetic-book.mjs, whose pages 1 to 6 are there, and 20.
test.skip(!!process.env.API_PROXY_TARGET, "needs the stub's synthetic book")

const BOOK = "/book/TEST_SE1"

async function enter(page: Page, path: string, grade: 11 | 12 = 12) {
  await makeAccount(
    page,
    `o_${randomUUID().replaceAll("-", "").slice(0, 12)}`,
    { grade },
  )
  await expect(page).toHaveURL("/")
  await subscribe(page)
  await page.goto(path)
  await drawn(page)
}
const step = (page: Page, name: "التالية" | "السابقة") =>
  page.getByRole("button", { name: `الصفحة ${name}`, exact: true })
const field = (page: Page) => page.getByLabel("رقم الصفحة")
const spread = async (page: Page) => {
  const box = await page.locator("[data-spread]").boundingBox()
  if (!box) throw new Error("no book on the screen")
  return box
}
const turning = (page: Page) => page.locator("[data-turning]")
/** What lies open around this page: two on a computer, and one on a phone. */
const around = (page: Page, number: number) =>
  small(page)
    ? String(number)
    : [number - (number % 2), number - (number % 2) + 1]
        .filter((one) => one > 0)
        .join()

/** Every sound that is played is one source of the Web Audio API. */
const hearing = (page: Page) =>
  page.addInitScript(() => {
    const heard = { machines: 0, sounds: 0 }
    Object.assign(window, { heard })
    const Real = window.AudioContext
    window.AudioContext = class extends Real {
      constructor() {
        super()
        heard.machines += 1
      }
      createBufferSource() {
        heard.sounds += 1
        return super.createBufferSource()
      }
    }
  })
const heard = (page: Page) =>
  page.evaluate(
    () =>
      (window as unknown as { heard: { machines: number; sounds: number } })
        .heard,
  )

/** Presses on the page at a part of the book, and pulls by a part of its width. */
async function pull(
  page: Page,
  from: number,
  by: number,
  { down = 0.5, steps = 12, hold = false, rest = 120 } = {},
) {
  const { x, y, width, height } = await spread(page)
  const tall = Math.min(height, 700)
  await page.mouse.move(x + width * from, y + tall * down)
  await page.mouse.down()
  await page.mouse.move(x + width * (from + by), y + tall * down - 20, {
    steps,
  })
  // Held still for a moment, so that it is the place that counts and no flick.
  await page.waitForTimeout(rest)
  if (!hold) await page.mouse.up()
}

test("the whole screen: the book, one line, and no panel beside it", async ({
  page,
}) => {
  await enter(page, `${BOOK}/3`)
  await expectOpen(page, around(page, 3))
  await expect(page.locator(".fr-side, .fr-bar, .fr-gear")).toHaveCount(0)
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("درس تجريبي")
  await expect(field(page)).toHaveValue("13")
  await expect(page.getByText("من 50", { exact: true })).toBeVisible()
  const bar = await page.locator(".rd-top").boundingBox()
  expect(bar?.y).toBe(0)
  expect(bar?.height).toBeLessThanOrEqual(49)
  // One key of the assistant: at the corner, or in the line at the foot.
  const mark = page.locator("[data-assistant]")
  await expect(mark).toHaveCount(1)
  const box = await mark.boundingBox()
  const window = page.viewportSize()
  if (!box || !window) throw new Error("no assistant")
  expect(box.x).toBeLessThan(40)
  expect(box.y + box.height).toBeGreaterThan(window.height - 40)
  if (small(page))
    await expect(page.locator(".rd-foot [data-assistant]")).toBeVisible()
  expect(
    await page.evaluate(
      () => document.documentElement.scrollWidth - innerWidth,
    ),
  ).toBeLessThanOrEqual(0)
})

test("forward is to the left: pulled past the middle it goes over, and short of it falls back", async ({
  page,
}) => {
  test.skip(small(page), "a phone is swiped, below")
  await enter(page, `${BOOK}/3`)
  // The left page, pulled to the right: the sheet goes forward.
  await pull(page, 0.1, 0.2, { hold: true })
  await expect(turning(page)).toHaveAttribute("data-turning", "on")
  await page.mouse.up()
  await expectOpen(page, "2,3")
  await expect(page).toHaveURL(`${BOOK}/3`)

  await pull(page, 0.1, 0.5)
  await expectOpen(page, "4,5")
  await expect(page).toHaveURL(`${BOOK}/4`)
  // The right page is pulled to the left, and the book goes back.
  await pull(page, 0.9, -0.25, { hold: true })
  await expect(turning(page)).toHaveAttribute("data-turning", "back")
  await page.mouse.up()
  await expectOpen(page, "4,5")
  await pull(page, 0.9, -0.5)
  await expectOpen(page, "2,3")
  await expect(page).toHaveURL(`${BOOK}/3`)
  // Taken from the middle of a page too, and a pull is no press: nothing grew.
  await pull(page, 0.3, 0.4)
  await expectOpen(page, "4,5")
  expect(page.url()).not.toContain("view=")
  // The left page cannot be pulled outwards.
  await pull(page, 0.3, -0.2)
  await expectOpen(page, "4,5")
})

test("the sheet follows the hand, and shows the real next page on its back", async ({
  page,
}) => {
  test.skip(small(page), "one page has nothing printed behind it")
  await enter(page, `${BOOK}/3`)
  // What waits beneath is drawn before he takes the sheet.
  await expect(page.locator('[data-sheet="4"] [data-settled]')).toBeAttached()
  await pull(page, 0.05, 0.5, { down: 0.95, hold: true })
  const back = page.locator('[data-turn="back"]')
  await expect(back).toHaveAttribute("data-sheet", "4")
  await expect(page.locator('[data-turn="under"]')).toHaveAttribute(
    "data-sheet",
    "5",
  )
  await expect(page.locator('[data-turn="lift"]')).toHaveAttribute(
    "data-sheet",
    "3",
  )
  const held = await back.locator(".rd-in").boundingBox()
  const { x, width } = await spread(page)
  // Half way: its outer corner is where the hand is, a little over the spine.
  await page.mouse.move(x + width * 0.6, 500, { steps: 4 })
  const moved = await back.locator(".rd-in").boundingBox()
  expect(moved).not.toEqual(held)
  await page.mouse.up()
  await expectOpen(page, "4,5")
  await expect(page.locator("[data-turn]")).toHaveCount(0)
})

test("a flick is enough", async ({ page }) => {
  test.skip(small(page), "a phone is swiped, below")
  await enter(page, `${BOOK}/3`)
  // As fast as a hand, however slow the machine: six moves, 8 ms apart.
  await page.locator("[data-spread]").evaluate(async (book) => {
    const { x, y, width } = book.getBoundingClientRect()
    const send = (type: string, by: number) =>
      (
        document.elementFromPoint(x + width * 0.1, y + 300) ?? book
      ).dispatchEvent(
        new PointerEvent(type, {
          pointerId: 1,
          isPrimary: true,
          bubbles: true,
          cancelable: true,
          clientX: x + width * 0.1 + by,
          clientY: y + 300,
        }),
      )
    send("pointerdown", 0)
    for (let at = 1; at <= 6; at += 1) {
      await new Promise((done) => setTimeout(done, 8))
      send("pointermove", 22 * at)
    }
    send("pointerup", 132)
  })
  await expectOpen(page, "4,5")
})

test("a phone: one page, swiped to the right for the next, and up and down still scrolls", async ({
  page,
}) => {
  test.skip(!small(page), "a phone's")
  await enter(page, `${BOOK}/3`)
  const line = await page.context().newCDPSession(page)
  const touch = (type: string, x = 0, y = 0) =>
    line.send("Input.dispatchTouchEvent", {
      type: type as "touchStart",
      touchPoints: type === "touchEnd" ? [] : [{ x, y }],
    })
  const swipe = async (from: number, to: number, slow = false) => {
    await touch("touchStart", from, 500)
    for (let at = 1; at <= 8; at += 1) {
      await touch("touchMove", from + ((to - from) * at) / 8, 500 - at)
      await page.waitForTimeout(16)
    }
    if (slow) await page.waitForTimeout(150)
    await touch("touchEnd")
  }
  await swipe(40, 300)
  await expectOpen(page, "4")
  await expect(page).toHaveURL(`${BOOK}/4`)
  await swipe(330, 60)
  await expectOpen(page, "3")
  // Less than a third of the page, and slowly: it falls back.
  await swipe(100, 170, true)
  await expectOpen(page, "3")
  await expect(page).toHaveURL(`${BOOK}/3`)

  await page.goto(`${BOOK}/4`)
  await drawn(page)
  await touch("touchStart", 200, 600)
  for (let at = 1; at <= 8; at += 1) {
    await touch("touchMove", 200, 600 - 30 * at)
    await page.waitForTimeout(16)
  }
  await touch("touchEnd")
  await expect.poll(() => page.evaluate(() => scrollY)).toBeGreaterThan(60)
  await expectOpen(page, "4")
})

test("the keys, the keyboard, the number and the drawer turn it, and each saves the place", async ({
  page,
}) => {
  await enter(page, `${BOOK}/1`)
  /** It turns as the hand turns it, and the server hears where he stayed. */
  const turns = async (act: () => Promise<void>, to: number) => {
    const saved = page.waitForRequest(
      (request) =>
        request.url().endsWith("/practice/book-place") &&
        request.postDataJSON().page === to,
    )
    const seen = page.waitForSelector("[data-turning]", { state: "attached" })
    await act()
    await seen
    await expect(page).toHaveURL(`${BOOK}/${to}`)
    await expectOpen(page, around(page, to))
    await expect(field(page)).toHaveValue(String(to + 10))
    await saved
  }
  await turns(() => step(page, "التالية").click(), 2)
  // The book is read to the left.
  await turns(() => page.keyboard.press("ArrowLeft"), small(page) ? 3 : 4)
  await turns(() => page.keyboard.press("ArrowRight"), small(page) ? 2 : 3)
  // A computer of his may write the digits of Arabic.
  await turns(async () => {
    await field(page).fill("١٦")
    await field(page).press("Enter")
  }, 6)
  await turns(async () => {
    await page.getByRole("button", { name: "الصفحات" }).click()
    const drawer = page.getByRole("complementary", { name: "الصفحات" })
    await expect(drawer.locator("[data-lessons]")).toHaveText("درس تالٍ")
    await drawer.locator("[data-lessons]").click()
    await drawer.getByRole("button", { name: "درس تجريبي" }).click()
    await expect(drawer.locator("[data-to]")).toHaveCount(5)
    await drawer.getByRole("button", { name: "صفحة 11" }).click()
    await expect(drawer).toHaveCount(0)
  }, 1)
  await turns(() => step(page, "التالية").click(), 2)
  // Where he opened it is one press away.
  await turns(
    () => page.getByRole("button", { name: "ارجع إلى مكاني" }).click(),
    1,
  )
  // The browser's own way back turns it too.
  await page.goBack()
  await expect(page).toHaveURL(`${BOOK}/2`)
  await expectOpen(page, around(page, 2))
})

test("pressed again on the way, no page is lost", async ({ page }) => {
  await enter(page, `${BOOK}/1`)
  await step(page, "التالية").click()
  await expect(turning(page)).toBeAttached()
  await step(page, "التالية").click()
  await step(page, "التالية").click()
  const to = small(page) ? 4 : 6
  await expect(page).toHaveURL(`${BOOK}/${to}`)
  await expectOpen(page, small(page) ? "4" : "6,7")
})

test("the first page, and the last one that is prepared", async ({ page }) => {
  await enter(page, `${BOOK}/1`)
  await expectOpen(page, "1")
  await expect(page.locator("[data-step=previous]")).toHaveAttribute(
    "aria-disabled",
    "true",
  )
  if (!small(page)) {
    // The first page stands at the left, and no sheet lies before it.
    const book = await spread(page)
    const first = await leaf(page).boundingBox()
    expect(first?.x).toBeCloseTo(book.x, 0)
    await pull(page, 0.9, -0.5)
    await expectOpen(page, "1")
  }
  await page.keyboard.press("ArrowRight")
  await expectOpen(page, "1")

  await field(page).fill("16")
  await field(page).press("Enter")
  await expectOpen(page, small(page) ? "6" : "6,7")
  if (!small(page))
    await expect(page.getByText("صفحة 17 غير مجهّزة بعد.")).toBeVisible()
  await step(page, "التالية").click()
  await expect(page.getByText("الصفحة التالية غير مجهّزة بعد.")).toBeVisible()
  await expect(page).toHaveURL(`${BOOK}/6`)
  for (const [wanted, said] of [
    ["25", "صفحة 25 غير مجهّزة بعد."],
    ["999", "الكتاب من صفحة 11 إلى 50."],
  ]) {
    await field(page).fill(wanted)
    await field(page).press("Enter")
    await expect(page.getByText(said)).toBeVisible()
    await expect(field(page)).toHaveValue("16")
  }
})

test("a turn is heard only after a press, and the key for it is remembered", async ({
  page,
}) => {
  await hearing(page)
  await enter(page, `${BOOK}/1`)
  expect(await heard(page)).toEqual({ machines: 0, sounds: 0 })
  await step(page, "التالية").click()
  await expectOpen(page, around(page, 2))
  const first = await heard(page)
  expect(first.machines).toBe(1)
  expect(first.sounds).toBeGreaterThan(0)

  const sound = page.getByRole("switch", { name: "صوت قلب الصفحة" })
  await expect(sound).toBeChecked()
  await sound.click()
  await expect(sound).not.toBeChecked()
  const muted = (await heard(page)).sounds
  await step(page, "التالية").click()
  await expectOpen(page, small(page) ? "3" : "4,5")
  expect((await heard(page)).sounds).toBe(muted)

  // This device keeps it, and then nothing that makes a sound is even made.
  await page.reload()
  await drawn(page)
  await expect(sound).not.toBeChecked()
  await step(page, "السابقة").click()
  await expectOpen(page, "2,3".slice(0, small(page) ? 1 : 3))
  expect(await heard(page)).toEqual({ machines: 0, sounds: 0 })
  await sound.click()
  await step(page, "السابقة").click()
  await expectOpen(page, "1")
  expect((await heard(page)).sounds).toBeGreaterThan(0)
})

test("with less motion the page only changes, and is still heard", async ({
  page,
}) => {
  await hearing(page)
  await page.emulateMedia({ reducedMotion: "reduce" })
  await enter(page, `${BOOK}/1`)
  await page.evaluate(() => {
    const book = document.querySelector("[data-spread]") as HTMLElement
    Object.assign(window, { turned: 0 })
    new MutationObserver(() => {
      if (book.hasAttribute("data-turning"))
        (window as unknown as { turned: number }).turned += 1
    }).observe(book, { attributes: true })
  })
  await step(page, "التالية").click()
  await expectOpen(page, around(page, 2))
  expect((await heard(page)).sounds).toBe(1)
  if (!small(page)) {
    await pull(page, 0.1, 0.4)
    await expectOpen(page, "4,5")
    await expect(page).toHaveURL(`${BOOK}/4`)
  }
  expect(
    await page.evaluate(() => (window as unknown as { turned: number }).turned),
  ).toBe(0)
})

test("«تكبير»: the print grows, its keys are in words, and it still turns", async ({
  page,
}) => {
  await enter(page, `${BOOK}/3`)
  const width = async () => (await leaf(page).boundingBox())?.width ?? 0
  const before = await width()
  const zoom = page.locator("[data-zoom]")
  await expect(zoom).toHaveAccessibleName("تكبير")
  await zoom.click()
  await expect(page).toHaveURL(`${BOOK}/3?view=larger`)
  await drawn(page)
  await expectOpen(page, "3")
  // From 13 pixels to 21 on a computer, and by half on a phone.
  await expect
    .poll(async () => (await width()) / before)
    .toBeGreaterThan(small(page) ? 1.45 : 1.55)
  const rest = leaf(page).locator('[data-rest$="/pr1.q1"] button')
  await expect(rest.nth(1)).toHaveText("إظهار الحل")
  await step(page, "التالية").click()
  await expectOpen(page, "4")
  await expect(page).toHaveURL(`${BOOK}/4?view=larger`)
  await zoom.click()
  await expect(page).toHaveURL(`${BOOK}/4`)
  await expectOpen(page, around(page, 4))

  // A press on the paper does the same, and the browser's way back undoes it.
  const box = await leaf(page).boundingBox()
  if (!box) throw new Error("no page")
  await page.mouse.click(box.x + box.width / 2, box.y + 12)
  await expect(page).toHaveURL(`${BOOK}/4?view=larger`)
  await page.goBack()
  await expectOpen(page, around(page, 4))
})

/** What a question with a solution has: four keys. Without one it has two. */
const PAGES: [
  book: string,
  page: number,
  pairs: string[],
  helped: string[],
  more: number,
][] = [
  // Two parts of an example, and the four keys at its end.
  ["TEST_SE1", 1, ["ex1.q1", "ex1.q2", "pr1.a", "pr1.b", "ex2"], [], 3],
  // The rest of an example has its keys where it began.
  ["TEST_SE1", 2, ["pr1"], [], 3],
  ["TEST_SE1", 3, ["pr1.q1", "pr1.q2"], ["pr1.q1", "pr1.q2"], 0],
  [
    "TEST_SE1",
    4,
    Array.from({ length: 23 }, (_, at) => `pr1.q${at + 1}`),
    Array.from({ length: 23 }, (_, at) => `pr1.q${at + 1}`),
    0,
  ],
  ["TEST_SE1", 5, ["ex1", "pr1.a", "ex2.q1", "ex2.q2", "ex2.q3"], [], 7],
  ["TEST_SE1", 6, ["q1", "pr1.a", "pr1.b"], ["pr1.a", "pr1.b"], 0],
  ["TEST_H11", 2, ["q1.a", "q1.b"], [], 0],
  ["TEST_H11", 3, ["q1", "q2", "ex1"], [], 3],
  [
    "TEST_H11",
    4,
    ["pr1.q1", "pr1.q2", "pr1.q3", "pr1.q4", "pr1.q5", "pr1.q6", "q7"],
    [],
    0,
  ],
]

/** Page 4 with a solution under each of its 23 questions: as dense as it gets. */
const solveAll = (page: Page) =>
  page.route("**/library/books/TEST_SE1/pages/4", async (route) => {
    const response = await route.fetch()
    const json = await response.json()
    for (const one of json.elements)
      if (one.type === "question")
        one.solution = { source: "platform", result: "$1$", steps: [] }
    await route.fulfill({ response, json })
  })

for (const larger of [false, true])
  for (const [book, number, pairs, helped, more] of PAGES)
    test(`${book} ${number}${larger ? " larger" : ""}: every key in sight, on no print and on no other`, async ({
      page,
    }) => {
      await solveAll(page)
      await enter(
        page,
        `/book/${book}/${number}${larger ? "?view=larger" : ""}`,
        book === "TEST_H11" ? 11 : 12,
      )
      const { least, ...found } = await layer(page, number)
      expect({ ...found, pairs: found.pairs.sort() }).toEqual({
        pairs: [...pairs].sort(),
        helped,
        keys: 2 * (pairs.length + helped.length) + more,
        onPrint: [],
        overlapping: [],
        outside: 0,
        sideways: 0,
      })
      if (small(page))
        // The eye sees 32, and the thumb meets 44.
        expect(await smallTargets(page, "[data-shown] .rd-key")).toEqual([])
      else {
        expect(least[0]).toBeGreaterThanOrEqual(26)
        expect(least[1]).toBeGreaterThanOrEqual(24)
      }
      await page.screenshot({
        path: `.screenshots/reader-${book}-${number}${larger ? "-larger" : ""}-${test.info().project.name}.png`,
        fullPage: true,
      })
    })

test("every key of the lines around the page is 44 on a phone", async ({
  page,
}) => {
  test.skip(!small(page), "a phone's")
  await enter(page, `${BOOK}/2`)
  await step(page, "التالية").click()
  await expectOpen(page, "3")
  expect(
    await smallTargets(
      page,
      ".rd-top a, .rd-top button, .rd-foot button, .rd-float > *",
    ),
  ).toEqual([])
  // The narrowest phones hold all of it too.
  await page.setViewportSize({ width: 360, height: 740 })
  for (const number of [1, 3, 5]) {
    await page.goto(`${BOOK}/${number}`)
    const { onPrint, overlapping, outside, sideways } = await layer(
      page,
      number,
    )
    expect({ onPrint, overlapping, outside, sideways }).toEqual({
      onPrint: [],
      overlapping: [],
      outside: 0,
      sideways: 0,
    })
  }
})

test("the key of what was pressed opens exactly that, and comes back to it", async ({
  page,
}) => {
  await enter(page, `${BOOK}/5`)
  const keys = leaf(page)
  // The second part of an example, by its own keys.
  const sheet = keys.locator('[data-pair$="/ex2.q2"] [data-open=sheet]')
  await sheet.click()
  await expect(page).toHaveURL(`${BOOK}/5?mathlab=ex2.q2`)
  await expect(screen(page).locator("header")).toContainText("الفرع 2")
  await leave(page)
  await expect(sheet).toBeFocused()
  await page.goto(`${BOOK}/3`)
  await drawn(page)
  // On the page beside the one in the address, too.
  const beside = small(page) ? "pr1.q2" : "pr1"
  await page
    .locator(`[data-shown] [data-pair$="/${beside}"] [data-open=video]`)
    .click()
  await expect(page).toHaveURL(
    small(page) ? `${BOOK}/3?video=pr1.q2` : `${BOOK}/2?video=pr1`,
  )
  await leave(page)
  await expectOpen(page, around(page, 3))
})

test("after an example: covered steps, the book's own question, and on", async ({
  page,
}) => {
  await enter(page, `${BOOK}/5`)
  const end = leaf(page).locator('[data-ends$="/ex1"]')
  await expect(end.getByRole("button")).toHaveText([
    "ادرسه لحالك",
    "حلّ لحالك",
    "جرّب «أتحقّق»",
    "كمّل الدرس",
  ])
  const covers = page.locator("[data-covered]:not([data-off])")
  await end.getByRole("button", { name: "ادرسه لحالك" }).click()
  await expect(covers).toHaveCount(2)
  await expect(page.getByText(/^غطّينا خطوات الحل/)).toBeVisible()
  // One after the other, and the last one ends it.
  const reveal = page.locator("[data-next]")
  await expect(reveal).toHaveCount(1)
  await reveal.click()
  await expect(covers).toHaveCount(1)
  await reveal.click()
  await expect(covers).toHaveCount(0)
  await expect(
    end.getByRole("button", { name: "ادرسه لحالك" }),
  ).toHaveAttribute("aria-pressed", "false")
  await end.getByRole("button", { name: "ادرسه لحالك" }).click()
  await page.getByRole("button", { name: "تراجع" }).click()
  await expect(covers).toHaveCount(0)

  await end.getByRole("button", { name: "جرّب «أتحقّق»" }).click()
  await expect(leaf(page).locator('[data-zone$="/pr1.a"]')).toHaveAttribute(
    "data-on",
    "true",
  )
  await expect(
    leaf(page).locator('[data-pair$="/pr1.a"] [data-open=video]'),
  ).toBeFocused()
  await end.getByRole("button", { name: /^كمّل الدرس/ }).click()
  await expect(
    leaf(page).locator('[data-pair$="/ex2.q1"] [data-open=video]'),
  ).toBeFocused()
  await end.getByRole("button", { name: /^حلّ لحالك/ }).click()
  await expect(page).toHaveURL(`${BOOK}/5?mathlab=ex1`)
})

test("an example over two pages says where it goes on and where it began", async ({
  page,
}) => {
  await enter(page, `${BOOK}/1`)
  await page.getByRole("button", { name: "يكمل في صفحة 12" }).click()
  await expect(page).toHaveURL(`${BOOK}/2`)
  // The two pages of the example face each other, held by one line.
  await expectOpen(page, small(page) ? "2" : "1,2")
  if (!small(page))
    await expect(page.locator("[data-spine]")).toHaveAttribute(
      "data-spine",
      "TEST_SE1/p001/ex2",
    )
  await expect(page.getByText("تتمة مثال 2")).toBeVisible()
  await page.getByRole("button", { name: "بدايته في صفحة 11" }).click()
  await expectOpen(page, small(page) ? "1" : "1,2")
  await expect(
    page.locator('[data-shown] [data-pair$="p001/ex2"] [data-open=video]'),
  ).toBeFocused()
})

test("a book with no places for its questions is shown and turned, without keys", async ({
  page,
}) => {
  await page.route("**/library/books/TEST_SE1/pages/*", async (route) => {
    const response = await route.fetch()
    if (!response.ok()) return route.fulfill({ response })
    const json = await response.json()
    await route.fulfill({
      response,
      json: { ...json, layout: null, elements: [], relations: [] },
    })
  })
  const broken: string[] = []
  page.on("pageerror", ({ message }) => broken.push(message))
  await enter(page, `${BOOK}/2`)
  await expect(page.locator("[data-shown] .rd-key")).toHaveCount(0)
  await expect(page.locator(".rd-legend")).toHaveCount(0)
  if (small(page)) {
    // The page is still one whole picture.
    await expect(page.locator("[data-shown] .rd-slice")).toHaveCount(1)
    await step(page, "التالية").click()
    await expectOpen(page, "3")
  } else {
    await pull(page, 0.1, 0.5)
    await expectOpen(page, "4,5")
  }
  expect(broken).toEqual([])
})

test("dark: the lines are dark, and the page and its keys stay as on paper", async ({
  page,
}) => {
  await enter(page, `${BOOK}/3`)
  const colour = (query: string) =>
    page
      .locator(query)
      .first()
      .evaluate((one) => getComputedStyle(one).backgroundColor)
  const key = await colour("[data-shown] .rd-key")
  const switched = page.getByRole("switch", { name: "الوضع الداكن" })
  await switched.click()
  await expect(switched).toBeChecked()
  await page.mouse.move(0, 0)
  await expect.poll(() => colour(".app-root")).toBe("rgb(11, 26, 51)")
  expect(await colour(".rd-top")).toBe("rgb(19, 39, 74)")
  expect(await colour("[data-shown] [data-page]")).toBe("rgb(255, 255, 255)")
  expect(await colour("[data-shown] .rd-key")).toBe(key)
  await page.screenshot({
    path: `.screenshots/reader-dark-${test.info().project.name}.png`,
  })
})

const WIDTHS = [240, 828, 1241]
async function asks(browser: Browser, width: number, scale: number) {
  const context = await browser.newContext({
    viewport: { width, height: 844 },
    deviceScaleFactor: scale,
  })
  const page = await context.newPage()
  const asked: string[] = []
  await page.route("**/library/books/TEST_SE1/pages/*", async (route) => {
    const response = await route.fetch()
    if (!response.ok()) return route.fulfill({ response })
    const json = await response.json()
    await route.fulfill({ response, json: { ...json, image_widths: WIDTHS } })
  })
  page.on("request", (request) => {
    const found = request.url().match(/pages\/(\d+)\/image\?width=(\d+)/)
    if (found) asked.push(`${found[1]}:${found[2]}`)
  })
  return { page, asked, context }
}

for (const [width, scale, pixels] of [
  [1280, 1, 828],
  [1280, 2, 1241],
  [390, 2, 828],
] as const)
  test(`${width} at ${scale}: no wider pictures than are shown, each once, and the pages around after them`, async ({
    browser,
  }) => {
    const { page, asked, context } = await asks(browser, width, scale)
    await enter(page, `${BOOK}/3`)
    const phone = width < 861
    const shown = phone ? [3] : [2, 3]
    const near = phone ? [2, 4] : [1, 4, 5]
    await expect
      .poll(() => [...asked].sort())
      .toEqual([...shown, ...near].map((one) => `${one}:${pixels}`).sort())
    expect(asked.slice(0, shown.length).sort()).toEqual(
      shown.map((one) => `${one}:${pixels}`),
    )
    // Turned, those that were waiting are asked for no second time.
    await step(page, "التالية").click()
    await expectOpen(page, phone ? "4" : "4,5")
    await page.waitForTimeout(600)
    expect([...asked].sort()).toEqual([...new Set(asked)].sort())
    await context.close()
  })

test("the corner lifts under the mouse, and lies down again", async ({
  page,
}) => {
  test.skip(small(page), "a mouse's")
  await enter(page, `${BOOK}/3`)
  const { x, y } = await spread(page)
  await page.mouse.move(x + 60, y + 90)
  await page.mouse.move(x + 20, y + 20, { steps: 3 })
  await expect(turning(page)).toBeAttached()
  await page.mouse.move(x + 300, y + 300, { steps: 3 })
  await expect(turning(page)).toHaveCount(0)
  expect(await openPages(page)).toBe("2,3")
})
