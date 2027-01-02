import type { Page } from "@playwright/test"

import { call } from "./student"

const ok = async (asked: ReturnType<typeof call>) => {
  const { status, body } = await asked
  if (status > 299) throw new Error(`${status} ${JSON.stringify(body)}`)
  return body
}

/** Noon in Amman, this many days from today. */
export const noon = (days: number) => {
  const today = new Date(Date.now() + 3 * 3_600_000).toISOString().slice(0, 10)
  return new Date(
    Date.parse(`${today}T12:00:00+03:00`) + days * 86_400_000,
  ).toISOString()
}
const dayAt = (days: number) => noon(days).slice(0, 10)

/** Handing in the exam of a lesson: six right, one wrong, and two left. */
export async function handIn(page: Page, exam = "TEST-LESSON") {
  await ok(call(page, "POST", `exams/${exam}/attempts`, {}))
  const { exams } = await ok(call(page, "GET", "exams"))
  const { id } = exams.find((one: { id: string }) => one.id === exam).attempt
  const { questions } = await ok(call(page, "GET", `exams/attempts/${id}`))
  for (const [index, { id: question_id }] of questions.slice(0, 7).entries())
    await ok(
      call(page, "PUT", `exams/attempts/${id}/answers`, {
        question_id,
        option_id: index === 6 ? "b" : "a",
        sequence: index + 1,
      }),
    )
  await ok(call(page, "POST", `exams/attempts/${id}/submit`, {}))
  return id as string
}

/**
 * A student with a week behind them: places in two books, a written question,
 * tasks of seven days, answers of three weeks and an exam. All of it made up.
 */
export async function fillHome(page: Page) {
  for (const [book_id, number] of [
    ["TEST_WB1", 5],
    ["TEST_SE1", 3],
  ])
    await ok(
      call(page, "PUT", "practice/book-place", {
        book_id,
        page: number,
        activity_id: null,
        view: null,
      }),
    )
  await ok(
    call(page, "PUT", "practice/sheet", {
      activity_id: "TEST_SE1/p003/pr1.q1",
      base_revision: 0,
      started_from: null,
      strokes: [],
      typed: ["x = 1"],
    }),
  )

  // Each day has two tasks, given in its morning. Of today's, one is done.
  const lessons = [
    ["TEST_SE1", 1, 14 * 60],
    ["TEST_SE1", 6, 16 * 60],
  ] as const
  for (let ago = 6; ago >= 0; ago--) {
    await ok(
      call(page, "PUT", "plan/stub-clock", {
        now: noon(-ago).replace("09:00", "05:00"),
      }),
    )
    for (const [
      index,
      [book_id, first_page, start_minute],
    ] of lessons.entries()) {
      const task = await ok(
        call(page, "POST", "plan/tasks", {
          place: { book_id, first_page },
          day: dayAt(-ago),
          start_minute,
          minutes: 45,
        }),
      )
      if (index === 0 || ago % 3 === 1)
        await ok(
          call(page, "POST", `plan/tasks/${task.id}/done`, {
            version: task.version,
            done: true,
          }),
        )
    }
  }
  await ok(call(page, "PUT", "plan/stub-clock", { now: noon(0) }))

  const answers = [5, 9, 6, 12, 8, 14, 10, 7, 11, 3, 6, 4, 9, 5, 8, 12, 3]
  await ok(
    call(
      page,
      "POST",
      "progress/stub-answers",
      answers.map((right, index) => ({
        days_ago: index,
        book_id: index % 4 === 3 ? "TEST_WB1" : "TEST_SE1",
        first_page: index % 4 === 3 ? 4 : index % 2 ? 6 : 1,
        alone: right - (index % 3),
        with_help: index % 3,
        wrong: (index % 4) + 1,
        solution_opened: index % 2,
      })),
    ),
  )
  await handIn(page)
}
