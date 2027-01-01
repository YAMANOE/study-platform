import { randomUUID } from "node:crypto"
import { expect, type Locator, type Page, test } from "@playwright/test"

import { drawn, leaf, small } from "./leaf"
import { makeAccount, subscribe } from "./student"

// Family 1 of the keys, «صافٍ»: what each key is, in every state.
test.skip(!!process.env.API_PROXY_TARGET, "needs the stub's synthetic book")

/** On «خطتي» before there is a plan. */
const PLAN_KEY = "افتح موادي"

async function enter(page: Page) {
  await makeAccount(page, `k_${randomUUID().replaceAll("-", "").slice(0, 12)}`)
  await expect(page).toHaveURL("/")
  await subscribe(page)
  await page.goto("/today")
}

const boxOf = async (one: Locator) => {
  const box = await one.boundingBox()
  if (!box) throw new Error("not on the screen")
  return box
}

/** What a finger meets above and below the middle, this far from it. */
const meets = (one: Locator, away: number) =>
  one.evaluate((node, away) => {
    node.scrollIntoView({ block: "center" })
    const { x, y, width, height } = node.getBoundingClientRect()
    return [-away, away].map((by) => {
      const top = document.elementFromPoint(x + width / 2, y + height / 2 + by)
      return !!top && node.contains(top)
    })
  }, away)

test("the main key is as wide as its words, flat, and answers a press", async ({
  page,
}) => {
  await enter(page)
  const key = page.getByRole("link", { name: PLAN_KEY, exact: true }).first()
  await expect(key).toHaveClass(/app-key-main/)
  const { width, height } = await boxOf(key)
  expect(height).toBe(small(page) ? 44 : 40)
  // Twenty at each side of the words, and never the width of its panel.
  expect(width).toBeLessThan(160)
  await expect(key).toHaveCSS("border-bottom-width", "0px")
  await expect(key).toHaveCSS("box-shadow", "none")
  await expect(key).toHaveCSS("border-radius", "8px")
  await expect(key).toHaveCSS("background-color", "rgb(20, 110, 226)")
  if (!small(page)) {
    await key.hover()
    await expect(key).toHaveCSS("background-color", "rgb(16, 93, 194)")
    await page.mouse.down()
    await expect(key).toHaveCSS("background-color", "rgb(12, 74, 156)")
    // Nothing moves: only the colour answers.
    expect(await boxOf(key)).toEqual(expect.objectContaining({ width, height }))
    await page.mouse.move(0, 0)
    await page.mouse.up()
  }

  await page.keyboard.press("Tab")
  await key.focus()
  await expect(key).toHaveCSS("outline", "2px solid rgb(31, 30, 36)")
  await expect(key).toHaveCSS("outline-offset", "2px")
})

test("a key that waits or cannot be pressed keeps its size", async ({
  page,
}) => {
  await enter(page)
  const key = page.locator(".app-key-main").first()
  const before = await boxOf(key)
  await key.evaluate((node) => {
    node.ariaDisabled = "true"
  })
  await expect(key).toHaveCSS("background-color", "rgba(31, 30, 36, 0.06)")
  await expect(key).toHaveCSS("color", "rgb(92, 92, 102)")
  expect(await boxOf(key)).toEqual(before)
  await key.evaluate((node) => {
    node.ariaBusy = "true"
  })
  await expect(key).toHaveCSS("background-color", "rgb(20, 110, 226)")
  expect(await boxOf(key)).toEqual(before)
  const moves = () =>
    key.evaluate((node) => [
      getComputedStyle(node).transitionDuration,
      getComputedStyle(node, "::after").animationName,
    ])
  expect(await moves()).toEqual(["0.12s, 0.12s", "app-turn"])
  await page.emulateMedia({ reducedMotion: "reduce" })
  expect(await moves()).toEqual(["0s", "none"])
})

test("the plan has one blue thing: the day and the view are only marked", async ({
  page,
}) => {
  await enter(page)
  await expect(page.locator(".app-key-main")).toHaveCount(1)
  const blue = await page.evaluate(() =>
    [...document.querySelectorAll("a, button, b, span")]
      .filter(
        (one) =>
          getComputedStyle(one).backgroundColor === "rgb(20, 110, 226)" &&
          // The assistant's round key floats over every screen.
          !one.matches("[data-assistant]") &&
          one.getBoundingClientRect().width > 0,
      )
      .map((one) => one.textContent),
  )
  expect(blue).toEqual([PLAN_KEY])
  if (small(page))
    for (const one of await page.locator(".app-two > *").all())
      expect(await meets(one, 21)).toEqual([true, true])
})

test("a chip above a question is small to the eye and 44 to the thumb", async ({
  page,
}) => {
  await enter(page)
  await page.goto("/book/TEST_SE1/3")
  await drawn(page)
  const chips = page.locator("[data-open]")
  for (const chip of await chips.all()) {
    expect((await boxOf(chip)).height).toBe(28)
    if (small(page)) expect(await meets(chip, 21)).toEqual([true, true])
  }
  if (!small(page)) return
  await page.getByRole("button", { name: "كبّر السؤال 2" }).click()
  await expect(leaf(page)).toHaveAttribute("data-leaf", "larger")
  await page.waitForTimeout(300)
  const keys = page.locator("[data-open], [data-rest] button")
  expect(await keys.count()).toBeGreaterThan(3)
  for (const key of await keys.all()) {
    expect((await boxOf(key)).height).toBe(32)
    expect(await meets(key, 21)).toEqual([true, true])
  }
})
