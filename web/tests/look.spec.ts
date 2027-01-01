import { randomUUID } from "node:crypto"
import { expect, type Page, test } from "@playwright/test"

import { fillHome } from "./home"
import { call, makeAccount, subscribe } from "./student"

// Light and dark: on every signed-in route, without a flash, and never before
// the log-in.
test.skip(!!process.env.API_PROXY_TARGET, "needs the stub's book and exams")

const MATHS = encodeURIComponent("الرياضيات")
const END = "/book/TEST_SE1/lesson/1"
const theme = (page: Page) =>
  page.evaluate(() => document.documentElement.dataset.theme ?? "light")

async function enter(page: Page) {
  await makeAccount(page, `d_${randomUUID().replaceAll("-", "").slice(0, 12)}`)
  await subscribe(page, "pro")
}

/**
 * Words that are too faint, and in the dark a surface that stayed light. What is
 * printed stays as printed: a page, a cut of it, a cover.
 */
const faults = (page: Page, dark: boolean) =>
  page.evaluate((dark) => {
    const PRINTED =
      ".app-paper, .bk-leaf, .bk-mini, .ex-clip, .sj-picture, .sj-door-picture:has(img), .cv, .hm-hero-page, img, .pl-page svg"
    const canvas = document.createElement("canvas").getContext("2d", {
      willReadFrequently: true,
    })
    const read = (colour: string) => {
      if (!canvas) throw new Error("no canvas")
      canvas.clearRect(0, 0, 1, 1)
      canvas.fillStyle = colour
      canvas.fillRect(0, 0, 1, 1)
      const [r, g, b, a] = canvas.getImageData(0, 0, 1, 1).data
      return { rgb: [r, g, b], alpha: a / 255 }
    }
    const light = (rgb: number[]) => {
      const [r, g, b] = rgb.map((value) => {
        const share = value / 255
        return share <= 0.03928
          ? share / 12.92
          : ((share + 0.055) / 1.055) ** 2.4
      })
      return 0.2126 * r + 0.7152 * g + 0.0722 * b
    }
    const mix = (over: { rgb: number[]; alpha: number }, under: number[]) =>
      over.rgb.map(
        (value, i) => value * over.alpha + under[i] * (1 - over.alpha),
      )
    /** What is behind the words, or none where it is a picture or a gradient. */
    const behind = (node: Element | null): number[] | undefined => {
      if (!node) return dark ? [11, 26, 51] : [234, 244, 254]
      const style = getComputedStyle(node)
      if (style.backgroundImage !== "none") return undefined
      const own = read(style.backgroundColor)
      if (own.alpha > 0.99) return own.rgb
      // What floats is not over its parent.
      const under = behind(node.parentElement)
      return under && mix(own, under)
    }
    const found = new Set<string>()
    const scope = document.querySelector("dialog[open]") ?? document.body
    for (const node of scope.querySelectorAll<HTMLElement>("*")) {
      if (node.closest(PRINTED) || !node.checkVisibility()) continue
      if (
        node.closest("[aria-hidden=true], [inert], .sr-only, .fr-side, .fr-bar")
      )
        continue
      const style = getComputedStyle(node)
      const box = node.getBoundingClientRect()
      const own = read(style.backgroundColor)
      const name = `${node.tagName}.${node.getAttribute("class") ?? ""}`
      if (
        dark &&
        box.width > 24 &&
        box.height > 24 &&
        own.alpha > 0.5 &&
        light(own.rgb) > 0.4 &&
        !node.matches(
          ".pl-plus, .xm-plus, .app-tell, .pl-told, .hm-tip, .hm-ticked",
        )
      )
        found.add(`light surface: ${name} ${style.backgroundColor}`)
      const words = [...node.childNodes].some(
        (one) => one.nodeType === 3 && one.textContent?.trim(),
      )
      if (!words || box.width === 0 || Number(style.opacity) < 1) continue
      if (node.closest("[aria-disabled=true], :disabled, .katex-mathml"))
        continue
      const ground = behind(node)
      if (!ground) continue
      const ink = mix(read(style.color), ground)
      const [a, b] = [light(ink), light(ground)]
      const contrast = (Math.max(a, b) + 0.05) / (Math.min(a, b) + 0.05)
      const size = Number.parseFloat(style.fontSize)
      const large =
        size >= 24 || (size >= 18.66 && Number(style.fontWeight) >= 700)
      if (contrast < (large ? 3 : 4.5))
        found.add(
          `${contrast.toFixed(2)}: ${name} «${node.textContent?.trim().slice(0, 24)}»`,
        )
    }
    return [...found]
  }, dark)

test("every signed-in route in the dark: no light surface left, and words that can be read", async ({
  page,
}) => {
  test.setTimeout(240_000)
  await enter(page)
  await fillHome(page)
  await page.evaluate(() => localStorage.setItem("look", "dark"))

  const today = await call(page, "GET", "progress/home")
  const task = today.body.today_tasks[1].id
  const attempt = today.body.exams[0].attempt_id
  const routes = [
    "/",
    "/?sheet=answers",
    "/?sheet=tasks",
    "/?sheet=books",
    "/?sheet=exams",
    `/?sheet=task&at=${task}`,
    "/today",
    "/today?add=none",
    "/week",
    "/arrange",
    "/left/TEST_SE1",
    `/task/${task}`,
    "/subjects",
    `/subjects/12/${MATHS}`,
    "/book/TEST_SE1",
    "/book/TEST_SE1/3",
    "/book/TEST_SE1/3?open=pr1.q1",
    "/book/TEST_SE1/1?video=ex1",
    "/book/TEST_SE1/1?mathlab=ex1",
    END,
    `${END}/summary`,
    `${END}/test`,
    "/progress",
    `/progress/12/${MATHS}`,
    "/progress/mistakes",
    "/exams",
    "/exams/TEST-UNIT",
    `/result/${attempt}`,
    "/devices",
    "/plan",
    "/plan/consent",
    "/recovery-code",
    "/nothing-here",
  ]
  for (const dark of [true, false]) {
    await page.evaluate(
      (look) => localStorage.setItem("look", look),
      dark ? "dark" : "light",
    )
    for (const [index, path] of routes.entries()) {
      await page.goto(path)
      await expect(page.locator("h1, h2").first()).toBeVisible()
      await expect(page.getByText("جارٍ التحميل…")).toHaveCount(0)
      await page.waitForTimeout(450)
      expect.soft(await theme(page), path).toBe(dark ? "dark" : "light")
      expect
        .soft(await faults(page, dark), `${path} ${dark ? "dark" : "light"}`)
        .toEqual([])
      if (dark)
        await page.screenshot({
          path: `.screenshots/dark-${String(index).padStart(2, "0")}-${path
            .replace(/[?&=%]/g, "-")
            .replace(/\/(result|task)\/.*/, "/$1")
            .replace(/-at-.*/, "")
            .replaceAll("/", "_")
            .replaceAll(
              MATHS.replaceAll("%", "-"),
              "maths",
            )}-${test.info().project.name}.png`,
        })
    }
  }
})

test("the running exam and handing it in are dark too", async ({ page }) => {
  await enter(page)
  await page.evaluate(() => localStorage.setItem("look", "dark"))
  await page.goto("/exams/TEST-LESSON")
  await page.getByRole("button", { name: "ابدأ الامتحان" }).click()
  await expect(page.locator("[data-question]")).toBeVisible()
  expect(await theme(page)).toBe("dark")
  expect(await faults(page, true)).toEqual([])
  await page.screenshot({
    path: `.screenshots/dark-exam-${test.info().project.name}.png`,
  })
  // The look can be changed from the paper itself, which has no side panel.
  const look = page.getByRole("button", { name: "بدّل المظهر" })
  await look.click()
  expect(await theme(page)).toBe("light")
  await look.click()
  await page.reload()
  await expect(page.locator("[data-question]")).toBeVisible()
  expect(await theme(page)).toBe("dark")

  if (test.info().project.name === "phone")
    await page.getByRole("button", { name: "الأسئلة" }).click()
  await page.getByRole("button", { name: "راجع وسلّم" }).last().click()
  await expect(page.getByRole("heading", { level: 1 })).toHaveText(
    "قبل التسليم",
  )
  expect(await faults(page, true)).toEqual([])
  await page.screenshot({
    path: `.screenshots/dark-exam-submit-${test.info().project.name}.png`,
  })
  await page.getByRole("button", { name: "سلّم الامتحان" }).click()
  await expect(page.getByRole("alertdialog")).toBeVisible()
  expect(await faults(page, true)).toEqual([])
  await page.getByRole("button", { name: "سلّم الآن" }).click()
  await expect(page.locator("[data-receipt]")).toBeVisible()
  expect(await faults(page, true)).toEqual([])
})

test("the choice is the device's: three looks, kept, and the system's by itself", async ({
  page,
}) => {
  await enter(page)
  expect(await theme(page)).toBe("light")
  await page.emulateMedia({ colorScheme: "dark" })
  await expect.poll(() => theme(page)).toBe("dark")
  await page.getByRole("button", { name: "الإعدادات" }).click()
  const pick = (name: string) => page.getByRole("radio", { name })
  await expect(pick("حسب الجهاز")).toBeChecked()
  await pick("فاتح").click()
  expect(await theme(page)).toBe("light")
  await pick("فاتح").press("ArrowLeft")
  await expect(pick("داكن")).toBeChecked()
  await expect(pick("داكن")).toBeFocused()
  await page.emulateMedia({ colorScheme: "light" })
  expect(await theme(page)).toBe("dark")
  await page.keyboard.press("Escape")
  await page.reload()
  expect(await theme(page)).toBe("dark")
  const moon = page.getByRole("button", { name: "بدّل المظهر" })
  if (await moon.count()) {
    await moon.click()
    expect(await theme(page)).toBe("light")
    await moon.click()
    expect(await theme(page)).toBe("dark")
  }
})

test("nothing flashes: the page is dark before the app begins", async ({
  page,
}) => {
  await enter(page)
  await page.evaluate(() => localStorage.setItem("look", "dark"))
  // The app itself never arrives.
  await page.route(/\.js$|\.js\?/, (route) => route.abort())
  await page.goto("/subjects", { waitUntil: "domcontentloaded" })
  expect(await theme(page)).toBe("dark")
  await expect(page.locator("body")).toHaveCSS(
    "background-color",
    "rgb(11, 26, 51)",
  )
})

test("the pages before the log-in keep their own colours", async ({ page }) => {
  await page.emulateMedia({ colorScheme: "dark" })
  await page.goto("/login")
  await page.evaluate(() => localStorage.setItem("look", "dark"))
  for (const path of ["/login", "/", "/signup", "/recover"]) {
    await page.goto(path)
    await expect(page.locator("h1").first()).toBeVisible()
    expect(await theme(page), path).toBe("light")
  }
  await enter(page)
  await expect.poll(() => theme(page)).toBe("dark")
  await page.getByRole("button", { name: "الإعدادات" }).click()
  await page.getByRole("button", { name: "تسجيل الخروج" }).click()
  await expect(page).toHaveURL("/login")
  await expect.poll(() => theme(page)).toBe("light")
})

test("what is printed stays as printed, with our marks on it", async ({
  page,
}) => {
  await enter(page)
  await fillHome(page)
  await page.evaluate(() => localStorage.setItem("look", "dark"))
  await page.goto("/book/TEST_SE1")
  await expect(page.locator(".bk-leaf .bk-mark")).toHaveCSS(
    "background-color",
    "rgb(217, 250, 228)",
  )
  await page.goto("/book/TEST_SE1/3")
  await expect(page.locator(".bk-leaf").first()).toHaveCSS(
    "background-color",
    "rgb(255, 255, 255)",
  )
})
