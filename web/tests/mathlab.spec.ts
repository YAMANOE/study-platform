import { randomUUID } from "node:crypto"
import { type CDPSession, expect, type Page, test } from "@playwright/test"

import type { SheetDraft, SheetStroke } from "../src/components/mathlab"
import type { Correction, Verdict } from "../src/lib/api"

import { fromMenu, leave, practice, screen } from "./explain"
import { smallTargets } from "./keys"
import { makeAccount, subscribe } from "./student"

// The board on its own page, /dev/mathlab. That page is not in the production
// build, so it is opened on the second site of playwright.config.ts.
const WEB_PORT = Number(process.env.WEB_PORT ?? 4199)
const DEMO = `http://localhost:${WEB_PORT + 1}`
/** One column of writing at 100 %, as in src/components/mathlab/ink.ts. */
const COLUMN = 640

type Pointer = "mouse" | "pen" | "touch"
/** In pixels from the corner of the board. */
type At = [x: number, y: number]

const paper = (page: Page) => page.getByRole("img", { name: /^لوح الحل/ })
const pad = (page: Page) => page.locator("[data-pad]")
const key = (page: Page, name: string) =>
  page.getByRole("button", { name, exact: true })
const sheet = (page: Page) => page.locator("[data-solution-sheet]")
const card = (page: Page) => page.locator("[data-card]")
const first = (page: Page) => page.locator("[data-first]")
const small = (page: Page) => (page.viewportSize()?.width ?? 0) <= 700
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
/** One of the four pens, in the tray or in its menu on a phone. */
async function pen(page: Page, name: string) {
  const colours = page.locator("[data-menu=pen]")
  if (small(page)) {
    await key(page, "القلم واللون").click()
    // From another tool the first press only takes the pen.
    if (!(await colours.isVisible())) await key(page, "القلم واللون").click()
  }
  await key(page, name).click()
}
const more = async (page: Page, name: string) => {
  await key(page, "المزيد").click()
  await page.locator("[data-menu=more]").getByRole("button", { name }).click()
}

/** Where the board stands: a place on it is `(at - x) / z`, under `top`. */
const camera = (page: Page) =>
  pad(page).evaluate((node) => {
    const read = (name: string) =>
      Number.parseFloat(node.style.getPropertyValue(name))
    const print = node.querySelector<HTMLElement>(".ml-print")
    return {
      x: read("--x"),
      y: read("--y"),
      z: read("--z"),
      top: print?.offsetHeight ?? 0,
    }
  })

/** Real input events of each kind, in pixels from the corner of the board. */
async function hand(page: Page) {
  const cdp: CDPSession = await page.context().newCDPSession(page)
  // Measured once for each stroke: a second finger is told from a resting hand
  // by time, which a slow machine must not add to.
  let box: { x: number; y: number } | null = null
  const place = async ([x, y]: At) => {
    box ??= await pad(page).boundingBox()
    if (!box) throw new Error("no board")
    return { x: box.x + x, y: box.y + y }
  }
  const touch = async (type: string, points: At[], radius?: number) => {
    const touchPoints = []
    for (const [id, one] of points.entries())
      touchPoints.push({
        ...(await place(one)),
        id,
        ...(radius && { radiusX: radius, radiusY: radius }),
      })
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
  return { cdp, touch, press, draw }
}

const line = (from: At, to: At, steps = 12): At[] =>
  Array.from({ length: steps + 1 }, (_, i) => [
    from[0] + ((to[0] - from[0]) * i) / steps,
    from[1] + ((to[1] - from[1]) * i) / steps,
  ])

/** The colour of the ink near a place, or none. */
const inkAt = (page: Page, [x, y]: At) =>
  page.locator("canvas[data-canvas=ink]").evaluate(
    async (canvas: HTMLCanvasElement, [x, y]) => {
      await new Promise((done) =>
        requestAnimationFrame(() => requestAnimationFrame(done)),
      )
      const ratio = canvas.width / canvas.clientWidth
      const { data } = canvas
        .getContext("2d")!
        .getImageData((x - 3) * ratio, (y - 3) * ratio, 6 * ratio, 6 * ratio)
      let best = 0
      for (let i = 0; i < data.length; i += 4)
        if (data[i + 3] > data[best + 3]) best = i
      const [r, g, b, a] = data.slice(best, best + 4)
      return a > 60 ? { rgb: [r, g, b], alpha: a / 255 } : undefined
    },
    [x, y] as At,
  )
const inked = async (page: Page, at: At) => !!(await inkAt(page, at))

async function open(
  page: Page,
  query = "",
  { saved, result }: { saved?: SheetDraft; result?: Correction } = {},
) {
  await page.addInitScript(
    ([draft, result]) => {
      if (draft) sessionStorage.setItem("demo-draft", draft)
      if (result) sessionStorage.setItem("demo-result", result)
    },
    [saved && JSON.stringify(saved), result && JSON.stringify(result)],
  )
  await page.goto(`${DEMO}/dev/mathlab${query}`)
  await expect(paper(page)).toBeVisible()
  await page.evaluate(() => document.fonts.ready)
  await page.waitForTimeout(100)
}

/** What must hold on every screen, plus the picture of it. */
async function checkScreen(page: Page, name: string) {
  const problems = await page.evaluate(() => {
    const found: string[] = []
    const root = document.documentElement
    if (root.scrollWidth > root.clientWidth) found.push("scrolls sideways")
    for (const node of document.querySelectorAll("button"))
      if (!node.textContent?.trim() && !node.ariaLabel) found.push("no name")
    return found
  })
  problems.push(...(await smallTargets(page, "button")))
  expect(problems).toEqual([])
  await page.screenshot({
    path: `.screenshots/mathlab-${name}-${test.info().project.name}.png`,
  })
}

/** Something like handwriting, a line of signs at each height. */
function handwriting(...rows: number[]): At[][] {
  const arc = (cx: number, cy: number, r: number, from: number, to: number) =>
    Array.from({ length: 14 }, (_, i): At => {
      const a = from + ((to - from) * i) / 13
      return [cx + r * Math.cos(a), cy + r * 1.3 * Math.sin(a)]
    })
  return rows.flatMap((y) => [
    arc(80, y, 14, -2.6, 2.4),
    line([110, y - 5], [134, y - 5]),
    line([110, y + 5], [134, y + 5]),
    arc(165, y, 13, 0, 6.3),
    line([190, y - 14], [212, y + 14]),
    line([212, y - 14], [190, y + 14]),
  ])
}

const stroke = (from: At, to: At, more: Partial<SheetStroke> = {}) => ({
  tool: "pen" as const,
  points: line(from, to).map(([x, y]) => ({ x, y, p: 0.5 })),
  ...more,
})

test("the demo page is not in the production build", async ({ page }) => {
  await page.goto("/dev/mathlab")
  await expect(
    page.getByRole("heading", { name: "هذه الصفحة غير موجودة" }),
  ).toBeVisible()
  await expect(sheet(page)).toHaveCount(0)
})

for (const pointer of ["mouse", "pen", "touch"] as const)
  test(`writes with ${pointer}, and the board stays still`, async ({
    page,
  }) => {
    await open(page)
    const before = await camera(page)
    const { draw } = await hand(page)
    await draw(pointer, line([90, 180], [290, 100]))
    expect(await camera(page)).toEqual(before)
    const { revision, strokes, typed } = await settled(page)
    expect({ revision, typed }).toEqual({ revision: 0, typed: [] })
    expect(strokes).toHaveLength(1)
    expect(strokes[0]).toMatchObject({
      tool: "pen",
      color: "blue",
      width: "thin",
    })
    const { points } = strokes[0]
    expect(points.length).toBeGreaterThan(5)
    expect(Object.keys(points[0]).sort()).toEqual(["p", "x", "y"])
    const last = points[points.length - 1]
    for (const [got, at, from] of [
      [points[0].x, 90, before.x],
      [points[0].y, 180, before.y],
      [last.x, 290, before.x],
      [last.y, 100, before.y],
    ])
      expect(got * COLUMN).toBeCloseTo(at - from, 0)
    const pressures = points.map(({ p }) => p)
    if (pointer === "pen") {
      expect(Math.min(...pressures)).toBeLessThan(0.3)
      expect(Math.max(...pressures)).toBeGreaterThan(0.6)
    } else expect(new Set(pressures)).toEqual(new Set([0.5]))
    expect(await inked(page, [190, 140])).toBe(true)
    expect(await inked(page, [190, 220])).toBe(false)
  })

test("the question is typeset over the sheet with its kind, and folds to its formula", async ({
  page,
}) => {
  await open(page)
  await expect(
    page.getByRole("heading", { level: 2, name: "مثال 1" }),
  ).toBeVisible()
  const asked = page.getByRole("region", { name: "السؤال" })
  const typeset = asked.locator("[data-typeset]")
  await expect(typeset).toContainText("أجد مشتقة الاقتران الآتي")
  await expect(typeset.locator(".katex")).toHaveCount(2)
  await expect(typeset.locator("[data-math-error]")).toHaveCount(0)
  await expect(asked.locator("img")).toHaveCount(0)
  expect(
    await page.evaluate(() => document.fonts.check("26px Amiri", "أجد")),
  ).toBe(true)
  const { height } = (await pad(page).boundingBox())!
  await key(page, "اطوِ السؤال").click()
  await expect(typeset).not.toContainText("أجد")
  await expect(typeset.locator(".katex")).toHaveCount(1)
  expect((await pad(page).boundingBox())!.height).toBeGreaterThan(height)
  await key(page, "افتح السؤال").click()
  await expect(typeset).toContainText("أجد")
})

test("the invitation leaves at the first touch of the pen, and returns to an empty board", async ({
  page,
}) => {
  await open(page)
  await expect(first(page)).toHaveText("اكتب حلّك هنا بالطريقة التي تريدها")
  await expect(first(page)).toHaveCSS("opacity", "1")
  const { press, draw } = await hand(page)
  await press("mousePressed", [90, 120], "mouse", 0.5)
  await press("mouseMoved", [120, 130], "mouse", 0.5)
  // The pen is still down.
  await expect(first(page)).toHaveCSS("opacity", "0")
  await press("mouseReleased", [120, 130], "mouse", 0)
  await expect(first(page)).toHaveCSS("opacity", "0")
  await key(page, "تراجع").click()
  await expect(first(page)).toHaveCSS("opacity", "1")
  await draw("mouse", line([90, 120], [140, 120]))
  await expect(first(page)).toHaveCSS("opacity", "0")
})

test("coming from the explanation: what it wrote in type, and the step it stopped at", async ({
  page,
}) => {
  await open(page, "?prefill")
  const wrote = page.getByRole("region", { name: "ما كتبه الشرح" })
  await expect(wrote.getByRole("listitem")).toHaveCount(3)
  await expect(wrote).toContainText("قاعدة القوة مع مشتقة الداخل")
  await expect(wrote.locator(".katex").first()).toBeVisible()
  await expect(wrote.locator("[data-math-error]")).toHaveCount(0)
  await expect(wrote.locator("button, input, math-field")).toHaveCount(0)
  await expect(page.locator("[data-stopped]")).toContainText(
    /هنا توقّف الشرح\s*الخطوة 3 من 4/,
  )
  await expect(key(page, "ارجع إلى الشرح")).toBeVisible()
  await expect(first(page)).toHaveText("كمّل من هنا")
  const [print, hint] = await Promise.all([
    page.locator(".ml-print").boundingBox(),
    first(page).boundingBox(),
  ])
  expect(hint!.y).toBeGreaterThan(print!.y + print!.height)

  // It is no ink: the rubber does not reach it, and says so.
  const { draw } = await hand(page)
  const view = await camera(page)
  await key(page, "ممحاة").click()
  const middle = view.y + 60 * view.z
  await draw("mouse", line([70, middle], [200, middle]))
  await expect(page.locator("[data-told]")).toHaveText(
    "كتابة الشرح لا تُمسح. اكتب تحتها.",
  )
  await expect(wrote.getByRole("listitem")).toHaveCount(3)
  expect(await calls(page)).toBe(0)
  // His own first line stands under it, and is counted from there.
  await pen(page, "قلم أزرق")
  const below = view.y + (view.top + 30) * view.z
  await draw("mouse", line([90, below], [200, below]))
  const { strokes } = await settled(page)
  expect(strokes[0].points[0].y * COLUMN).toBeCloseTo(30, 0)
})

test("pens, widths, and the tone of the ink in light and dark", async ({
  page,
}) => {
  await open(page)
  const { draw } = await hand(page)
  for (const [name, y] of [
    ["قلم أزرق", 60],
    ["قلم أخضر", 90],
    ["قلم بنفسجي", 120],
    ["قلم زهري", 150],
  ] as const) {
    await pen(page, name)
    await draw("mouse", line([80, y], [200, y]))
  }
  if (small(page)) await key(page, "القلم واللون").click()
  await key(page, "خط عريض").click()
  await draw("mouse", line([80, 200], [200, 200]))
  const { strokes } = await settled(page)
  expect(strokes.map(({ color }) => color)).toEqual([
    "blue",
    "green",
    "violet",
    "rose",
    "rose",
  ])
  expect(strokes.map(({ width }) => width)).toEqual([
    "thin",
    "thin",
    "thin",
    "thin",
    "bold",
  ])
  expect((await inkAt(page, [140, 60]))?.rgb).toEqual([15, 87, 184])
  // The same writing in the dark: the name is kept, and its tone is lighter.
  const look = key(page, "الوضع الداكن")
  if (small(page)) await key(page, "المزيد").click()
  await look.click()
  await expect
    .poll(async () => (await inkAt(page, [140, 60]))?.rgb)
    .toEqual([143, 192, 255])
  await expect(pad(page)).toHaveCSS("background-color", "rgb(11, 26, 51)")
  expect((await draft(page)).strokes).toHaveLength(5)
})

test("changes are handed over once, after a pause", async ({ page }) => {
  await open(page)
  const { draw } = await hand(page)
  const began = Date.now()
  for (const y of [60, 100, 140])
    await draw("mouse", line([80, y], [200, y], 3))
  const early = await calls(page)
  // A slow machine pauses between the strokes itself, and the pause is a save.
  if (Date.now() - began < 600) expect(early).toBe(0)
  expect((await settled(page)).strokes).toHaveLength(3)
  const count = await calls(page)
  await page.waitForTimeout(800)
  expect(await calls(page)).toBe(count)
})

test("rubber, undo and redo by key and by keyboard", async ({ page }) => {
  await open(page)
  const { draw } = await hand(page)
  await expect(key(page, "تراجع")).toBeDisabled()
  await draw("mouse", line([80, 80], [300, 80]))
  await draw("mouse", line([80, 160], [300, 160]))
  await key(page, "ممحاة").click()
  await expect(key(page, "ممحاة")).toHaveAttribute("aria-pressed", "true")
  // It takes a whole stroke at a touch, and only what it touches.
  await draw("mouse", line([190, 60], [190, 100]))
  expect(await inked(page, [100, 80])).toBe(false)
  expect(await inked(page, [190, 160])).toBe(true)
  expect((await settled(page)).strokes).toHaveLength(1)
  await key(page, "تراجع").click()
  expect(await inked(page, [100, 80])).toBe(true)
  await page.keyboard.press("Control+z")
  await page.keyboard.press("Control+z")
  expect(await inked(page, [190, 160])).toBe(false)
  expect((await settled(page)).strokes).toEqual([])
  await expect(first(page)).toHaveCSS("opacity", "1")
  await page.keyboard.press("Control+Shift+z")
  await page.keyboard.press("Control+y")
  expect(await inked(page, [190, 160])).toBe(true)
  expect((await settled(page)).strokes).toHaveLength(2)
  if (!small(page)) {
    await key(page, "أعد").click()
    await expect(key(page, "أعد")).toBeDisabled()
  }
})

test("clearing asks first, and can be taken back", async ({ page }) => {
  await open(page, "?prefill")
  const { draw } = await hand(page)
  await key(page, "المزيد").click()
  await expect(
    page
      .locator("[data-menu=more]")
      .getByRole("button", { name: "امسح اللوح" }),
  ).toBeDisabled()
  await page.keyboard.press("Escape")
  const { height } = (await pad(page).boundingBox())!
  const y = height - 110
  await draw("mouse", line([80, y], [250, y]))
  await more(page, "امسح اللوح")
  await expect(card(page)).toContainText("نمسح كل ما كتبته؟")
  await checkScreen(page, "clear")
  await key(page, "ألغِ").click()
  expect(await inked(page, [160, y])).toBe(true)
  await more(page, "امسح اللوح")
  await key(page, "امسح الكل").click()
  await expect(card(page)).toHaveCount(0)
  expect(await inked(page, [160, y])).toBe(false)
  // What the explanation wrote is not his to clear.
  await expect(page.locator("[data-prefill] li")).toHaveCount(3)
  await key(page, "تراجع").click()
  expect(await inked(page, [160, y])).toBe(true)
})

test("a loop drawn round some lines moves them, sets them aside or wipes them", async ({
  page,
}) => {
  await open(page)
  const { draw } = await hand(page)
  await draw("mouse", line([100, 120], [180, 120]))
  await draw("mouse", line([100, 260], [180, 260]))
  if (small(page)) await more(page, "تحديد")
  else await key(page, "تحديد").click()
  const loop: At[] = [
    ...line([80, 90], [200, 90]),
    ...line([200, 90], [200, 150]),
    ...line([200, 150], [80, 150]),
    ...line([80, 150], [80, 95]),
  ]
  await draw("mouse", loop)
  await expect(page.locator("[data-picked]")).toHaveAttribute(
    "data-picked",
    "1",
  )
  await checkScreen(page, "picked")
  await draw("mouse", line([140, 120], [180, 180]))
  expect(await inked(page, [150, 120])).toBe(false)
  expect(await inked(page, [200, 180])).toBe(true)
  await key(page, "مسوّدة").click()
  const { strokes } = await settled(page)
  expect(strokes.map(({ draft }) => draft)).toEqual([true, undefined])
  expect((await inkAt(page, [200, 180]))?.alpha).toBeLessThan(0.5)
  expect((await inkAt(page, [140, 260]))?.alpha).toBeGreaterThan(0.9)

  // The whole board is a loop of its own: the one line that is left goes.
  await draw("mouse", [
    [90, 230],
    [200, 230],
    [200, 290],
    [90, 290],
  ])
  await page.locator("[data-picked]").getByText("امسح").click()
  expect((await settled(page)).strokes).toHaveLength(1)
})

test("zoom and moving: the writing keeps its place on the board", async ({
  page,
}) => {
  await open(page)
  const { draw, touch } = await hand(page)
  await draw("mouse", line([100, 120], [240, 120]))
  const { strokes } = await settled(page)
  const where = async (): Promise<At> => {
    const { x, y, z } = await camera(page)
    const { points } = strokes[0]
    const middle = points[Math.floor(points.length / 2)]
    return [middle.x * COLUMN * z + x, middle.y * COLUMN * z + y]
  }
  // Two fingers part: nearer, and nothing is written.
  await touch("touchStart", [[120, 200]])
  await touch("touchStart", [
    [120, 200],
    [200, 200],
  ])
  for (let i = 1; i < 8; i++)
    await touch("touchMove", [
      [120 - i * 5, 200],
      [200 + i * 5, 200],
    ])
  await touch("touchEnd", [])
  await expect.poll(async () => (await camera(page)).z).toBeGreaterThan(1.5)
  await expect.poll(async () => inked(page, await where())).toBe(true)
  const near = await camera(page)
  // The wheel moves the board, and with Control it comes nearer or goes away.
  const box = (await pad(page).boundingBox())!
  await page.mouse.move(box.x + 150, box.y + 150)
  await page.mouse.wheel(0, 40)
  await expect.poll(async () => (await camera(page)).y).toBe(near.y - 40)
  await expect.poll(async () => inked(page, await where())).toBe(true)
  await page.keyboard.down("Control")
  await page.mouse.wheel(0, 300)
  await page.keyboard.up("Control")
  await expect.poll(async () => (await camera(page)).z).toBeLessThan(near.z)
  // What is written far out at this size is saved where it stands.
  await draw("mouse", line([60, 300], [200, 300]))
  const next = await settled(page)
  expect(next.strokes).toHaveLength(2)
  const view = await camera(page)
  expect(next.strokes[1].points[0].x * COLUMN).toBeCloseTo(
    (60 - view.x) / view.z,
    0,
  )
  if (!small(page)) {
    await page.getByRole("button", { name: /^كل كتابتك/ }).click()
    await expect.poll(async () => (await camera(page)).z).toBe(1)
    await key(page, "بعّد").click()
    await expect.poll(async () => (await camera(page)).z).toBeCloseTo(0.8, 2)
  }
})

test("a resting hand writes nothing, and after a pen fingers only move the board", async ({
  page,
}) => {
  await open(page)
  const { touch, press, draw } = await hand(page)
  // The side of a hand is wide.
  await touch("touchStart", [[200, 300]], 50)
  await touch("touchMove", [[210, 310]], 50)
  await touch("touchEnd", [])
  // The hand is on the glass while the pen writes.
  await touch("touchStart", [[300, 320]])
  await press("mousePressed", [90, 120], "pen", 0.5)
  await touch("touchMove", [[300, 300]])
  for (const at of line([90, 120], [200, 120]))
    await press("mouseMoved", at, "pen", 0.5)
  await press("mouseReleased", [200, 120], "pen", 0)
  await touch("touchEnd", [])
  const { strokes } = await settled(page)
  expect(strokes).toHaveLength(1)
  expect(strokes[0].points[0].p).toBe(0.5)
  const before = await camera(page)
  await draw("touch", line([200, 200], [200, 260]))
  expect((await settled(page)).strokes).toHaveLength(1)
  expect((await camera(page)).y).toBeCloseTo(before.y + 60, 0)
})

test("a saved sheet looks the same at another size", async ({ page }) => {
  const saved: SheetDraft = {
    revision: 7,
    strokes: [
      stroke([0.15, 0.1], [0.5, 0.1], { color: "green", width: "bold" }),
      stroke([0.15, 0.3], [0.9, 0.4], { color: "rose", width: "thin" }),
    ],
    typed: [],
  }
  await open(page, "", { saved })
  for (const width of [390, 844, 1280]) {
    await page.setViewportSize({ width, height: 800 })
    await page.waitForTimeout(250)
    const { x, y, z, top } = await camera(page)
    for (const { points } of saved.strokes)
      for (const one of [points[0], points[6], points[12]])
        expect(
          await inked(page, [
            one.x * COLUMN * z + x,
            (one.y * COLUMN + top) * z + y,
          ]),
        ).toBe(true)
  }
  await expect(first(page)).toHaveCSS("opacity", "0")
  // What was restored goes back as it came, with the new stroke after it.
  const { draw } = await hand(page)
  await draw("mouse", line([100, 420], [200, 420]))
  const next = await settled(page)
  expect(next.revision).toBe(7)
  expect(next.strokes.slice(0, -1)).toEqual(saved.strokes)
})

test("a sheet from before the board is still read: its ink, its rubbing out and its typed lines", async ({
  page,
}) => {
  const saved: SheetDraft = {
    revision: 3,
    strokes: [
      stroke([0.1, 0.1], [0.5, 0.1]),
      // There the rubber was a stroke of its own.
      {
        tool: "eraser",
        points: [
          { x: 0.3, y: 0.09, p: 0.5 },
          { x: 0.3, y: 0.11, p: 0.5 },
        ],
      },
    ],
    typed: ["$\\frac{x}{2}$", "إذن"],
  }
  await open(page, "?prefill", { saved })
  const { x, y, z, top } = await camera(page)
  const at = (across: number): At => [
    across * COLUMN * z + x,
    (0.1 * COLUMN + top) * z + y,
  ]
  expect(await inked(page, at(0.2))).toBe(true)
  expect(await inked(page, at(0.3))).toBe(false)
  expect(await inked(page, at(0.45))).toBe(true)
  // Its lines stood over the ink there too, in the same order.
  const typed = page.getByRole("list", { name: "سطورك المكتوبة بالكيبورد" })
  await expect(typed.getByRole("listitem")).toHaveCount(2)
  await expect(typed.locator(".katex").first()).toBeVisible()
  await checkScreen(page, "older")
})

test("says what is saved, and stops writing when saving fails", async ({
  page,
}) => {
  await open(page)
  const note = page.locator("[data-save-note]")
  await expect(note).toHaveText("")
  const { draw } = await hand(page)
  await setSave(page, "saved")
  await expect(note).toHaveText("محفوظ")
  // An older «saved» says nothing about this stroke.
  await draw("mouse", line([80, 120], [300, 120]))
  await expect(note).toHaveText("نحفظ")
  await page.waitForTimeout(800)
  await expect(note).toHaveText("نحفظ")
  await setSave(page, "saving")
  await setSave(page, "saved")
  await expect(note).toHaveText("محفوظ")

  await setSave(page, "failed")
  await expect(page.getByRole("alert")).toContainText("الحفظ متوقف")
  await expect(note).toHaveText("لم يُحفظ")
  const count = await calls(page)
  const before = await camera(page)
  for (const pointer of ["mouse", "pen", "touch"] as const)
    await draw(pointer, line([200, 260], [160, 260]))
  await page.keyboard.press("Control+z")
  await expect(key(page, "تراجع")).toBeDisabled()
  await page.waitForTimeout(800)
  expect(await calls(page)).toBe(count)
  // The board can still be looked over: a closed one is moved by any pointer.
  expect((await camera(page)).x).toBeLessThan(before.x - 100)
  const { x: across } = await camera(page)
  expect(await inked(page, [200 + across - before.x, 120])).toBe(true)
  await checkScreen(page, "failed")

  // Trying again is not yet having saved.
  await setSave(page, "saving")
  await expect(page.getByRole("alert")).toBeVisible()
  await setSave(page, "saved")
  await expect(page.getByRole("alert")).toHaveCount(0)
  await draw("mouse", line([80, 260], [300, 260]))
  expect((await settled(page)).strokes).toHaveLength(2)
})

test("a stroke cut by a failed save is kept", async ({ page }) => {
  await open(page)
  const { press } = await hand(page)
  await press("mousePressed", [90, 120], "pen", 0.5)
  for (const at of line([90, 120], [200, 120]))
    await press("mouseMoved", at, "pen", 0.5)
  await setSave(page, "failed")
  await expect(page.getByRole("alert")).toBeVisible()
  await press("mouseMoved", [320, 120], "pen", 0.5)
  await press("mouseReleased", [320, 120], "pen", 0)
  const { strokes } = await settled(page)
  expect(strokes).toHaveLength(1)
  expect(await inked(page, [150, 120])).toBe(true)
  expect(await inked(page, [300, 120])).toBe(false)
})

test("keys pressed while the field is still opening are all kept", async ({
  page,
}) => {
  await open(page)
  const field = page.locator("math-field")
  // The first time its code is still on its way; after that it is not.
  for (const round of [0, 1, 2]) {
    await more(page, "إدخال رياضي")
    await page.keyboard.type("12+x")
    await expect(field).toHaveJSProperty("value", "12+x")
    await page.keyboard.type("+7")
    await expect(field).toHaveJSProperty("value", "12+x+7")
    if (round < 2) await key(page, "إلغاء").click()
  }
  await page.keyboard.press("Enter")
  await expect(field).toHaveCount(0)

  // Even the key that ends the line, and one that takes a letter back.
  await more(page, "إدخال رياضي")
  await page.keyboard.type("89")
  await page.keyboard.press("Backspace")
  await page.keyboard.press("Enter")
  await expect(field).toHaveCount(0)
  expect((await settled(page)).typed).toEqual(["$12+x+7$", "$8$"])
})

test("a typed line: keys, keyboard, edit, delete", async ({ page }) => {
  await open(page)
  const lines = page.getByRole("list", { name: "سطورك المكتوبة بالكيبورد" })
  await more(page, "إدخال رياضي")
  const field = page.locator("math-field")
  await expect(field).toBeFocused()
  await page.keyboard.type("12(")
  for (const one of ["3", "x", "زائد", "1"]) await key(page, one).click()
  await page.keyboard.type(")")
  await key(page, "أس").click()
  await key(page, "3").click()
  await checkScreen(page, "typing")
  await page.keyboard.press("Enter")
  await expect(field).toHaveCount(0)
  await expect(key(page, "المزيد")).toBeFocused()
  await expect(lines.getByRole("listitem")).toHaveCount(1)
  await expect(lines.locator("[data-math-error]")).toHaveCount(0)
  const { typed } = await settled(page)
  expect(typed[0].replace(/\\left|\\right|\s/g, "")).toBe("$12(3x+1)^3$")

  await key(page, "تعديل السطر 1").click()
  await expect(field).toBeFocused()
  await page.keyboard.press("End")
  await page.keyboard.type("=0")
  await key(page, "أضف السطر").click()
  expect((await settled(page)).typed[0]).toContain("=0$")
  await key(page, "حذف السطر 1").click()
  await expect(lines).toHaveCount(0)
  await key(page, "تراجع").click()
  await expect(lines.getByRole("listitem")).toHaveCount(1)
  await more(page, "إدخال رياضي")
  await expect(field).toBeFocused()
  await page.keyboard.press("Escape")
  await expect(field).toHaveCount(0)
})

test("the server's limits on typed lines are said before they are met", async ({
  page,
}) => {
  await open(page, "", {
    saved: { revision: 1, strokes: [], typed: Array(199).fill("$x$") },
  })
  const full = page.locator("[data-lines-full]")
  await expect(full).toHaveCount(0)
  await more(page, "إدخال رياضي")
  const field = page.locator("math-field")
  await expect(field).toBeFocused()
  // 1,000 characters with the two dollars fit, and one more does not.
  const write = (length: number) =>
    field.evaluate((node, value) => {
      ;(node as HTMLElement & { value: string }).value = value
    }, "x".repeat(length))
  const count = await calls(page)
  await write(999)
  await key(page, "أضف السطر").click()
  await expect(page.locator("[data-line-too-long]")).toBeVisible()
  await page.waitForTimeout(800)
  expect(await calls(page)).toBe(count)
  await write(998)
  await key(page, "أضف السطر").click()
  await expect(field).toHaveCount(0)
  const { typed } = await settled(page)
  expect([typed.length, typed[199].length]).toEqual([200, 1000])
  await expect(full).toContainText("200 سطر")
  await key(page, "المزيد").click()
  await expect(
    page.locator("[data-menu=more]").getByRole("button", {
      name: "إدخال رياضي",
    }),
  ).toBeDisabled()
})

/** A correction of four written lines, a tenth of a column high each. */
const correction = (
  verdicts: Verdict[],
  more: Partial<Correction> = {},
): Correction => ({
  activity_id: "DEMO/p001/ex1",
  revision: 1,
  sample: true,
  complete: !verdicts.includes("unfinished"),
  lines: verdicts.map((verdict, index) => ({
    number: index + 1,
    box: [0.12, 0.05 + 0.12 * index, 0.35, 0.1 + 0.12 * index],
    typed: null,
    verdict,
    reason:
      verdict === "first_wrong"
        ? "ينقص هذا السطر الضرب في مشتقة الداخل."
        : null,
    model_step: index + 1,
  })),
  ...more,
})
async function correct(page: Page, verdicts: Verdict[]) {
  await open(page, "", { result: correction(verdicts) })
  const { draw } = await hand(page)
  for (const points of handwriting(...verdicts.map((_, i) => 60 + 77 * i)))
    await draw("mouse", points)
  await setSave(page, "saved")
  await key(page, "صحّح حلّي").click()
  return draw
}

test("«صحّح حلّي»: the first mistake, the rest, mending it, and the solution beside it", async ({
  page,
}) => {
  const draw = await correct(page, [
    "right",
    "right",
    "first_wrong",
    "follows_wrong",
  ])
  await expect(page.getByText("نراجع خطواتك")).toBeVisible()
  const result = page.getByRole("region", { name: "التصحيح" })
  await expect(result.getByRole("heading")).toHaveText("هنا أول خطأ")
  await expect(result).toContainText("ينقص هذا السطر الضرب في مشتقة الداخل.")
  // Nobody takes what the stand-in says for a correction.
  await expect(result.locator("[data-sample]")).toContainText("نتيجة تجريبية")
  await expect(page.locator("[data-verdict=right]")).toHaveCount(2)
  await expect(page.locator("[data-verdict=first_wrong]")).toHaveCount(1)
  await expect(page.getByText("من أثر السطر 3")).toHaveCount(0)
  // Each mark stands beside its own line, to the right of it.
  const view = await camera(page)
  const mark = (await page.locator("[data-line='2']").boundingBox())!
  const box = (await pad(page).boundingBox())!
  expect(mark.x - box.x).toBeCloseTo((0.35 * COLUMN + 14) * view.z + view.x, 0)
  expect(mark.y + mark.height / 2 - box.y).toBeCloseTo(
    0.195 * COLUMN * view.z + view.y,
    -1,
  )
  await expect(key(page, "صحّح حلّي")).toHaveCount(0)
  await checkScreen(page, "wrong")
  await key(page, "راجع الباقي").click()
  await expect(result).toContainText(
    "لا يوجد خطأ آخر. السطر 4 تغيّر بسبب السطر 3 فقط.",
  )
  await expect(page.getByText("من أثر السطر 3")).toBeVisible()

  await key(page, "قارن بحلّ المنصة").click()
  const model = page.getByRole("region", { name: "الحل" })
  await expect(model).toContainText("لم يُطابَق بعد مع كتاب المعلّم.")
  await expect(model.locator("li")).toHaveCount(3)
  await expect(model.locator("[data-marked]")).toContainText("135")
  await expect(page.getByRole("toolbar")).toHaveCount(0)
  await checkScreen(page, "compare")
  // It is looked at, and not written on.
  const count = await calls(page)
  await draw("mouse", line([60, 300], [90, 330]))
  await page.waitForTimeout(700)
  expect(await calls(page)).toBe(count)
  await key(page, "ارجع إلى ورقتك").click()
  await expect(result).toBeVisible()

  await key(page, "عدّل السطر").click()
  await expect(key(page, "ممحاة")).toHaveAttribute("aria-pressed", "true")
  await expect(page.getByText("قبل التعديل")).toBeVisible()
  await expect(key(page, "صحّح حلّي")).toBeVisible()
})

for (const [name, verdicts, title, words] of [
  ["right", ["right"], "الحل صحيح وكامل", "كل خطوة تتبع التي قبلها."],
  [
    "part",
    ["right", "right", "unfinished"],
    "صحيح حتى الآن",
    "السطران 1 و2 صحيحان. السطر 3 لم يكتمل، فلم نصحّحه.",
  ],
  [
    "unread",
    ["right", "unreadable"],
    "لم أستطع قراءة هذا السطر",
    "لم نحسبه خطأً. السطر 1 صحيح. ونكمل من السطر 2 بعد أن تعيد كتابته.",
  ],
] as [string, Verdict[], string, string][])
  test(`«صحّح حلّي»: ${name}`, async ({ page }) => {
    const draw = await correct(page, verdicts)
    const result = page.getByRole("region", { name: "التصحيح" })
    await expect(result.getByRole("heading")).toHaveText(title)
    await expect(result).toContainText(words)
    await checkScreen(page, `result-${name}`)
    // Writing on makes it another sheet: the marks go.
    await draw("mouse", line([300, 30], [330, 30]))
    await expect(page.locator("[data-line]")).toHaveCount(0)
    await expect(result).toHaveCount(0)
  })

test("with no model it says the correction is not ready, and nothing leaves the site", async ({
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
  await key(page, "صحّح حلّي").click()
  await expect(page.locator("[data-told]")).toHaveText("اكتب أول سطر من حلّك.")
  const { draw } = await hand(page)
  await draw("mouse", line([90, 30], [200, 30]))
  await key(page, "صحّح حلّي").click()
  await expect(card(page)).toContainText("التصحيح غير جاهز بعد")
  await expect(card(page)).toContainText("تقدر تقارن حلّك بنفسك.")
  await checkScreen(page, "not-ready")
  await key(page, "قارن بحلّ المنصة").click()
  await expect(page.getByRole("region", { name: "الحل" })).toBeVisible()
  await key(page, "ارجع إلى ورقتك").click()
  await expect(key(page, "صحّح حلّي")).toBeVisible()
  await more(page, "إدخال رياضي")
  await page.locator("math-field").waitFor()
  await page.keyboard.type("sqrt(x")
  await page.waitForTimeout(500)
  expect({ outside, missing }).toEqual({ outside: [], missing: [] })
})

test("while he writes, nothing is laid out again and no frame is long", async ({
  page,
}) => {
  test.slow()
  await open(page, "", {
    // A sheet that is half full already.
    saved: {
      revision: 1,
      strokes: Array.from({ length: 300 }, (_, i) =>
        stroke(
          [0.1 + 0.05 * (i % 15), 0.05 + 0.03 * Math.floor(i / 15)],
          [0.13 + 0.05 * (i % 15), 0.07 + 0.03 * Math.floor(i / 15)],
          { color: "blue", width: "thin" },
        ),
      ),
      typed: [],
    },
  })
  const { cdp, press } = await hand(page)
  await cdp.send("Performance.enable")
  const layouts = async () => {
    const { metrics } = await cdp.send("Performance.getMetrics")
    return metrics.find(({ name }) => name === "LayoutCount")?.value ?? 0
  }
  const width = small(page) ? 300 : 900
  const at = (i: number): At => [
    40 + ((i * 7) % width),
    160 + 60 * Math.sin(i / 9),
  ]
  await press("mousePressed", at(0), "pen", 0.5)
  for (let i = 1; i < 20; i++) await press("mouseMoved", at(i), "pen", 0.5)
  await page.waitForTimeout(150)
  const before = await layouts()
  await page.evaluate(() => {
    const kept = window as unknown as { frames: number[] }
    kept.frames = []
    let last = performance.now()
    requestAnimationFrame(function tick(now) {
      kept.frames.push(now - last)
      last = now
      requestAnimationFrame(tick)
    })
  })
  for (let i = 20; i < 500; i++) await press("mouseMoved", at(i), "pen", 0.5)
  const after = await layouts()
  const frames = await page.evaluate(
    () => (window as unknown as { frames: number[] }).frames,
  )
  await press("mouseReleased", at(500), "pen", 0)
  expect(after - before).toBe(0)
  // Another test runs beside this one, so this is only a floor: the numbers of
  // a quiet machine are in docs/mathlab-research.md.
  const sorted = [...frames].sort((a, b) => a - b)
  expect(sorted[Math.floor(sorted.length / 2)]).toBeLessThan(50)
  expect((await settled(page)).strokes).toHaveLength(301)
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
    await expect(paper(page)).toBeVisible()
    await page.waitForTimeout(150)
  }
  await openSheet()
  const { draw } = await hand(page)
  await pen(page, "قلم أخضر")
  await draw("mouse", line([100, 100], [280, 140]))
  await fromMenu(page, "إدخال رياضي")
  await expect(page.locator("math-field")).toBeFocused()
  await page.keyboard.type("x^2")
  // Escape closes the field and leaves the sheet open.
  await page.keyboard.press("Escape")
  await expect(page.locator("math-field")).toHaveCount(0)
  await expect(paper(page)).toBeVisible()
  // And so it does with the menu and a card.
  await key(page, "المزيد").click()
  await page.keyboard.press("Escape")
  await expect(page.locator("[data-menu]")).toHaveCount(0)
  await expect(paper(page)).toBeVisible()
  await expect(page.locator("[data-save-note]")).toHaveText("محفوظ")
  await openSheet()
  await expect
    .poll(async () => (await inkAt(page, [190, 120]))?.rgb)
    .toEqual([29, 107, 69])
})

test("inside the book page: a new sheet and the one before, just written", async ({
  page,
}) => {
  test.skip(!!process.env.API_PROXY_TARGET, "needs the stub's synthetic book")
  await signUp(page)
  await page.goto("/book/TEST_SE1/1")
  const press = (name: string) => key(page, name).click()
  const takeOld = async () => {
    await fromMenu(page, "أوراقك السابقة")
    await page
      .getByRole("list", { name: "أوراقك السابقة" })
      .getByRole("button")
      .first()
      .click()
    await expect(paper(page)).toBeVisible()
  }
  const { draw } = await hand(page)
  const [one, two]: At[] = [
    [180, 100],
    [180, 260],
  ]
  await press("MathLab، أتدرّب، الفرع a")
  await expect(paper(page)).toBeVisible()
  await draw("mouse", line([100, 100], [280, 100]))
  // Nothing here waits for the autosave: what is on the paper goes with it.
  await leave(page)
  await press("فيديو الشرح، أتدرّب، الفرع a")
  await press("حلّ لحالك")
  await expect(page.getByText(/^ورقة جديدة/)).toBeVisible()
  await expect(paper(page)).toBeVisible()
  expect(await inked(page, one)).toBe(false)
  await draw("mouse", line([100, 260], [280, 260]))
  await expect(page.getByText(/^ورقة جديدة/)).toBeHidden()
  await takeOld()
  await expect.poll(() => inked(page, one)).toBe(true)
  expect(await inked(page, two)).toBe(false)
  await takeOld()
  await expect.poll(() => inked(page, two)).toBe(true)
  expect(await inked(page, one)).toBe(false)
})

test("inside the book page: the correction is asked for once the sheet is saved", async ({
  page,
}) => {
  test.skip(!!process.env.API_PROXY_TARGET, "needs the stub's synthetic book")
  await signUp(page)
  await subscribe(page, "plus")
  const asked: { activity_id: string; revision: number }[] = []
  await page.route("**/practice/sheet/correction", async (route) => {
    asked.push(route.request().postDataJSON())
    await route.continue()
  })
  await page.goto("/book/TEST_SE1/3?mathlab=pr1.q1")
  await expect(paper(page)).toBeVisible()
  const { draw } = await hand(page)
  await draw("mouse", line([100, 100], [280, 100]))
  await key(page, "صحّح حلّي").click()
  await expect(card(page)).toContainText("التصحيح غير جاهز بعد")
  expect(asked).toEqual([{ activity_id: "TEST_SE1/p003/pr1.q1", revision: 1 }])

  // Looking at the solution is told to the server, as on the page.
  const told = page.waitForResponse("**/practice/solutions/opened")
  await key(page, "قارن بحلّ المنصة").click()
  expect((await told).status()).toBe(200)
  await expect(page.locator("[data-solution] li")).toHaveCount(4)
  await key(page, "ارجع إلى ورقتك").click()

  // Basic does not have it: it says so, and the sheet stays.
  await page.unroute("**/practice/sheet/correction")
  await page.route("**/practice/sheet/correction", (route) =>
    route.fulfill({
      status: 403,
      json: {
        code: "feature_not_in_plan",
        message: "هذه الميزة ليست ضمن باقتك. تبدأ من باقة Plus.",
      },
    }),
  )
  await key(page, "صحّح حلّي").click()
  await expect(card(page).locator("[data-locked]")).toContainText("باقة Plus")
  await key(page, "أغلق").click()
  expect(await inked(page, [180, 100])).toBe(true)
  // A hint is one press away, and its card closes again.
  await fromMenu(page, "تلميح")
  await expect(card(page).locator("[data-hint]")).toHaveCount(1)
  await page.screenshot({
    path: `.screenshots/mathlab-hint-${test.info().project.name}.png`,
  })
  await key(page, "التلميح الثاني").click()
  await expect(card(page).locator("[data-hint]")).toHaveCount(2)
  await expect(card(page)).toContainText("هذا آخر تلميح لهذا السؤال.")
  await key(page, "أغلق").click()
  await expect(card(page)).toHaveCount(0)
  await expect(screen(page)).toBeVisible()
})

test("inside the book page: another copy is newer, and the choice stands over the board", async ({
  page,
}) => {
  test.skip(!!process.env.API_PROXY_TARGET, "needs the stub's synthetic book")
  await signUp(page)
  await page.goto("/book/TEST_SE1/3?mathlab=pr1.q1")
  await expect(paper(page)).toBeVisible()
  const { draw } = await hand(page)
  await draw("mouse", line([100, 200], [280, 200]))
  await expect(page.locator("[data-save-note]")).toHaveText("محفوظ")
  const activity_id = "TEST_SE1/p003/pr1.q1"
  await practice(page, "sheet", {
    activity_id,
    base_revision: 1,
    started_from: null,
    strokes: [],
    typed: ["$1$"],
  })
  await draw("mouse", line([100, 260], [280, 260]))
  const conflict = page.locator("[data-conflict]")
  await expect(conflict).toBeVisible()
  await expect(page.locator("[data-save-note]")).toHaveText("لم يُحفظ")
  await page.screenshot({
    path: `.screenshots/mathlab-conflict-${test.info().project.name}.png`,
  })
  await key(page, "كمّل على كتابتي هون").click()
  await expect(conflict).toHaveCount(0)
  await expect(page.locator("[data-save-note]")).toHaveText("محفوظ")
  expect(await inked(page, [190, 260])).toBe(true)
  // The other copy was put away. Escape closes the list, and not the sheet.
  await fromMenu(page, "أوراقك السابقة")
  const list = page.getByRole("list", { name: "أوراقك السابقة" })
  await expect(list.getByRole("button")).toHaveCount(1)
  await page.screenshot({
    path: `.screenshots/mathlab-previous-${test.info().project.name}.png`,
  })
  await page.keyboard.press("Escape")
  await expect(list).toHaveCount(0)
  await expect(paper(page)).toBeVisible()
})

test("what may not be typed is shown as the book prints it", async ({
  page,
}) => {
  test.skip(!!process.env.API_PROXY_TARGET, "needs the stub's synthetic book")
  await signUp(page)
  const asked = page.locator("dialog [data-question]")
  await page.goto("/book/TEST_SE1/3?mathlab=pr1.q1")
  await expect(asked.locator("[data-typeset] .katex")).toBeVisible()
  await expect(asked.locator("img")).toHaveCount(0)
  // The same question in a book of a subject that may quote a verse.
  await page.route("**/library/books", async (route) => {
    const answer = await route.fetch()
    const { books } = await answer.json()
    await route.fulfill({
      json: {
        books: books.map((book: { title: string }) => ({
          ...book,
          title: "التربية الإسلامية",
        })),
      },
    })
  })
  await page.reload()
  await expect(asked.locator("img").first()).toBeVisible()
  await expect(asked.locator("[data-typeset]")).toHaveCount(0)
})

for (const look of ["light", "dark"] as const)
  test(`pictures of the sheet, ${look}`, async ({ page }) => {
    await page.addInitScript(
      (value) => localStorage.setItem("look", value),
      look,
    )
    const name = (one: string) => (look === "dark" ? `${one}-dark` : one)
    await open(page)
    await checkScreen(page, name("clean"))
    const { draw } = await hand(page)
    for (const points of handwriting(70, 130, 190)) await draw("pen", points)
    await setSave(page, "saved")
    await key(page, "المزيد").click()
    await checkScreen(page, name("menu"))
    await page.keyboard.press("Escape")
    if (small(page)) {
      await key(page, "القلم واللون").click()
      await checkScreen(page, name("pens"))
    }
    await open(page, "?prefill")
    await checkScreen(page, name("continued"))
  })

for (const width of [1024, 820])
  test(`on a tablet of ${width}: touch keys, and every tool in sight`, async ({
    page,
  }) => {
    await page.setViewportSize({ width, height: width === 820 ? 1180 : 768 })
    await open(page, "?prefill")
    for (const name of ["قلم أزرق", "قلم زهري", "ممحاة", "تحديد", "تراجع"])
      await expect(key(page, name)).toBeVisible()
    const { draw } = await hand(page)
    const { top, y } = await camera(page)
    await draw("pen", line([90, top + y + 40], [400, top + y + 40]))
    expect((await settled(page)).strokes).toHaveLength(1)
    await checkScreen(page, `tablet-${width}`)
  })
