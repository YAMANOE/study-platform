// «لوحتي», its sheets and «موادي» of the stand-in backend, following docs/api-student-summary.md. Places, sheets, tasks
// and exams are the student's own in the stub. Answers to the bank, which has no screen yet, are given by a test.
import { exams } from "./stub-exams.mjs"
import { plan } from "./stub-plan.mjs"
import {
  bookPage,
  books,
  lessonActivities,
  lessons,
} from "./synthetic-book.mjs"

/** What each call needs: a feature, or the consent alone. */
export const summaryRule = (at) =>
  ({
    "progress/practice": "progress.record",
    "progress/tasks": "plan.manual_week",
    "progress/exams": "exam.results",
  })[at] ?? (/^progress\/books\/./.test(at) ? "progress.record" : undefined)
export const isSummary = (at) =>
  /^progress\/(home|practice|tasks|books|exams|stub-answers)(\/|$)/.test(at)

const addDays = (day, count) =>
  new Date(Date.parse(day) + count * 86_400_000).toISOString().slice(0, 10)
const COUNTS = ["right", "alone", "with_help", "wrong", "solution_opened"]
const REST = { solved_later: 0, right_in_exams: 0, wrong_in_exams: 0 }

const sum = (rows) =>
  Object.assign(
    Object.fromEntries(
      COUNTS.map((name) => [
        name,
        rows.reduce((total, one) => total + one[name], 0),
      ]),
    ),
    REST,
  )

const lessonOf = (book_id, first_page) => {
  const found = lessons[book_id]?.find((one) => one.first_page === first_page)
  if (!found) return null
  const { last_page, prepared, ...rest } = found
  return { book_id, ...rest }
}

export function summary(student, session, request, raw, csrfOk) {
  const { pathname, searchParams } = new URL(request.url, "http://stub")
  const at = pathname.replace("/api/v1/", "")
  if (!isSummary(at)) return undefined
  if (at === "progress/stub-answers") {
    student.answered = JSON.parse(raw)
    return [200, {}]
  }
  const read = (path) =>
    plan(student, { method: "GET", url: `/api/v1/${path}` }, "", csrfOk)[1]
  const { today } = read("plan?first=2027-01-01&last=2027-01-01")

  const rows = (student.answered ?? []).map(({ days_ago, ...one }) => ({
    day: addDays(today, -days_ago),
    subject: books.find(({ id }) => id === one.book_id)?.title ?? null,
    lesson: lessonOf(one.book_id, one.first_page),
    ...one,
    right: one.alone + one.with_help,
    ...REST,
  }))
  const within = (first, last) =>
    rows.filter(({ day }) => day >= first && day <= last)
  const period = (count, length) => {
    const first = addDays(today, 1 - count * length)
    const points = Array.from({ length: count }, (_, index) => {
      const from = addDays(first, index * length)
      const to = addDays(from, length - 1)
      return { first: from, last: to, ...sum(within(from, to)) }
    })
    const all = sum(within(first, today))
    const before = within(addDays(first, -count * length), addDays(first, -1))
    const previous = before.length ? sum(before) : null
    const change = previous && all.right - previous.right
    return { first, last: today, ...all, points, previous, change }
  }

  const places = student.places ?? []
  const onHome = ({ id, title, kind, grade, semester, page_count }) => {
    const place = places.find(({ book_id }) => book_id === id)
    return {
      book_id: id,
      subject: title,
      kind,
      grade,
      semester,
      page_count,
      place: place
        ? {
            page: place.page,
            printed_page_number: place.printed_page_number,
            share: place.page / page_count,
            saved_at: place.saved_at,
          }
        : null,
    }
  }
  const own = books.filter(({ grade }) => grade === student.profile.grade)

  const tasksOf = (first, last) => {
    const { tasks } = read(`plan?first=${first}&last=${last}`)
    const count = (some) => {
      const done = some.filter(({ state }) => state === "done")
      const minutes = (list) => list.reduce((all, one) => all + one.minutes, 0)
      return {
        planned: some.length,
        done: done.length,
        planned_minutes: minutes(some),
        done_minutes: minutes(done),
      }
    }
    const days = []
    for (let day = first; day <= last; day = addDays(day, 1)) {
      const mine = tasks.filter((one) => one.day === day)
      days.push({ day, ...count(mine), tasks: mine })
    }
    return { first, last, ...count(tasks), days }
  }

  const handedIn = () => {
    const ask = (path) =>
      exams(student, session, {
        method: "GET",
        url: `/api/v1/${path}`,
        headers: {},
      })
    return ask("exams")[1]
      .exams.filter(({ attempt }) => attempt?.state === "submitted")
      .flatMap((exam) => {
        const [status, result] = ask(`exams/attempts/${exam.attempt.id}/result`)
        return status === 200 ? [{ exam, result }] : []
      })
      .map(({ exam, result }) => ({
        attempt_id: exam.attempt.id,
        title: exam.title,
        subject: exam.subject,
        kind: exam.kind,
        submitted_at: result.receipt.submitted_at,
        score: result.score,
        total_marks: result.total_marks,
        correct: result.correct,
        wrong: result.wrong,
        blank: result.blank,
        lessons: [
          {
            lesson: exam.lesson
              ? lessonOf(exam.lesson.book_id, exam.lesson.first_page)
              : null,
            correct: result.correct,
            wrong: result.wrong,
            blank: result.blank,
            questions: result.questions.map(({ outcome }, index) => ({
              number: index + 1,
              outcome,
            })),
          },
        ],
      }))
      .sort((a, b) => b.submitted_at.localeCompare(a.submitted_at))
  }

  const written = (id) => {
    const { strokes = [], typed = [] } =
      student.practice?.get(`practice/sheet ${id}`) ?? {}
    return strokes.length + typed.length > 0
  }
  const lessonsIn = (id) =>
    lessons[id].map(({ prepared, ...one }) => {
      const asked = lessonActivities(id, one.first_page).filter(
        ({ kind }) => kind === "question",
      )
      const done = asked.filter(({ activity_id }) => written(activity_id))
      const all = asked.length > 0 && done.length === asked.length
      return {
        book_id: id,
        ...one,
        printed_page_number:
          bookPage(id, one.first_page)?.printed_page_number ?? null,
        state: all ? "done" : done.length ? "in_progress" : "not_started",
        questions: asked.length,
        written: done.length,
        hints: 0,
        solutions: 0,
      }
    })
  const shelved = (book) => {
    const all = lessonsIn(book.id)
    const total = (name) => all.reduce((count, one) => count + one[name], 0)
    return {
      ...onHome(book),
      cover_url: book.cover_url,
      questions: total("questions"),
      written: total("written"),
    }
  }

  if (at === "progress/home") {
    const week = tasksOf(addDays(today, -6), today)
    const [last] = places
    const read_last = last && books.find(({ id }) => id === last.book_id)
    const lesson =
      last &&
      lessons[last.book_id].find(
        ({ first_page, last_page }) =>
          first_page <= last.page && last.page <= last_page,
      )
    const done = handedIn()
    const opened = places.map(({ book_id }) =>
      books.find(({ id }) => id === book_id),
    )
    return [
      200,
      {
        today,
        stopped: last
          ? {
              ...onHome(read_last),
              lesson: lesson ? lessonOf(last.book_id, lesson.first_page) : null,
              activity: last.activity_id
                ? {
                    activity_id: last.activity_id,
                    kind: "question",
                    label: null,
                    number: null,
                  }
                : null,
              view: last.view,
            }
          : null,
        today_tasks: week.days.at(-1).tasks,
        tasks: student.plan.tasks.length
          ? { ...week, days: week.days.map(({ tasks, ...day }) => day) }
          : null,
        practice: rows.length
          ? { days: period(7, 1), weeks: period(8, 7) }
          : null,
        books: [...opened, ...own.filter((one) => !opened.includes(one))].map(
          onHome,
        ),
        exams: done
          .slice(0, 5)
          .map(({ lessons: _, correct, wrong, blank, ...exam }) => exam),
        more_exams: done.length > 5,
      },
    ]
  }

  const [first, last] = ["first", "last"].map((one) => searchParams.get(one))
  if (at === "progress/tasks") return [200, { today, ...tasksOf(first, last) }]
  if (at === "progress/practice") {
    const found = within(first, last)
    const by = (keyOf) => {
      const groups = new Map()
      for (const one of found)
        groups.set(keyOf(one), [...(groups.get(keyOf(one)) ?? []), one])
      return [...groups.values()]
    }
    const lessonRows = by((one) => `${one.book_id} ${one.first_page}`).map(
      (group) => ({
        subject: group[0].subject,
        book_id: group[0].book_id,
        first_page: group[0].first_page,
        lesson: group[0].lesson,
        ...sum(group),
        can_practise: true,
      }),
    )
    // Five rows a page, whatever is asked for, so that there is a second one.
    const page = Number(searchParams.get("page") ?? 1)
    return [
      200,
      {
        first,
        last,
        began_on: rows.map(({ day }) => day).sort()[0] ?? null,
        count: sum(found),
        days: [],
        subjects: by(({ subject }) => subject).map((group) => ({
          subject: group[0].subject,
          ...sum(group),
        })),
        most_wrong: lessonRows
          .filter(({ wrong }) => wrong > 0)
          .sort((a, b) => b.wrong - a.wrong)
          .slice(0, 5),
        rows: found.slice((page - 1) * 5, page * 5),
        total: found.length,
        page,
        items_per_page: 5,
        has_more: page * 5 < found.length,
      },
    ]
  }
  if (at === "progress/exams")
    return [200, { exams: handedIn(), has_more: false }]
  if (at === "progress/books") return [200, { books: own.map(shelved) }]
  const book = books.find(({ id }) => at === `progress/books/${id}`)
  if (!book) return [404, { code: "book_not_found" }]
  return [200, { ...shelved(book), lessons: lessonsIn(book.id) }]
}

/** Covers drawn for the tests: a plain sheet of one colour, with a band. */
const drawn = (colour) =>
  Buffer.from(
    `<svg xmlns="http://www.w3.org/2000/svg" width="276" height="400"><rect width="276" height="400" fill="${colour}"/><rect y="250" width="276" height="60" fill="#ffffff" opacity=".6"/></svg>`,
  )
const COVERS = {
  TEST_SE1: drawn("#1d8f4e"),
  TEST_H11: drawn("#c98a62"),
  // Not loaded: it stands under «غير جاهزة بعد».
  PH12_SE1: drawn("#0679f8"),
}
const urlOf = (id) => `/api/v1/library/books/${id}/cover`

export function covers({ method, url }) {
  if (method !== "GET") return undefined
  if (url === "/api/v1/library/covers")
    return [
      200,
      {
        covers: Object.keys(COVERS).map((book_id) => ({
          book_id,
          cover_url: urlOf(book_id),
        })),
      },
    ]
  const id = url.match(/^\/api\/v1\/library\/books\/(\w+)\/cover$/)?.[1]
  if (!id) return undefined
  return COVERS[id]
    ? [200, COVERS[id], { "Content-Type": "image/svg+xml" }]
    : [404, { code: "no_cover" }]
}
