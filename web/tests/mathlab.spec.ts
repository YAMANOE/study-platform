import { randomUUID } from "node:crypto"
import { type CDPSession, expect, type Page, test } from "@playwright/test"

import type { SheetDraft } from "../src/components/mathlab"

import { leave } from "./explain"
import { makeAccount } from "./student"

// The sheet on its own page, /dev/mathlab. That page is not in the production
// build, so it is opened on the second site of playwright.config.ts.
const WEB_PORT = Number(process.env.WEB_PORT ?? 4199)
const DEMO = `http://localhost:${WEB_PORT + 1}`

type Pointer = "mouse" | "pen" | "touch"
type At = [x: number, y: number]

const ink = (page: Page) => page.getByRole("img", { name: "ورقة الحل" })
const tool = (page: Page, name: string) =>
  page.getByRole("button", { name, exact: true })
const setSave = (page: Page, state: string) =>
  page.evaluate(
    (detail) => dispatchEvent(new CustomEvent("demo-save", { detail })),
    state,
  )
const calls = (page: Page) =>
  page
    .locator("output[data-calls]")
    .getAttribute("data-calls")
    .then((count) => Number(count))
const draft = async (page: Page): Promise<SheetDraft> =>
  JSON.parse((await page.locator("output[data-calls]").textContent()) ?? "")
/** After the pause that ends every change. */
const settled = async (page: Page) => {
  await page.waitForTimeout(800)
  return draft(page)
}
const scrolled = (page: Page) =>
  page.evaluate(() => [
    document.querySelector("[data-sheet]")?.scrollTop,
    window.scrollY,
  ])

/** Real input events of each kind, on points given as shares of the paper's width. */
async function hand(page: Page) {
  const cdp: CDPSession = await page.context().newCDPSession(page)
  // Measured once for each stroke and each second finger: they are told from
  // a resting hand and a pause by time, which a slow machine must not add to.
  let box: { x: number; y: number; width: number } | null = null
  const place = async ([x, y]: At) => {
    box ??= await ink(page).boundingBox()
    if (!box) throw new Error("no paper")
    return {
      x: box.x + 1 + x * (box.width - 2),
      y: box.y + 1 + y * (box.width - 2),
    }
  }
  const touch = async (type: string, points: At[]) => {
    if (type !== "touchStart") box = null
    const touchPoints = []
    for (const [id, one] of points.entries())
      touchPoints.push({ ...(await place(one)), id })
    await cdp.send("Input.dispatchTouchEvent", {
      type: type as "touchStart",
      touchPoints,
    })
  }
  const press = async (type: string, at: At, pointer: Pointer, force: number) =>
    cdp.send("Input.dispatchMouseEvent", {
      type: type as "mousePressed",
      ...(await place(at)),
      button: "left",
      buttons: type === "mouseReleased" ? 0 : 1,
      clickCount: 1,
      pointerType: pointer === "pen" ? "pen" : "mouse",
      force,
    })
  const draw = async (pointer: Pointer, points: At[]) => {
    box = null
    if (pointer === "touch") {
      await touch("touchStart", [points[0]])
      for (const at of points.slice(1)) await touch("touchMove", [at])
      return touch("touchEnd", [])
    }
    await press("mousePressed", points[0], pointer, 0.2)
    for (const [index, at] of points.entries())
      await press(
        "mouseMoved",
        at,
        pointer,
        0.2 + (0.6 * index) / points.length,
      )
    return press("mouseReleased", points[points.length - 1], pointer, 0)
  }
  return { touch, press, draw }
}

const line = (from: At, to: At, steps = 12): At[] =>
  Array.from({ length: steps + 1 }, (_, i) => [
    from[0] + ((to[0] - from[0]) * i) / steps,
    from[1] + ((to[1] - from[1]) * i) / steps,
  ])

/** Whether there is ink near a point of the paper. */
const inked = (page: Page, at: At) =>
  ink(page).evaluate((paper, [x, y]) => {
    const width = paper.clientWidth
    return [...paper.querySelectorAll("canvas")].some((canvas) => {
      const ratio = canvas.width / canvas.clientWidth
      const top = y * width - canvas.offsetTop
      if (!canvas.width || top < 0 || top > canvas.clientHeight) return false
      const { data } = canvas
        .getContext("2d")!
        .getImageData(
          (x * width - 3) * ratio,
          (top - 3) * ratio,
          6 * ratio,
          6 * ratio,
        )
      return data.some((value, index) => index % 4 === 3 && value > 100)
    })
  }, at)

/** The left, top, right and bottom of the ink, as shares of the paper's width. */
const inkBox = (page: Page) =>
  ink(page).evaluate((paper) => {
    const canvas = paper.querySelector<HTMLCanvasElement>("canvas[data-tile]")!
    const { width, height } = canvas
    const { data } = canvas.getContext("2d")!.getImageData(0, 0, width, height)
    const box = [1, 9, 0, 0]
    for (let i = 3; i < data.length; i += 4) {
      if (data[i] < 128) continue
      const x = (((i - 3) / 4) % width) / width
      const y = Math.floor((i - 3) / 4 / width) / width
      box[0] = Math.min(box[0], x)
      box[1] = Math.min(box[1], y)
      box[2] = Math.max(box[2], x)
      box[3] = Math.max(box[3], y)
    }
    return box
  })

async function open(page: Page, query = "", saved?: SheetDraft) {
  if (saved)
    await page.addInitScript(
      (value) => sessionStorage.setItem("demo-draft", value),
      JSON.stringify(saved),
    )
  // The board's lines stand over the paper: room for both on this screen.
  if (query) {
    const { width } = page.viewportSize() ?? { width: 1280 }
    await page.setViewportSize({ width, height: 1400 })
  }
  await page.goto(`${DEMO}/dev/mathlab${query}`)
  await expect(ink(page)).toBeVisible()
  await page.evaluate(() => document.fonts.ready)
}

/** What must hold on every screen, plus the picture of it. */
async function checkScreen(page: Page, name: string) {
  const problems = await page.evaluate(() => {
    const found: string[] = []
    const root = document.documentElement
    if (root.scrollWidth > root.clientWidth) found.push("scrolls sideways")
    for (const node of document.querySelectorAll("button")) {
      const { width, height } = node.getBoundingClientRect()
      if (width < 44 || height < 44)
        found.push(`small target ${width}x${height}: ${node.outerHTML}`)
      if (!node.textContent?.trim() && !node.ariaLabel) found.push("no name")
    }
    return found
  })
  expect(problems).toEqual([])
  await page.screenshot({
    path: `.screenshots/mathlab-${name}-${test.info().project.name}.png`,
  })
}

/** Something like handwriting: «= 3(5x−2)² · 5» in rough strokes. */
function handwriting(): At[][] {
  const arc = (cx: number, cy: number, r: number, from: number, to: number) =>
    Array.from({ length: 14 }, (_, i): At => {
      const a = from + ((to - from) * i) / 13
      return [cx + r * Math.cos(a), cy + r * 1.3 * Math.sin(a)]
    })
  const two = (x: number, y: number, s: number): At[] => [
    ...arc(x, y, s, -3, 0.6),
    ...line([x + s * 0.7, y + s], [x - s, y + s * 2.6], 6),
    ...line([x - s, y + s * 2.6], [x + s, y + s * 2.6], 6),
  ]
  const five = (x: number, y: number): At[] => [
    ...line([x + 0.025, y - 0.04], [x - 0.015, y - 0.04], 5),
    ...line([x - 0.015, y - 0.04], [x - 0.018, y - 0.005], 5),
    ...arc(x, y + 0.02, 0.022, -2.2, 2.4),
  ]
  return [
    line([0.06, 0.13], [0.1, 0.13]),
    line([0.06, 0.15], [0.1, 0.15]),
    [
      ...arc(0.15, 0.12, 0.018, -2.6, 1.4),
      ...arc(0.15, 0.165, 0.021, -1.4, 2.6),
    ],
    arc(0.24, 0.14, 0.045, -2.1, -4.2),
    five(0.26, 0.14),
    line([0.31, 0.115], [0.35, 0.175]),
    line([0.35, 0.115], [0.31, 0.175]),
    line([0.375, 0.145], [0.415, 0.145]),
    two(0.45, 0.12, 0.018),
    arc(0.465, 0.14, 0.045, -1, 1),
    two(0.545, 0.075, 0.012),
    [[0.6, 0.145]],
    five(0.65, 0.14),
  ]
}

test("the demo page is not in the production build", async ({ page }) => {
  await page.goto("/dev/mathlab")
  await expect(
    page.getByRole("heading", { name: "هذه الصفحة غير موجودة" }),
  ).toBeVisible()
  await expect(page.locator("[data-solution-sheet]")).toHaveCount(0)
})

for (const pointer of ["mouse", "pen", "touch"] as const)
  test(`writes with ${pointer}, and the page stays still`, async ({ page }) => {
    await open(page, "?prefill")
    const before = await scrolled(page)
    const { draw } = await hand(page)
    await draw(pointer, line([0.2, 0.5], [0.6, 0.2]))
    expect(await scrolled(page)).toEqual(before)
    const { revision, strokes, typed } = await settled(page)
    expect({ revision, typed }).toEqual({ revision: 0, typed: [] })
    expect(strokes).toHaveLength(1)
    expect(Object.keys(strokes[0]).sort()).toEqual(["points", "tool"])
    expect(strokes[0].tool).toBe("pen")
    const { points } = strokes[0]
    expect(points.length).toBeGreaterThan(5)
    expect(Object.keys(points[0]).sort()).toEqual(["p", "x", "y"])
    const last = points[points.length - 1]
    for (const [got, wanted] of [
      [points[0].x, 0.2],
      [points[0].y, 0.5],
      [last.x, 0.6],
      [last.y, 0.2],
    ])
      expect(Math.abs(got - wanted)).toBeLessThan(0.01)
    const pressures = points.map(({ p }) => p)
    if (pointer === "pen") {
      expect(Math.min(...pressures)).toBeLessThan(0.3)
      expect(Math.max(...pressures)).toBeGreaterThan(0.6)
    } else expect(new Set(pressures)).toEqual(new Set([0.5]))
    expect(await inked(page, [0.4, 0.35])).toBe(true)
    expect(await inked(page, [0.8, 0.35])).toBe(false)
  })

test("changes are handed over once, after a pause", async ({ page }) => {
  await open(page)
  const { draw } = await hand(page)
  const began = Date.now()
  await draw("mouse", line([0.1, 0.1], [0.3, 0.1], 3))
  await draw("mouse", line([0.1, 0.2], [0.3, 0.2], 3))
  await draw("mouse", line([0.1, 0.3], [0.3, 0.3], 3))
  const early = await calls(page)
  // A slow machine pauses between the strokes itself, and the pause is a save.
  if (Date.now() - began < 600) expect(early).toBe(0)
  expect((await settled(page)).strokes).toHaveLength(3)
  const count = await calls(page)
  await page.waitForTimeout(800)
  expect(await calls(page)).toBe(count)
  // At once when the student turns to something outside the sheet.
  await draw("mouse", line([0.1, 0.4], [0.3, 0.4], 3))
  await page.locator("h1").click()
  expect((await draft(page)).strokes).toHaveLength(4)
})

test("eraser, undo and redo", async ({ page }) => {
  await open(page)
  const { draw } = await hand(page)
  await expect(tool(page, "تراجع")).toBeDisabled()
  await draw("mouse", line([0.1, 0.3], [0.9, 0.3]))
  expect(await inked(page, [0.5, 0.3])).toBe(true)
  await tool(page, "ممحاة").click()
  await expect(tool(page, "ممحاة")).toHaveAttribute("aria-pressed", "true")
  await draw("mouse", line([0.5, 0.2], [0.5, 0.4]))
  expect(await inked(page, [0.5, 0.3])).toBe(false)
  expect(await inked(page, [0.2, 0.3])).toBe(true)
  // Nothing written is lost from the record: erasing is a stroke of its own.
  expect((await settled(page)).strokes.map(({ tool }) => tool)).toEqual([
    "pen",
    "eraser",
  ])
  await tool(page, "تراجع").click()
  expect(await inked(page, [0.5, 0.3])).toBe(true)
  await page.keyboard.press("Control+z")
  expect(await inked(page, [0.2, 0.3])).toBe(false)
  expect((await settled(page)).strokes).toEqual([])
  await tool(page, "إعادة").click()
  await page.keyboard.press("Control+Shift+z")
  expect(await inked(page, [0.2, 0.3])).toBe(true)
  expect(await inked(page, [0.5, 0.3])).toBe(false)
  await expect(tool(page, "إعادة")).toBeDisabled()
  expect((await settled(page)).strokes).toHaveLength(2)
})

test("a line of the paper: the one he writes on, and wiping it alone", async ({
  page,
}) => {
  await open(page, "?prefill")
  const wipe = tool(page, "امسح السطر")
  const now = page.locator("[data-solution-sheet] h3").first()
  await expect(now).toHaveText("أنت في السطر 4")
  await expect(wipe).toBeDisabled()
  const { draw } = await hand(page)
  // A ruled line is a sixth of the width of the paper, on every screen.
  await draw("mouse", line([0.1, 0.08], [0.4, 0.08]))
  await draw("mouse", line([0.1, 0.25], [0.4, 0.25]))
  await expect(now).toHaveText("أنت في السطر 5")
  await wipe.click()
  expect(await inked(page, [0.3, 0.25])).toBe(false)
  expect(await inked(page, [0.3, 0.08])).toBe(true)
  await tool(page, "تراجع").click()
  expect(await inked(page, [0.3, 0.25])).toBe(true)
  await tool(page, "السطر 4").click()
  await wipe.click()
  expect(await inked(page, [0.3, 0.08])).toBe(false)
  expect((await settled(page)).strokes).toHaveLength(1)
})

test("two fingers scroll, a resting hand writes nothing", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 })
  // Written further down already: the paper is longer than the screen.
  await open(page, "", {
    revision: 1,
    strokes: [{ tool: "pen", points: [{ x: 0.5, y: 2, p: 0.5 }] }],
    typed: [],
  })
  const { touch, press, draw } = await hand(page)
  const [start] = await scrolled(page)
  await touch("touchStart", [[0.3, 0.6]])
  await touch("touchStart", [
    [0.3, 0.6],
    [0.6, 0.6],
  ])
  const box = await ink(page).boundingBox()
  for (let i = 1; i < 10; i++) {
    // Against the screen, as the paper moves under the fingers.
    const moved = (await ink(page).boundingBox())!.y - box!.y
    const y = 0.6 - i * 0.03 - moved / box!.width
    await touch("touchMove", [
      [0.3, y],
      [0.6, y],
    ])
  }
  await touch("touchEnd", [])
  const [end] = await scrolled(page)
  expect(Number(end) - Number(start)).toBeGreaterThan(50)
  await page.waitForTimeout(800)
  expect(await calls(page)).toBe(0)

  // The hand is on the glass while the pen writes.
  await touch("touchStart", [[0.8, 0.9]])
  await press("mousePressed", [0.2, 0.6], "pen", 0.5)
  await touch("touchMove", [[0.8, 0.85]])
  for (const at of line([0.2, 0.6], [0.4, 0.6]))
    await press("mouseMoved", at, "pen", 0.5)
  await press("mouseReleased", [0.4, 0.6], "pen", 0)
  await touch("touchEnd", [])
  expect((await settled(page)).strokes).toHaveLength(2)
  expect((await scrolled(page))[0]).toBe(end)
  // From then on one finger scrolls.
  await draw("touch", line([0.5, 0.6], [0.5, 0.7]))
  expect((await settled(page)).strokes).toHaveLength(2)
})

test("the board's lines are shown apart and cannot be edited", async ({
  page,
}) => {
  await open(page, "?prefill")
  const board = page.getByRole("region", { name: "ما كُتب حتى التوقف" })
  await expect(board.getByRole("listitem")).toHaveCount(3)
  await expect(board.locator(".katex").first()).toBeVisible()
  await expect(board).toContainText("قاعدة القوة مع مشتقة الداخل")
  await expect(board.locator("[data-math-error]")).toHaveCount(0)
  await expect(
    board.locator("button, input, textarea, math-field, [contenteditable]"),
  ).toHaveCount(0)
  await expect(page.getByRole("region", { name: "السؤال" })).toBeVisible()
  await open(page)
  await expect(page.locator("[data-prefill]")).toHaveCount(0)
})

test("a saved sheet looks the same at another size", async ({ page }) => {
  const saved: SheetDraft = {
    revision: 7,
    strokes: handwriting().map((points) => ({
      tool: "pen",
      points: points.map(([x, y]) => ({ x, y, p: 0.5 })),
    })),
    typed: ["$\\frac{x}{2}$", "إذن"],
  }
  await page.setViewportSize({ width: 390, height: 844 })
  await open(page, "", saved)
  const phone = await inkBox(page)
  expect(phone[2] - phone[0]).toBeGreaterThan(0.5)
  for (const viewport of [
    { width: 844, height: 390 },
    { width: 1280, height: 820 },
  ]) {
    await page.setViewportSize(viewport)
    await page.waitForTimeout(200)
    const other = await inkBox(page)
    for (const [index, value] of other.entries())
      expect(Math.abs(value - phone[index])).toBeLessThan(0.006)
  }
  await expect(page.locator("ol").getByText("إذن")).toBeVisible()
  // What was restored goes back as it came, with the new stroke after it.
  const { draw } = await hand(page)
  await draw("mouse", line([0.1, 0.4], [0.3, 0.4]))
  const next = await settled(page)
  expect(next.revision).toBe(7)
  expect(next.typed).toEqual(saved.typed)
  expect(next.strokes.slice(0, -1)).toEqual(saved.strokes)
})

test("the paper grows under the writing", async ({ page }) => {
  await open(page)
  const { draw } = await hand(page)
  const before = (await ink(page).boundingBox())!
  const low = before.height / before.width - 0.05
  await page
    .locator("[data-sheet]")
    .evaluate((node) => node.scrollTo(0, node.scrollHeight))
  await draw("mouse", line([0.2, low - 0.1], [0.5, low - 0.1]))
  await expect
    .poll(async () => (await ink(page).boundingBox())!.height)
    .toBeGreaterThan(before.height + 100)
})

test("says what is saved, and stops writing when saving fails", async ({
  page,
}) => {
  await open(page, "?prefill")
  const note = page.locator("[data-save-note]")
  await expect(note).toHaveText("")
  const { draw } = await hand(page)
  await setSave(page, "saved")
  await expect(note).toHaveText("كتابتك محفوظة")
  // An older «saved» says nothing about this stroke.
  await draw("mouse", line([0.1, 0.2], [0.5, 0.2]))
  await expect(note).toHaveText("نحفظ كتابتك")
  await page.waitForTimeout(800)
  await expect(note).toHaveText("نحفظ كتابتك")
  await setSave(page, "saving")
  await setSave(page, "saved")
  await expect(note).toHaveText("كتابتك محفوظة")

  await setSave(page, "failed")
  await expect(page.getByRole("alert")).toContainText("الحفظ متوقف")
  await expect(note).toHaveText("لم يُحفظ")
  const count = await calls(page)
  for (const pointer of ["mouse", "pen", "touch"] as const)
    await draw(pointer, line([0.1, 0.4], [0.5, 0.4]))
  await page.keyboard.press("Control+z")
  await expect(tool(page, "تراجع")).toBeDisabled()
  await expect(tool(page, "إدخال رياضي")).toBeDisabled()
  await page.waitForTimeout(800)
  expect(await calls(page)).toBe(count)
  expect(await inked(page, [0.3, 0.4])).toBe(false)
  expect(await inked(page, [0.3, 0.2])).toBe(true)

  // Trying again is not yet having saved.
  await setSave(page, "saving")
  await expect(page.getByRole("alert")).toBeVisible()
  await setSave(page, "saved")
  await expect(page.getByRole("alert")).toHaveCount(0)
  await draw("mouse", line([0.1, 0.4], [0.5, 0.4]))
  expect((await settled(page)).strokes).toHaveLength(2)
})

test("a stroke cut by a failed save is kept", async ({ page }) => {
  await open(page)
  const { press } = await hand(page)
  await press("mousePressed", [0.1, 0.2], "pen", 0.5)
  for (const at of line([0.1, 0.2], [0.4, 0.2]))
    await press("mouseMoved", at, "pen", 0.5)
  await setSave(page, "failed")
  await expect(page.getByRole("alert")).toBeVisible()
  await press("mouseMoved", [0.8, 0.2], "pen", 0.5)
  await press("mouseReleased", [0.8, 0.2], "pen", 0)
  const { strokes } = await settled(page)
  expect(strokes).toHaveLength(1)
  expect(await inked(page, [0.3, 0.2])).toBe(true)
  expect(await inked(page, [0.7, 0.2])).toBe(false)
})

test("keys pressed while the field is still opening are all kept", async ({
  page,
}) => {
  await open(page)
  const add = tool(page, "إدخال رياضي")
  const field = page.locator("math-field")
  // The first time its code is still on its way; after that it is not.
  for (const round of [0, 1, 2]) {
    await add.click()
    await page.keyboard.type("12+x")
    await expect(field).toHaveJSProperty("value", "12+x")
    await page.keyboard.type("+7")
    await expect(field).toHaveJSProperty("value", "12+x+7")
    if (round < 2) await tool(page, "إلغاء").click()
  }
  await page.keyboard.press("Enter")
  await expect(field).toHaveCount(0)

  // Even the key that ends the line, and one that takes a letter back.
  await add.click()
  await page.keyboard.type("89")
  await page.keyboard.press("Backspace")
  await page.keyboard.press("Enter")
  await expect(field).toHaveCount(0)
  expect((await settled(page)).typed).toEqual(["$12+x+7$", "$8$"])
})

test("a typed line: keys, keyboard, edit, delete", async ({ page }) => {
  await open(page)
  const add = tool(page, "إدخال رياضي")
  const lines = page.getByRole("list", { name: "سطورك المكتوبة بالكيبورد" })
  await add.click()
  const field = page.locator("math-field")
  await expect(field).toBeFocused()
  await page.keyboard.type("12(")
  for (const key of ["3", "x", "زائد", "1"]) await tool(page, key).click()
  await page.keyboard.type(")")
  await tool(page, "أس").click()
  await tool(page, "3").click()
  await page.keyboard.press("Enter")
  await expect(field).toHaveCount(0)
  await expect(add).toBeFocused()
  await expect(lines.getByRole("listitem")).toHaveCount(1)
  await expect(lines.locator("[data-math-error]")).toHaveCount(0)
  const { typed } = await settled(page)
  expect(typed[0].replace(/\\left|\\right|\s/g, "")).toBe("$12(3x+1)^3$")

  await tool(page, "تعديل السطر 1").click()
  await expect(field).toBeFocused()
  await page.keyboard.press("End")
  await page.keyboard.type("=0")
  await tool(page, "أضف السطر").click()
  expect((await settled(page)).typed[0]).toContain("=0$")
  await tool(page, "حذف السطر 1").click()
  await expect(lines).toHaveCount(0)
  await tool(page, "تراجع").click()
  await expect(lines.getByRole("listitem")).toHaveCount(1)

  await add.click()
  await expect(field).toBeFocused()
  await page.keyboard.press("Escape")
  await expect(field).toHaveCount(0)
})

test("the server's limits on typed lines are said before they are met", async ({
  page,
}) => {
  await page.addInitScript(() =>
    sessionStorage.setItem(
      "demo-draft",
      JSON.stringify({
        revision: 1,
        strokes: [],
        typed: Array(199).fill("$x$"),
      }),
    ),
  )
  await open(page)
  const add = tool(page, "إدخال رياضي")
  const full = page.locator("[data-lines-full]")
  await expect(full).toHaveCount(0)
  await add.click()
  const field = page.locator("math-field")
  await expect(field).toBeFocused()

  // 1,000 characters with the two dollars fit, and one more does not.
  const write = (length: number) =>
    field.evaluate((node, value) => {
      ;(node as HTMLElement & { value: string }).value = value
    }, "x".repeat(length))
  const count = await calls(page)
  await write(999)
  await tool(page, "أضف السطر").click()
  await expect(page.locator("[data-line-too-long]")).toBeVisible()
  await expect(field).toBeVisible()
  await checkScreen(page, "line-too-long")
  await page.waitForTimeout(800)
  expect(await calls(page)).toBe(count)
  await write(998)
  await tool(page, "أضف السطر").click()
  await expect(field).toHaveCount(0)
  const { typed } = await settled(page)
  expect([typed.length, typed[199].length]).toEqual([200, 1000])

  await expect(full).toContainText("200 سطر")
  await expect(add).toBeDisabled()
  await checkScreen(page, "lines-full")
  await tool(page, "حذف السطر 200").click()
  await expect(full).toHaveCount(0)
  await expect(add).toBeEnabled()
})

test("correction is not claimed, and nothing leaves the site", async ({
  page,
}) => {
  const outside: string[] = []
  const missing: string[] = []
  page.on("request", (request) => {
    if (!/^(data|blob):/.test(request.url()) && !request.url().startsWith(DEMO))
      outside.push(request.url())
  })
  page.on("response", (response) => {
    if (!response.ok()) missing.push(response.url())
  })
  await open(page, "?prefill")
  // Nothing written yet: there is nothing to hand in.
  await tool(page, "خلصت، صحّحلي").click()
  await expect(page.getByText("اكتب أول سطر من حلك.")).toBeVisible()
  const { draw } = await hand(page)
  await draw("mouse", line([0.1, 0.1], [0.3, 0.1]))
  for (const name of [/^صحّح السطر/, "خلصت، صحّحلي"]) {
    await page.getByRole("button", { name }).click()
    await expect(page.getByText(/التصحيح لسا مش جاهز/)).toBeVisible()
  }
  await expect(
    page.getByRole("heading", { name: "أنهيت الورقة" }),
  ).toBeVisible()
  await tool(page, "إدخال رياضي").click()
  await page.locator("math-field").waitFor()
  await page.keyboard.type("sqrt(x")
  await page.waitForTimeout(500)
  expect({ outside, missing }).toEqual({ outside: [], missing: [] })
})

async function signUp(page: Page) {
  await makeAccount(page, `s_${randomUUID().replaceAll("-", "").slice(0, 12)}`)
  await expect(page).toHaveURL("/")
}

test("inside the book page: written, saved, opened again", async ({ page }) => {
  test.skip(!!process.env.API_PROXY_TARGET, "needs the stub's synthetic book")
  await signUp(page)
  const openSheet = async () => {
    await page.goto("/book/TEST_SE1/1")
    await page
      .getByRole("button", { name: /^MathLab، / })
      .first()
      .click()
    await expect(ink(page)).toBeVisible()
  }
  await openSheet()
  const { draw } = await hand(page)
  await draw("mouse", line([0.2, 0.2], [0.6, 0.3]))
  await tool(page, "إدخال رياضي").click()
  await expect(page.locator("math-field")).toBeFocused()
  await page.keyboard.type("x^2")
  // Escape closes the field and leaves the sheet open.
  await page.keyboard.press("Escape")
  await expect(page.locator("math-field")).toHaveCount(0)
  await expect(ink(page)).toBeVisible()
  await expect(page.locator("[data-save-note]")).toHaveText("كتابتك محفوظة")
  await openSheet()
  await expect.poll(() => inked(page, [0.4, 0.25])).toBe(true)
})

test("inside the book page: a new sheet and the one before, just written", async ({
  page,
}) => {
  test.skip(!!process.env.API_PROXY_TARGET, "needs the stub's synthetic book")
  await signUp(page)
  await page.goto("/book/TEST_SE1/1")
  const open = (name: string) =>
    page.getByRole("button", { name, exact: true }).click()
  const takeOld = async () => {
    await open("ورقتك السابقة")
    await page
      .getByRole("list", { name: "أوراقك السابقة" })
      .getByRole("button")
      .first()
      .click()
  }
  const { draw } = await hand(page)
  const [first, second] = [
    [0.4, 0.2],
    [0.4, 0.6],
  ] as At[]

  await open("MathLab، أتدرّب، الفرع a")
  await draw("mouse", line([0.2, 0.2], [0.6, 0.2]))
  // Nothing here waits for the autosave: what is on the paper goes with it.
  await leave(page)
  await open("فيديو الشرح، أتدرّب، الفرع a")
  await open("حلّ لحالك")
  await expect(page.getByText(/^ورقة جديدة/)).toBeVisible()
  await expect(ink(page)).toBeVisible()
  expect(await inked(page, first)).toBe(false)
  await draw("mouse", line([0.2, 0.6], [0.6, 0.6]))
  await takeOld()
  await expect(ink(page)).toBeVisible()
  await expect.poll(() => inked(page, first)).toBe(true)
  expect(await inked(page, second)).toBe(false)
  await takeOld()
  await expect(ink(page)).toBeVisible()
  await expect.poll(() => inked(page, second)).toBe(true)
  expect(await inked(page, first)).toBe(false)
})

test("pictures of the sheet", async ({ page }) => {
  await open(page)
  await checkScreen(page, "clean")
  await open(page, "?prefill")
  const { draw } = await hand(page)
  for (const points of handwriting()) await draw("pen", points)
  await setSave(page, "saving")
  await page.waitForTimeout(700)
  await setSave(page, "saved")
  await checkScreen(page, "continued")
  await page.getByRole("button", { name: "خلصت، صحّحلي" }).click()
  await page
    .locator("[data-sheet]")
    .evaluate((node) => node.scrollTo(0, node.scrollHeight))
  await checkScreen(page, "end")
  await page.locator("[data-sheet]").evaluate((node) => node.scrollTo(0, 0))
  await setSave(page, "failed")
  await checkScreen(page, "failed")
  await setSave(page, "saved")
  await tool(page, "إدخال رياضي").click()
  await expect(page.locator("math-field")).toBeFocused()
  await page.keyboard.type("15(5x-2)^2")
  await page.keyboard.press("Enter")
  await expect(page.getByRole("list", { name: /سطورك/ })).toBeVisible()
  await tool(page, "إدخال رياضي").click()
  await expect(page.locator("math-field")).toBeFocused()
  await tool(page, "كسر").click()
  await page.keyboard.type("1")
  await checkScreen(page, "typing")
})
