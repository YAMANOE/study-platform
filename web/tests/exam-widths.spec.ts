import { randomUUID } from "node:crypto"
import { expect, type Page, test } from "@playwright/test"

import { expectPlayer, screen } from "./explain"
import { smallTargets } from "./keys"
import { call, makeAccount, subscribe } from "./student"

// The exam screens, the explanation and MathLab from the smallest phone to a
// wide window, by the keyboard alone, and with less motion.
test.skip(!!process.env.API_PROXY_TARGET, "needs the stub's exams and book")

async function enter(page: Page) {
  await makeAccount(page, `w_${randomUUID().replaceAll("-", "").slice(0, 12)}`)
  await expect(page).toHaveURL("/")
  await subscribe(page)
  await call(page, "POST", "students/me/devices", { name: "هاتفي" })
}

const SIZES = [
  [360, 640],
  [390, 844],
  [844, 390],
  [1024, 768],
  [1280, 800],
  [1440, 900],
] as const

/** Nothing is wider than the screen, and no key is off it or too small. */
async function fits(page: Page, inside = "body") {
  for (const [width, height] of SIZES) {
    await page.setViewportSize({ width, height })
    await page.waitForTimeout(150)
    const wrong = await page.locator(inside).evaluate((root) => {
      const wide = document.documentElement
      const found: string[] = []
      if (wide.scrollWidth > wide.clientWidth) found.push("scrolls sideways")
      for (const node of root.querySelectorAll("button, a, input, select")) {
        const box = node.getBoundingClientRect()
        if (box.width === 0 || node.closest("[data-leaf], .katex")) continue
        if (box.left < -1 || box.right > wide.clientWidth + 1)
          found.push(`off the screen: ${node.outerHTML}`)
      }
      return found
    })
    const keys = ["button", "a", "input", "select"]
    wrong.push(
      ...(await smallTargets(
        page,
        keys.map((one) => `${inside} ${one}`).join(),
        // A step's mark lies on the time line, and the line answers the press.
        "[data-leaf], .katex, .vf-mark",
      )),
    )
    expect(wrong, `at ${width}x${height}`).toEqual([])
  }
}

test("the exam screens fit every width", async ({ page }) => {
  await enter(page)
  await page.goto("/exams")
  await expect(page.locator("[data-exam]").first()).toBeVisible()
  await fits(page)
  await page.goto("/exams/TEST-UNIT")
  await expect(page.locator(".xm-lessons li").first()).toBeVisible()
  await fits(page)
  await page.getByRole("button", { name: "ابدأ الامتحان" }).click()
  await expect(page.locator("[data-question]")).toBeVisible()
  await fits(page)
  await page.setViewportSize({ width: 1280, height: 800 })
  await page.getByRole("button", { name: "راجع وسلّم" }).click()
  await fits(page)
  await page.setViewportSize({ width: 1280, height: 800 })
  await page.getByRole("button", { name: "سلّم الامتحان" }).click()
  await page.getByRole("button", { name: "سلّم الآن" }).click()
  await expect(page.locator("[data-receipt]")).toBeVisible()
  await fits(page)
  await page.getByRole("link", { name: "افتح النتيجة" }).click()
  await expect(page.locator("[data-review]")).toBeVisible()
  await fits(page)
})

test("the explanation and MathLab fit every width", async ({ page }) => {
  await enter(page)
  await page.goto("/book/TEST_SE1/1?video=ex2")
  await expectPlayer(page, "before")
  await fits(page, "dialog")
  await page.goto("/book/TEST_SE1/1?mathlab=ex2")
  await expect(screen(page).locator("[data-ink]")).toBeVisible()
  await fits(page, "dialog")
})

test("an exam by the keyboard alone, in the order it is read", async ({
  page,
}) => {
  await page.emulateMedia({ reducedMotion: "reduce" })
  await page.setViewportSize({ width: 1280, height: 800 })
  await enter(page)
  await page.goto("/exams/TEST-UNIT")
  await page.getByRole("button", { name: "ابدأ الامتحان" }).focus()
  await page.keyboard.press("Enter")
  const paper = page.locator("[data-question]")
  await expect(paper).toHaveAttribute("data-question", "q1")
  await page.getByRole("button", { name: "السؤال 9، فارغ" }).focus()
  // From the numbers to the question: its mark, then its choices in order.
  await page.keyboard.press("Tab")
  await expect(
    page.getByRole("button", { name: "علّم للمراجعة", exact: true }),
  ).toBeFocused()
  await page.keyboard.press("Tab")
  await expect(paper.locator("[data-option=a]")).toBeFocused()
  await page.keyboard.press("Tab")
  await page.keyboard.press("Space")
  await expect(paper.locator("[data-option=b]")).toHaveAttribute(
    "aria-pressed",
    "true",
  )
  // With less motion the ring is simply there.
  expect(
    await paper
      .locator("[data-option=b] .xm-letter path")
      .evaluate((ring) => getComputedStyle(ring).transitionDuration),
  ).toMatch(/^0s/)
  await page.getByRole("button", { name: "السؤال التالي" }).focus()
  await page.keyboard.press("Enter")
  await expect(paper).toHaveAttribute("data-question", "q2")
  // Read from its beginning: the title has the focus.
  await expect(page.getByRole("heading", { level: 1 })).toBeFocused()
})

test("with less motion a line of the board comes up whole", async ({
  page,
}) => {
  await page.emulateMedia({ reducedMotion: "reduce" })
  await enter(page)
  await page.goto("/book/TEST_SE1/1?video=ex2")
  await expectPlayer(page, "before")
  await screen(page).getByRole("button", { name: "شغّل الشرح" }).focus()
  await page.keyboard.press("Enter")
  await expectPlayer(page, "playing")
  const first = screen(page).locator('[data-step="1"]')
  await expect(first).toHaveAttribute("data-written", "true")
  const hidden = await first.evaluate(
    (row) =>
      [...row.querySelectorAll<HTMLElement>(".katex-base > *")].filter(
        (piece) => piece.style.visibility === "hidden",
      ).length,
  )
  expect(hidden).toBe(0)
})
