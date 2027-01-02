import { randomUUID } from "node:crypto"
import { expect, type Locator, type Page, test } from "@playwright/test"
import { smallTargets } from "./keys"
import { call, makeAccount, subscribe } from "./student"

// The plan (docs/api-planner.md) against the stub and its made-up book.
test.skip(!!process.env.API_PROXY_TARGET, "needs the stub's book")

/** Tuesday, in the middle of the task of 16:00. The boards' own moment. */
const NOW = "2027-01-12T16:21:00+03:00"
const [MONDAY, TUESDAY, WEDNESDAY, THURSDAY] = [
  "2027-01-11",
  "2027-01-12",
  "2027-01-13",
  "2027-01-14",
]
const FOUR = 16 * 60

const wide = () => test.info().project.name === "desktop"
const heading = (page: Page) => page.getByRole("heading", { level: 1 })
const told = (page: Page) => page.locator("[data-told]")
const block = (page: Page, id: string) => page.locator(`[data-task="${id}"]`)
const form = (page: Page) => page.locator("[data-task-form]")

const setTime = async (page: Page, now: string) => {
  await call(page, "PUT", "plan/stub-clock", { now })
  await page.clock.setFixedTime(new Date(now))
}

async function enter(page: Page, plan: "basic" | "plus" = "plus") {
  await makeAccount(page, `p_${randomUUID().replaceAll("-", "").slice(0, 12)}`)
  await subscribe(page, plan)
  await setTime(page, NOW)
}

type Asked = {
  minutes?: number
  first_page?: number
  activity_id?: string
  book_id?: string
}
async function add(
  page: Page,
  day: string | null = null,
  start_minute: number | null = null,
  { minutes = 45, book_id = "TEST_SE1", ...place }: Asked = {},
) {
  const { status, body } = await call(page, "POST", "plan/tasks", {
    place: {
      book_id,
      ...(place.activity_id ? {} : { first_page: 1 }),
      ...place,
    },
    day,
    start_minute,
    minutes,
  })
  expect(status, JSON.stringify(body)).toBe(201)
  return body
}

/** At an hour that has passed since. */
async function addBefore(page: Page, day: string, start: number) {
  await call(page, "PUT", "plan/stub-clock", {
    now: "2027-01-10T08:00:00+03:00",
  })
  const task = await add(page, day, start)
  await call(page, "PUT", "plan/stub-clock", { now: NOW })
  return task
}

const settings = (more: object = {}) => ({
  daily_limit_minutes: 120,
  session_minutes: 45,
  free: [],
  protected: [],
  exams: [],
  subjects: [],
  ...more,
})
const LESSON = {
  label: "حصة خصوصية",
  subject: "الرياضيات",
  weekday: 3,
  day: null,
  start_minute: FOUR,
  end_minute: FOUR + 90,
}
const save = (page: Page, more: object) =>
  call(page, "PUT", "plan/settings", { version: 0, settings: settings(more) })

async function check(page: Page, name: string) {
  await expect(heading(page)).toBeVisible()
  await page.evaluate(() => document.fonts.ready)
  const problems = await page.evaluate(() => {
    const found: string[] = []
    const root = document.documentElement
    if (root.scrollWidth > root.clientWidth) found.push("scrolls sideways")
    if (document.querySelectorAll("h1").length !== 1) found.push("not one h1")
    // What was asked for over the screen has a key of its own.
    const keys = [...document.querySelectorAll(".app-key-main")].filter(
      (one) => !one.closest("dialog, .pl-answer, .pl-mover"),
    )
    if (keys.length !== 1) found.push("not one main key")
    return found
  })
  problems.push(
    ...(await smallTargets(
      page,
      "a, button, select, input:not([type=checkbox]), label",
      "[data-grid]",
    )),
  )
  expect(problems).toEqual([])
  await page.screenshot({
    path: `.screenshots/planner-${name}-${test.info().project.name}.png`,
    fullPage: true,
  })
}

// --- a task by hand -----------------------------------------------------------------

test("the first task by hand, from the empty plan", async ({ page }) => {
  await enter(page, "basic")
  await page.goto("/today")
  await page.getByRole("button", { name: "أضف مهمة بيدك" }).click()
  await expect(form(page)).toBeVisible()
  const pick = (name: string) =>
    form(page).getByRole("combobox", { name, exact: true })
  await expect(pick("الكتاب")).toHaveValue("TEST_SE1")
  await pick("الدرس").selectOption({ label: "الوحدة 1، درس تالٍ" })
  // One question of it, or the whole lesson.
  await expect
    .poll(() => pick("المثال أو السؤال").locator("option").count())
    .toBeGreaterThan(1)
  await pick("الساعة").selectOption("17:30")
  await form(page).getByRole("button", { name: "أطول بربع ساعة" }).click()
  await expect(form(page).locator("[data-length]")).toHaveText("60 دقيقة")
  await check(page, "form")

  await form(page).getByRole("button", { name: "أضف المهمة" }).click()
  await expect(form(page)).toHaveCount(0)
  await expect(told(page)).toContainText("أُضيفت المهمة: اليوم 17:30.")
  const own = page.locator("[data-task]")
  await expect(own).toHaveAccessibleName("الرياضيات، درس تالٍ، 17:30، 60 دقيقة")
  await expect(page.locator("[data-no-plan]")).toHaveCount(0)

  await told(page).getByRole("button", { name: "تراجع" }).click()
  await expect(own).toHaveCount(0)
  await expect(told(page)).toContainText("رجع كما كان.")
})

test("the form says why a time cannot be, and closes by the phone's back button", async ({
  page,
}) => {
  await enter(page)
  await save(page, { protected: [LESSON], daily_limit_minutes: 60 })
  await add(page, TUESDAY, 17 * 60)
  await page.goto("/today")
  await page.getByRole("button", { name: "أضف مهمة بيدك" }).click()
  const dialog = form(page)
  const hour = dialog.getByRole("combobox", { name: "الساعة" })
  // It begins at the first hour with room, and says what the day comes to.
  await expect(hour).toHaveValue(String(17 * 60 + 45))
  await expect(dialog).toContainText("يصير مجموع يومك 90 دقيقة، وحدّك 60.")
  await dialog.getByRole("button", { name: "أبكر بربع ساعة" }).click()
  await expect(dialog).toContainText("هذا الوقت فيه الرياضيات حتى 17:45.")
  const key = dialog.getByRole("button", { name: "أضف المهمة" })
  await expect(key).toHaveAttribute("aria-disabled", "true")
  await key.click({ force: true })
  await expect(dialog).toBeVisible()
  await hour.selectOption("16:00")
  await expect(dialog).toContainText("هذا الوقت مضى.")
  await dialog.getByRole("button", { name: "الأربعاء 13" }).click()
  await hour.selectOption("16:30")
  await expect(dialog).toContainText("هذا الوقت فيه حصة خصوصية حتى 17:30.")
  await dialog.getByRole("button", { name: "بلا موعد" }).click()
  await expect(hour).toHaveCount(0)
  await expect(key).toHaveAttribute("aria-disabled", "false")

  await page.goBack()
  await expect(dialog).toHaveCount(0)
  await expect(heading(page)).toHaveText("اليوم")
  await page.goForward()
  await expect(dialog).toBeVisible()
  await page.keyboard.press("Escape")
  await expect(dialog).toHaveCount(0)
})

// --- the day --------------------------------------------------------------------------

test("a day: what is now leads it, and a pressed block takes its place", async ({
  page,
}) => {
  await enter(page)
  await save(page, {
    protected: [
      { ...LESSON, weekday: 2, start_minute: 1140, end_minute: 1200 },
    ],
    exams: [{ subject: "الرياضيات", day: TUESDAY }],
  })
  const done = await addBefore(page, TUESDAY, 14 * 60 + 15)
  await call(page, "POST", `plan/tasks/${done.id}/done`, {
    version: 1,
    done: true,
  })
  const now = await addBefore(page, TUESDAY, FOUR)
  const later = await add(page, TUESDAY, 17 * 60 + 30, { first_page: 6 })
  const loose = await add(page, TUESDAY)
  await page.goto("/today")

  const panel = page.getByRole("region", { name: "التالي" })
  await expect(panel).toContainText("الآن")
  await expect(panel).toContainText("الرياضيات، 45 دقيقة")
  await expect(
    panel.getByRole("link", { name: "ابدأ مهمة اليوم" }),
  ).toBeVisible()
  await expect(block(page, now.id)).toHaveAttribute("aria-pressed", "true")
  await expect(block(page, done.id)).toContainText("أنجزتها")
  await expect(page.locator("[data-now] time")).toHaveText("16:21")
  await expect(page.locator("[data-exams]")).toHaveText("امتحان الرياضيات")
  await expect(page.locator("[data-protected]")).toHaveAccessibleName(
    "الرياضيات، حصة خصوصية، من 19:00 إلى 20:00، وقت محميّ",
  )
  await check(page, "day")

  // A block is as high as its task is long, and stands at its hour.
  const place = async (one: Locator) => (await one.boundingBox()) as Box
  type Box = NonNullable<Awaited<ReturnType<Locator["boundingBox"]>>>
  const [first, second] = [
    await place(block(page, now.id)),
    await place(block(page, later.id)),
  ]
  expect(first.height).toBe(46)
  expect(second.y - first.y).toBeCloseTo(1.5 * 64, 0)
  expect((await place(block(page, loose.id))).y).toBeLessThan(first.y)

  await block(page, later.id).click()
  await expect(panel).toContainText("درس تالٍ")
  await expect(panel).toContainText("اليوم 17:30")
  await block(page, done.id).click()
  await expect(
    panel.getByRole("link", { name: "افتحها للمراجعة" }),
  ).toBeVisible()
  // Not ready is said, and nothing pretends.
  await expect(page.locator("[data-not-ready]")).toContainText("خفّف يومي")
})

test("starting a task opens its place in the book, and completes nothing", async ({
  page,
}) => {
  await enter(page)
  const { body } = await call(page, "GET", "library/books/TEST_SE1/pages/3")
  const question = body.elements.find(
    ({ type }: { type: string }) => type === "question",
  )
  const task = await add(page, TUESDAY, 17 * 60, { activity_id: question.id })
  await page.goto("/today")
  await page.getByRole("link", { name: "ابدأ مهمة اليوم" }).click()
  await expect(page).toHaveURL(
    `/book/TEST_SE1/3?open=${question.id.split("/").at(-1)}`,
  )
  await expect
    .poll(async () => {
      const { body } = await call(page, "GET", `plan/tasks/${task.id}`)
      return [body.state, body.done_by]
    })
    .toEqual(["started", null])
  await page.goto("/today")
  await expect(page.getByRole("region", { name: "التالي" })).toContainText(
    "كمّل مهمة اليوم",
  )
})

// --- the week -------------------------------------------------------------------------

const middleOf = async (one: Locator) => {
  const box = await one.boundingBox()
  if (!box) throw new Error("not on the screen")
  return { x: box.x + box.width / 2, y: box.y + 20 }
}

/** To the hour of a day, on the grid of the week. */
async function dragTo(page: Page, one: Locator, day: number, hour: number) {
  const from = await middleOf(one)
  const grid = await page.locator("[data-grid]").boundingBox()
  if (!grid) throw new Error("no grid")
  const x = grid.x + grid.width - 56 - ((grid.width - 56) / 7) * (day + 0.5)
  // The finger holds the block 20 px under its top edge.
  const y = grid.y + 64 + (hour - 14) * 64 + 20
  await page.mouse.move(from.x, from.y)
  await page.mouse.down()
  await page.mouse.move(from.x + 12, from.y + 12)
  await page.mouse.move(x, y, { steps: 4 })
}

test("a wide screen: a task is dragged, asked about, moved and taken back", async ({
  page,
}) => {
  test.skip(!wide(), "a phone has its own way")
  await enter(page)
  await save(page, { protected: [LESSON] })
  const task = await add(page, TUESDAY, 18 * 60)
  const loose = await add(page, null, null, { first_page: 6 })
  const done = await addBefore(page, MONDAY, 15 * 60)
  await call(page, "POST", `plan/tasks/${done.id}/done`, {
    version: 1,
    done: true,
  })
  await page.goto("/week")
  await check(page, "week")

  const slot = page.locator("[data-slot]")
  const ask = page.getByRole("region", { name: "نقل المهمة" })
  await dragTo(page, block(page, task.id), 4, 15)
  await expect(slot).toHaveAttribute("data-slot", "free")
  await expect(slot).toHaveText("15:00")
  await page.mouse.up()
  await expect(ask).toContainText("من اليوم 18:00 إلى الخميس 15:00")
  await check(page, "week-ask")
  // Nothing has moved until the yes.
  const day = async (id: string) =>
    (await call(page, "GET", `plan/tasks/${id}`)).body.day
  expect(await day(task.id)).toBe(TUESDAY)
  await ask.getByRole("button", { name: "أرجعها" }).click()
  await expect(ask).toHaveCount(0)

  await dragTo(page, block(page, task.id), 4, 15)
  await page.mouse.up()
  await ask.getByRole("button", { name: "انقلها" }).click()
  await expect(told(page)).toContainText("نُقلت إلى الخميس 15:00.")
  expect(await day(task.id)).toBe(THURSDAY)
  await told(page).getByRole("button", { name: "تراجع" }).click()
  await expect(told(page)).toContainText("رجع كما كان.")
  expect(await day(task.id)).toBe(TUESDAY)

  // Over a protected time, into the past, and one that is done.
  await dragTo(page, block(page, task.id), 3, 17)
  await expect(slot).toHaveText("محجوز")
  await page.mouse.up()
  await expect(told(page)).toContainText("هذا الوقت محجوز. اختر وقتًا فارغًا.")
  await dragTo(page, block(page, task.id), 0, 17)
  await expect(slot).toHaveText("وقت مضى")
  await page.mouse.up()
  await expect(told(page)).toContainText("هذا الوقت مضى. اختر وقتًا قادمًا.")
  await dragTo(page, block(page, done.id), 5, 17)
  await expect(slot).toHaveCount(0)
  await page.mouse.up()
  await expect(told(page)).toContainText("منجزة، وتبقى في مكانها.")
  await expect(ask).toHaveCount(0)
  await expect(page).toHaveURL("/week")

  // From the list, one without a time. Escape is a no.
  const line = page.locator(`[data-line="${loose.id}"]`)
  await line.scrollIntoViewIfNeeded()
  const from = await middleOf(line)
  await page.mouse.move(from.x, from.y)
  await page.mouse.down()
  await page.mouse.move(from.x + 12, from.y + 12)
  // The lists are under the hours: at the edge of the window the page comes.
  await page.mouse.move(from.x, 8)
  await expect.poll(() => page.evaluate(() => window.scrollY)).toBe(0)
  const box = await page.locator("[data-grid]").boundingBox()
  if (!box) throw new Error("no grid")
  await page.mouse.move(
    box.x + (box.width - 56) / 14,
    box.y + 64 + 2 * 64 + 20,
    { steps: 4 },
  )
  await page.mouse.up()
  await expect(ask).toContainText("من بلا موعد إلى السبت 16:00")
  await page.keyboard.press("Escape")
  await expect(ask).toHaveCount(0)
  await expect(line).toBeVisible()

  // A press without a drag opens it.
  await block(page, task.id).click()
  await expect(page).toHaveURL(`/task/${task.id}`)
})

test("a phone: the week is a list, and a task gets another time without dragging", async ({
  page,
}) => {
  test.skip(wide(), "a wide screen has its hours")
  await enter(page)
  await save(page, { protected: [LESSON] })
  const task = await add(page, TUESDAY, 18 * 60)
  const missed = await addBefore(page, MONDAY, 15 * 60)
  await page.goto("/week")
  await expect(page.locator(".pl-agenda-day")).toHaveText([
    "بلا موعد",
    "الأربعاء 13",
  ])
  await check(page, "week")

  await block(page, missed.id).click()
  const sheet = page.getByRole("region", { name: "المهمة" })
  await expect(sheet).toContainText("أمس 15:00، 45 دقيقة، فات موعدها.")
  await expect(sheet.getByRole("link", { name: "افتح المهمة" })).toBeVisible()
  await sheet.getByRole("button", { name: "غيّر الموعد" }).click()
  await sheet.getByRole("button", { name: "الأربعاء 13" }).click()
  await sheet.getByRole("combobox", { name: "الساعة" }).selectOption("17:00")
  await expect(sheet).toContainText("هذا الوقت فيه حصة خصوصية حتى 17:30.")
  await sheet.getByRole("button", { name: "أبعد بربع ساعة" }).click()
  await sheet.getByRole("button", { name: "أبعد بربع ساعة" }).click()
  await expect(sheet).toContainText("من أمس 15:00 إلى الأربعاء 17:30")
  await check(page, "week-move")
  await sheet.getByRole("button", { name: "انقلها" }).click()
  await expect(sheet).toHaveCount(0)
  await expect(told(page)).toContainText("نُقلت إلى الأربعاء 17:30.")
  await expect(block(page, missed.id)).toContainText("17:30")
  await expect(block(page, task.id)).toContainText("18:00")
})

test("a week over the end of a year, and the one after it", async ({
  page,
}) => {
  await enter(page)
  const thursday = "2026-12-31T10:00:00+03:00"
  await setTime(page, thursday)
  const old = await add(page, "2026-12-31", FOUR)
  const young = await add(page, "2027-01-02", FOUR)
  const next = await add(page, "2027-01-03", FOUR)
  await page.goto("/week")
  await expect(page.locator("[data-task]")).toHaveCount(2)
  await expect(block(page, old.id)).toHaveAccessibleName(/اليوم 16:00/)
  await expect(block(page, young.id)).toHaveAccessibleName(/السبت 16:00/)
  await page.getByRole("link", { name: "الأسبوع التالي" }).click()
  await expect(block(page, next.id)).toBeVisible()
  await expect(page.locator("[data-task]")).toHaveCount(1)
})

// --- one task --------------------------------------------------------------------------

test("every state of a task is said in its own words", async ({ page }) => {
  await enter(page)
  const plan = await add(page, TUESDAY, 18 * 60)
  const missed = await addBefore(page, MONDAY, FOUR)
  const free = await add(page)
  const moved = await add(page, TUESDAY, 19 * 60)
  await call(page, "PATCH", `plan/tasks/${moved.id}`, {
    version: 1,
    when: { day: WEDNESDAY, start_minute: FOUR },
  })
  const going = await add(page, TUESDAY, 17 * 60)
  await call(page, "POST", `plan/tasks/${going.id}/start`, {})
  const done = await add(page, TUESDAY)
  await call(page, "POST", `plan/tasks/${done.id}/done`, {
    version: 1,
    done: true,
  })
  const panel = page.getByRole("region", { name: "المهمة" })
  for (const [name, { id }, words] of [
    [
      "plan",
      plan,
      ["في موعدها", "اليوم 18:00", "حتى 18:45", "ابدأ مهمة اليوم"],
    ],
    ["going", going, ["بدأتها", "اليوم 17:00", "كمّل مهمة اليوم"]],
    ["done", done, ["أنجزتها", "افتحها للمراجعة", "لم أنجزها بعد"]],
    [
      "missed",
      missed,
      ["فات موعدها أمس 16:00", "محفوظة حتى تختار لها وقتًا.", "ابدأها الآن"],
    ],
    ["moved", moved, ["نُقلت من اليوم 19:00", "الأربعاء 16:00"]],
    ["free", free, ["بلا موعد", "تبقى ظاهرة في خطتك.", "ابدأها الآن"]],
  ] as const) {
    await page.goto(`/task/${id}`)
    await expect(page.locator("[data-task-page]")).toBeVisible()
    for (const word of words) await expect(panel).toContainText(word)
    // The page itself, from the library (D255).
    await expect(page.locator("[data-left-page] img")).toBeVisible()
    await check(page, `task-${name}`)
  }
  // Only what has an hour can be pinned to it.
  await expect(panel.getByRole("button", { name: "ثبّت الموعد" })).toHaveCount(0)
})

test("a task is pinned, ticked, changed and removed, each with a way back", async ({
  page,
}) => {
  await enter(page)
  const { id } = await add(page, TUESDAY, 18 * 60)
  await page.goto("/week")
  await page.goto(`/task/${id}`)
  const back = told(page).getByRole("button", { name: "تراجع" })
  const state = async () => (await call(page, "GET", `plan/tasks/${id}`)).body

  await page.getByRole("button", { name: "ثبّت الموعد" }).click()
  await expect(told(page)).toContainText("لا يتغيّر الموعد إلا إذا غيّرته أنت.")
  await expect(
    page.getByRole("button", { name: "الموعد مثبّت" }),
  ).toHaveAttribute("aria-pressed", "true")
  await back.click()
  await expect(page.getByRole("button", { name: "ثبّت الموعد" })).toBeVisible()

  await page.getByRole("button", { name: "أنجزت المهمة" }).click()
  await expect(page.locator("[data-task-page=done]")).toBeVisible()
  expect(await state()).toMatchObject({ state: "done", done_by: "student" })
  await back.click()
  await expect(page.locator("[data-task-page=planned]")).toBeVisible()

  await page.getByRole("link", { name: "عدّل المهمة" }).click()
  await form(page)
    .getByRole("combobox", { name: "الدرس", exact: true })
    .selectOption({ label: "الوحدة 1، درس تالٍ" })
  await check(page, "form-edit")
  await form(page).getByRole("button", { name: "احفظ التعديل" }).click()
  await expect(heading(page)).toHaveText("درس تالٍ")

  await page.getByRole("button", { name: "احذف المهمة" }).click()
  await expect(page).toHaveURL("/today")
  await expect(told(page)).toContainText("حُذفت المهمة.")
  await expect(block(page, id)).toHaveCount(0)
  await back.click()
  await expect(block(page, id)).toBeVisible()
  // One that is gone says so.
  await page.goto(`/task/${randomUUID()}`)
  await expect(page.getByRole("alert")).toContainText(
    "لم تعد هذه المهمة في خطتك.",
  )
})

test("a change made on an older task is refused in the server's words", async ({
  page,
}) => {
  await enter(page)
  const { id } = await add(page, TUESDAY, 18 * 60)
  await page.goto(`/task/${id}`)
  await expect(page.getByRole("button", { name: "ثبّت الموعد" })).toBeVisible()
  await call(page, "PATCH", `plan/tasks/${id}`, { version: 1, minutes: 60 })
  await page.getByRole("button", { name: "ثبّت الموعد" }).click()
  await expect(page.getByRole("alert")).toHaveText(
    "تغيّرت هذه المهمة من مكان آخر. هذه آخر حالة لها.",
  )
  await expect(page.getByRole("region", { name: "المهمة" })).toContainText(
    "60 دقيقة",
  )
})

test("by keyboard alone a task gets another time", async ({ page }) => {
  await enter(page)
  const { id } = await add(page, TUESDAY, 18 * 60)
  await page.goto(`/task/${id}`)
  await page.getByRole("button", { name: "غيّر الموعد" }).focus()
  await page.keyboard.press("Enter")
  const mover = page.locator("[data-mover]")
  await expect(mover).toContainText("اختر يومًا أو ساعة.")
  // The pin, which stands beside it, then the days.
  for (const _ of ["pin", "today", "tomorrow"]) await page.keyboard.press("Tab")
  await expect(mover.getByRole("button", { name: "الأربعاء 13" })).toBeFocused()
  await page.keyboard.press("Space")
  await expect(mover).toContainText("من اليوم 18:00 إلى الأربعاء 18:00")
  await mover.getByRole("button", { name: "انقلها" }).focus()
  await page.keyboard.press("Enter")
  await expect(mover).toHaveCount(0)
  await expect(page.getByRole("region", { name: "المهمة" })).toContainText(
    "نُقلت من اليوم 18:00",
  )
})

// --- making a plan ----------------------------------------------------------------------

test("a plan is made: hours, a preview, another limit, then the yes and its way back", async ({
  page,
}) => {
  await enter(page)
  await page.goto("/today")
  await page.getByRole("link", { name: "أنشئ خطتي" }).click()
  await expect(page).toHaveURL("/arrange")
  const panel = page.getByRole("region", { name: "الخطة" })
  const apply = panel.getByRole("button", { name: "اعتمد الخطة" })
  // No hour is taken for free that the student did not call so (D144).
  await expect(panel).toContainText("متى تدرس؟")
  await expect(apply).toHaveAttribute("aria-disabled", "true")
  await check(page, "arrange-empty")

  for (const day of ["الأربعاء", "الخميس"])
    await page.getByRole("button", { name: `أضف وقتًا إلى ${day}` }).click()
  await expect(panel).toContainText("3 جلسات")
  await page.getByRole("button", { name: "أضف وقتًا محميًّا" }).click()
  await expect(panel).toContainText("اكتب اسمًا لكل وقت محميّ.")
  await page.getByRole("textbox", { name: "اسم الوقت المحميّ" }).fill("رياضة")
  await page.getByRole("button", { name: "أضف امتحانًا" }).click()
  await page.getByLabel("يوم الامتحان").fill("2027-01-20")
  await expect(page.locator("[data-sessions] .pl-block")).toHaveCount(3)
  const compare = page.locator("[data-compare] button")
  await expect(compare).toHaveCount(3)
  await expect(compare.nth(1)).toHaveAttribute("aria-pressed", "true")
  await check(page, "arrange")
  await compare.first().click()
  await expect(page.locator("[data-limit]")).toHaveText("60 دقيقة")
  await expect(panel).toContainText("60 دقيقة في اليوم على الأكثر")

  // The preview changed nothing.
  const week = () => call(page, "GET", "plan?first=2027-01-10&last=2027-01-23")
  expect((await week()).body.empty).toBe(true)
  await expect(apply).toHaveAttribute("aria-disabled", "false")
  await apply.click()
  await expect(page).toHaveURL("/week")
  await expect(told(page)).toContainText("اعتُمدت الخطة: 3 مهام.")
  await expect(page.locator("[data-task]")).toHaveCount(2)

  // Why it is there is the planner's own rule, and no guess.
  await page.locator("[data-task]").first().click()
  if (!wide()) await page.getByRole("link", { name: "افتح المهمة" }).click()
  const why = page.getByText("امتحان هذه المادة قريب، فجاءت أولًا.")
  await expect(why).toBeHidden()
  await page.getByRole("button", { name: "لماذا هذه المهمة؟" }).click()
  await expect(why).toBeVisible()
  // Also long after the short word is gone.
  await page.goto("/week")
  await page.getByRole("button", { name: "تراجع عن آخر خطة" }).click()
  await expect(told(page)).toContainText("رجعت خطتك كما كانت.")
  expect((await week()).body.tasks).toEqual([])
  await expect(
    page.getByRole("button", { name: "تراجع عن آخر خطة" }),
  ).toHaveCount(0)
})

test("what changed since the preview is shown again before it is applied", async ({
  page,
}) => {
  await enter(page)
  await save(page, {
    free: [{ weekday: 3, start_minute: 960, end_minute: 1140 }],
  })
  await page.goto("/arrange")
  const apply = page.getByRole("button", { name: "اعتمد الخطة" })
  await expect(apply).toHaveAttribute("aria-disabled", "false")
  await add(page, THURSDAY)
  await apply.click()
  await expect(page.getByRole("alert")).toContainText(
    "تغيّر شيء منذ أن رأيت المعاينة.",
  )
  await expect(page.getByRole("region", { name: "الخطة" })).toContainText(
    "تبقى مهمة واحدة كما هي",
  )
  await apply.click()
  await expect(page).toHaveURL("/week")
})

test("Basic arranges its week by hand, and is told where the planner begins", async ({
  page,
}) => {
  await enter(page, "basic")
  await page.goto("/arrange")
  const panel = page.getByRole("region", { name: "الخطة" })
  await expect(
    panel.locator("[data-locked=feature_not_in_plan]"),
  ).toContainText("هذه الميزة ليست ضمن باقتك. تبدأ من باقة Plus.")
  await expect(page.getByRole("button", { name: "اعتمد الخطة" })).toHaveCount(0)
  await check(page, "arrange-basic")
  await page.getByRole("button", { name: "أضف وقتًا محميًّا" }).click()
  await page.getByRole("textbox", { name: "اسم الوقت المحميّ" }).fill("رياضة")
  await panel.getByRole("button", { name: "احفظ أوقاتي" }).click()
  await expect(told(page)).toContainText("حُفظت أوقاتك.")
  const { body } = await call(page, "GET", "plan/setup")
  expect(body.settings.protected[0]).toMatchObject({
    label: "رياضة",
    weekday: 0,
  })
})

test("without a subscription the plan says what it needs", async ({ page }) => {
  await makeAccount(page, `p_${randomUUID().replaceAll("-", "").slice(0, 12)}`)
  await page.goto("/today")
  await expect(page.locator("[data-no-plan] [data-locked]")).toBeVisible()
  await expect(page.getByRole("button", { name: "أضف مهمة بيدك" })).toHaveCount(
    0,
  )
  await page.goto("/arrange")
  await expect(page.locator("[data-locked]")).toBeVisible()
})

test.describe("less motion", () => {
  test.use({ contextOptions: { reducedMotion: "reduce" } })

  test("nothing of the plan moves on its own", async ({ page }) => {
    await enter(page)
    const { id } = await add(page, TUESDAY, 18 * 60)
    for (const path of [
      "/",
      "/week",
      `/task/${id}`,
      "/arrange",
      "/?add=none",
    ]) {
      await page.goto(path)
      await expect(heading(page)).toBeVisible()
      expect(await page.evaluate(() => document.getAnimations().length)).toBe(0)
    }
  })
})
