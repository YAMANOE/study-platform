// «خطتي» of the stand-in backend, following docs/api-planner.md. Its planner is a small one: a session for each lesson,
// the subjects in turn. The rule itself is tested in the backend.
import { createHash, randomUUID } from "node:crypto"

import { bookPage, books, lessons, preparedPages } from "./synthetic-book.mjs"

const SMART = ["plan/preview", "plan/apply", "plan/undo"]
/** The feature a request needs, and whether it stays open after a plan. */
export const planRule = (method, at) =>
  SMART.includes(at)
    ? ["plan.smart", false]
    : ["plan.manual_week", method === "GET"]

const two = (count) => String(count).padStart(2, "0")
const clock = (minute) => `${two(Math.floor(minute / 60))}:${two(minute % 60)}`
/** Jordan's wall clock, which is three hours ahead of UTC. */
const wall = (at) => {
  const local = new Date(at.getTime() + 3 * 3_600_000)
  return {
    today: local.toISOString().slice(0, 10),
    minute: local.getUTCHours() * 60 + local.getUTCMinutes(),
  }
}
const addDays = (day, count) =>
  new Date(Date.parse(day) + count * 86_400_000).toISOString().slice(0, 10)
const weekday = (day) => new Date(day).getUTCDay()

const DEFAULTS = {
  daily_limit_minutes: 120,
  session_minutes: 45,
  free: [],
  protected: [],
  exams: [],
  subjects: [],
}

const bookOf = (id) => books.find((one) => one.id === id)
const placeOf = (book_id, lesson) => {
  if (!lesson) return null
  const { last_page, prepared, ...rest } = lesson
  return { book_id, ...rest }
}

export function plan(student, request, raw, csrfOk, takeStudy) {
  const { pathname, searchParams } = new URL(request.url, "http://stub")
  const path = pathname.replace("/api/v1/", "")
  if (!/^plan(\/|$)/.test(path)) return undefined
  student.plan ??= {
    tasks: [],
    version: 0,
    settings: DEFAULTS,
    done: new Map(),
  }
  const kept = student.plan
  // Only here: the tests say what time it is.
  if (path === "plan/stub-clock") {
    kept.now = JSON.parse(raw).now
    return [200, {}]
  }
  const { today, minute } = wall(kept.now ? new Date(kept.now) : new Date())
  const what = path.slice("plan/".length)

  const stateOf = (task) => {
    if (task.done_by) return "done"
    const over =
      task.start_minute !== null &&
      !task.started &&
      task.start_minute + task.minutes <= minute
    if (task.day && (task.day < today || (task.day === today && over)))
      return "missed"
    return task.started ? "started" : "planned"
  }
  const shown = (task) => {
    const { removed, before, started, replaced, ...rest } = task
    const book = bookOf(task.book_id)
    return {
      ...rest,
      subject: book.title,
      book_kind: book.kind,
      printed_page_number:
        bookPage(task.book_id, task.page)?.printed_page_number ?? null,
      state: stateOf(task),
      can_undo: !!before,
    }
  }
  const protectedOn = (day) =>
    kept.settings.protected
      .filter((one) => one.day === day || one.weekday === weekday(day))
      .map(({ weekday: _, ...one }) => ({ ...one, day }))
  const inOrder = (a, b) =>
    (a.day ?? "").localeCompare(b.day ?? "") ||
    (a.start_minute ?? 9999) - (b.start_minute ?? 9999)
  const mine = () => kept.tasks.filter((one) => !one.removed).sort(inOrder)

  if (request.method === "GET") {
    if (what === "setup") return [200, setup(student, kept, today)]
    const id = path.match(/^plan\/tasks\/(.+)$/)?.[1]
    if (id) {
      const task = mine().find((one) => one.id === id)
      return task ? [200, shown(task)] : [404, { code: "plan_task_not_found" }]
    }
    const [first, last] = ["first", "last"].map((one) => searchParams.get(one))
    const days = []
    for (let day = first; day <= last; day = addDays(day, 1)) days.push(day)
    return [
      200,
      {
        today,
        minute,
        tasks: mine()
          .filter(({ day }) => day && day >= first && day <= last)
          .map(shown),
        waiting: mine()
          .filter(
            ({ day, done_by }) =>
              !done_by && (!day || (day < today && day < first)),
          )
          .map(shown),
        protected: days.flatMap(protectedOn),
        exams: kept.settings.exams.filter(
          ({ day }) => day >= first && day <= last,
        ),
        daily_limit_minutes: kept.version
          ? kept.settings.daily_limit_minutes
          : null,
        empty: kept.tasks.length === 0,
        last_plan: kept.round ?? null,
      },
    ]
  }

  if (!csrfOk) return [403, { detail: "CSRF token validation failed" }]
  const sent = JSON.parse(raw)
  if (what === "preview") return [200, propose(student, kept, sent, today)]
  const operation = request.headers["idempotency-key"]
  if (!operation) return [400, { code: "operation_id_required" }]
  if (kept.done.has(operation)) return kept.done.get(operation)
  const elsewhere = takeStudy()
  if (elsewhere) return elsewhere

  const refuse = (status, code, message, more) => [
    status,
    { code, message, ...more },
  ]
  const standing = ({ day, start_minute }, minutes, own, moved = true) => {
    if (!day) return undefined
    if (
      moved &&
      (day < today ||
        (day === today && start_minute !== null && start_minute < minute))
    )
      return refuse(422, "plan_time_past", "هذا الوقت مضى. اختر وقتًا قادمًا.")
    if (start_minute === null) return undefined
    const by = [
      ...mine()
        .filter((one) => one.id !== own && one.day === day)
        .filter((one) => one.start_minute !== null)
        .map((one) => ({
          from: one.start_minute,
          until: one.start_minute + one.minutes,
          name: bookOf(one.book_id).title,
        })),
      ...protectedOn(day).map((one) => ({
        from: one.start_minute,
        until: one.end_minute,
        name: one.label,
      })),
    ].find(
      (one) => start_minute < one.until && one.from < start_minute + minutes,
    )
    return (
      by &&
      refuse(
        409,
        "plan_time_taken",
        `هذا الوقت فيه ${by.name} حتى ${clock(by.until)}.`,
      )
    )
  }
  const answer = change()
  if (answer[0] < 300) kept.done.set(operation, answer)
  return answer

  function change() {
    if (what === "settings" || what === "apply") {
      if (sent.version !== kept.version)
        return refuse(
          409,
          "plan_settings_changed",
          "تغيّرت أوقاتك من مكان آخر. افتح الصفحة من جديد لتراها.",
        )
      if (what === "settings") {
        kept.settings = sent.settings
        kept.version += 1
        return [200, { version: kept.version, settings: kept.settings }]
      }
      const seen = propose(student, kept, sent.settings, today)
      if (seen.fingerprint !== sent.fingerprint)
        return refuse(
          409,
          "plan_preview_stale",
          "تغيّر شيء منذ أن رأيت المعاينة. هذه معاينة جديدة، راجعها ثم اعتمدها.",
        )
      kept.settings = sent.settings
      kept.version += 1
      kept.round = randomUUID()
      for (const one of mine().filter(makesWay))
        Object.assign(one, { removed: true, replaced: kept.round })
      for (const one of seen.sessions)
        kept.tasks.push({
          ...task(one.book_id, one.lesson.first_page),
          origin: "planner",
          reason: one.reason,
          day: one.day,
          start_minute: one.start_minute,
          minutes: one.minutes,
          round: kept.round,
        })
      return [200, { id: kept.round, added: seen.sessions.length }]
    }
    if (what === "undo") {
      if (!kept.round) return [409, { code: "plan_nothing_to_undo" }]
      for (const one of kept.tasks) {
        if (one.round === kept.round && one.version === 1) one.removed = true
        if (one.replaced === kept.round) one.removed = false
      }
      const id = kept.round
      kept.round = undefined
      return [200, { id, removed: 0, brought_back: 0 }]
    }
    if (what === "tasks") {
      const refused = standing(sent, sent.minutes)
      if (refused) return refused
      const { place, ...rest } = sent
      const added = { ...task(place.book_id, place.first_page, place), ...rest }
      kept.tasks.push(added)
      return [201, shown(added)]
    }

    const [, id, step] = what.match(/^tasks\/([^/]+)(?:\/(\w+))?$/) ?? []
    const found = kept.tasks.find((one) => one.id === id)
    if (!found || (found.removed && step !== "undo"))
      return [404, { code: "plan_task_not_found" }]
    if (step === "start") {
      if (!found.started && !found.done_by) {
        found.started = true
        found.version += 1
      }
      return [200, shown(found)]
    }
    if (sent.version !== found.version)
      return refuse(
        409,
        "plan_task_changed",
        "تغيّرت هذه المهمة من مكان آخر. هذه آخر حالة لها.",
        { task: shown(found) },
      )
    if (step === "undo") {
      if (!found.before)
        return refuse(
          409,
          "plan_nothing_to_undo",
          "لا يوجد تغيير يمكن التراجع عنه.",
        )
      const refused = standing(found.before, found.before.minutes, id, false)
      if (refused) return refused
      const { version } = found
      Object.assign(found, found.before, {
        before: undefined,
        version: version + 1,
      })
      return [200, shown(found)]
    }
    const { before: _, ...before } = found
    before.removed ??= false
    if (step === "remove") {
      Object.assign(found, { before, removed: true })
      found.version += 1
      return [200, { id, version: found.version }]
    }
    if (step === "done") {
      Object.assign(found, { before, done_by: sent.done ? "student" : null })
      found.version += 1
      return [200, shown(found)]
    }
    if (found.done_by)
      return refuse(409, "plan_task_done", "هذه المهمة منجزة، وتبقى في مكانها.")
    const when = sent.when ?? found
    const moved =
      when.day !== found.day || when.start_minute !== found.start_minute
    const minutes = sent.minutes ?? found.minutes
    const refused =
      (moved || minutes !== found.minutes) && standing(when, minutes, id, moved)
    if (refused) return refused
    found.before = before
    if (moved) {
      found.moved_from = found.day && {
        day: found.day,
        start_minute: found.start_minute,
      }
      Object.assign(found, { day: when.day, start_minute: when.start_minute })
    }
    if (sent.place) {
      const { book_id, first_page } = sent.place
      const { id: __, version, ...rest } = task(book_id, first_page, sent.place)
      for (const name of ["book_id", "lesson", "page", "last_page"])
        found[name] = rest[name]
      found.activity_id = rest.activity_id
    }
    found.minutes = minutes
    found.pinned = (sent.pinned ?? found.pinned) && found.start_minute !== null
    found.version += 1
    return [200, shown(found)]
  }
}

const makesWay = (one) =>
  one.origin === "planner" && !one.pinned && !one.started && !one.done_by

/** A new task on a lesson, or on one question of it. */
function task(book_id, first_page, { activity_id = null } = {}) {
  const page = activity_id
    ? Number(activity_id.match(/\/p(\d+)\//)[1])
    : undefined
  const lesson = lessons[book_id].find((one) =>
    page
      ? one.first_page <= page && page <= one.last_page
      : one.first_page === first_page,
  )
  const pages = preparedPages(book_id)
    .map((one) => one.page)
    .filter((one) => lesson.first_page <= one && one <= lesson.last_page)
  return {
    id: randomUUID(),
    version: 1,
    book_id,
    lesson: placeOf(book_id, lesson),
    page: page ?? pages[0],
    last_page: page ?? pages.at(-1),
    activity_id,
    day: null,
    start_minute: null,
    minutes: 45,
    pinned: false,
    origin: "student",
    reason: null,
    done_by: null,
    moved_from: null,
  }
}

function subjectsFor({ profile }) {
  const own = books.filter(({ grade }) => grade === profile.grade)
  return [...new Set(own.map(({ title }) => title))].map((subject) => ({
    subject,
    lessons: own
      .filter(({ title }) => title === subject)
      .flatMap(({ id }) => lessons[id].map((one) => placeOf(id, one))),
  }))
}

const setup = (student, { version, settings }, today) => ({
  version,
  settings,
  today,
  subjects: subjectsFor(student).map((one) => ({
    ...one,
    lessons: one.lessons.map((lesson) => ({ ...lesson, behind: false })),
    begins_at: 0,
  })),
})

/** An hour for every session, from the first free one, for as many days as a plan has. */
function propose(student, kept, settings, today) {
  const last_day = addDays(today, 13 - weekday(today))
  const waiting = subjectsFor(student)
    .filter(
      ({ subject }) =>
        settings.subjects.find((one) => one.subject === subject)?.included !==
        false,
    )
    .flatMap(({ subject, lessons: all }) =>
      all.map((lesson) => ({ subject, lesson })),
    )
  const { daily_limit_minutes: limit, session_minutes: minutes } = settings
  const sessions = []
  let finished_on = null
  for (let ahead = 1; ahead < 60 && waiting.length > 0; ahead++) {
    const day = addDays(today, ahead)
    let left = limit
    for (const hours of settings.free) {
      if (hours.weekday !== weekday(day)) continue
      for (
        let start = hours.start_minute;
        start + minutes <= hours.end_minute &&
        left >= minutes &&
        waiting.length;
        start += minutes + 15
      ) {
        const { subject, lesson } = waiting.shift()
        const { page, last_page, book_id } = task(
          lesson.book_id,
          lesson.first_page,
        )
        left -= minutes
        finished_on = day
        const near = settings.exams.some((one) => one.subject === subject)
        sessions.push({
          ...{ day, start_minute: start, minutes, subject, book_id, lesson },
          ...{ page, last_page },
          book_kind: bookOf(book_id).kind,
          printed_page_number:
            bookPage(book_id, page)?.printed_page_number ?? null,
          reason: near ? "exam_near" : "next_in_book",
        })
      }
    }
  }
  const open = kept.tasks.filter((one) => !one.removed && !one.done_by)
  const inTime = sessions.filter(({ day }) => day <= last_day)
  return {
    fingerprint: createHash("sha256")
      .update(JSON.stringify([settings, inTime, open.length]))
      .digest("hex"),
    first_day: today,
    last_day,
    sessions: inTime,
    subjects: subjectsFor(student).map(({ subject }) => {
      const exam_on =
        settings.exams.find((one) => one.subject === subject)?.day ?? null
      return {
        subject,
        lessons_finished: inTime.length,
        lessons_after: waiting.length + sessions.length - inTime.length,
        finished_on: waiting.length ? null : finished_on,
        exam_on,
        lessons_after_exam: 0,
      }
    }),
    replaced: open.filter(makesWay).length,
    kept: open.filter((one) => !makesWay(one)).length,
  }
}
