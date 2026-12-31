// The exams of the stand-in backend, following docs/api-exams.md, with a made-up paper. Every student has a clock of
// their own here, which stands still until a test moves it: `POST /api/v1/stub/time`.
import { randomUUID } from "node:crypto"

const MINUTE = 60_000
const ALLOWANCE = 5 * MINUTE
const CONTACT_EVERY = 5000
const OUTAGE_FROM = 2 * CONTACT_EVERY

const SVG =
  '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 200 120"><path d="M20 100H180M20 100V10" stroke="#1F1E24" fill="none"/><path d="M20 100L160 30" stroke="#146EE2" stroke-width="3" fill="none"/></svg>'

const question = (number, answer, more) => ({
  id: `q${number}`,
  text: `إذا كان $f(x)=x^2+${number}$، فما قيمة $f(1)$؟`,
  figure: null,
  options: ["a", "b", "c", "d"].map((id, index) => ({
    id,
    text: `$${number + 1 + index}$`,
    why_wrong: id === answer ? null : `SECRET لأن $f(1)=1+${number}$`,
  })),
  answer,
  solution: [`SECRET نعوّض $x=1$`, `SECRET $f(1)=1+${number}=${number + 1}$`],
  idea: "SECRET تعويض",
  marks: 1,
  approved_by: "معلّم تجريبي",
  ...more,
})

const nine = [
  question(1, "a", { figure: { svg: SVG, description: "مستقيم صاعد" } }),
  question(2, "a"),
  question(3, "a", {
    text: "أيّ عبارة تصف الاقتران $f(x)=\\frac{1}{x^2+1}$ لكل $x$ حقيقي؟",
    options: [
      { id: "a", text: "موجب دائمًا" },
      { id: "b", text: "سالب دائمًا", why_wrong: "SECRET المقام موجب" },
      { id: "c", text: "غير معرّف عند $x=0$", why_wrong: "SECRET $f(0)=1$" },
    ],
  }),
  question(4, "a", {
    text: "قطاع دائري نصف قطره 12 cm ومساحته $60\\pi$ cm². ما طول قوسه؟",
    options: ["10\\pi", "5\\pi", "20\\pi", "\\sqrt{2}"].map((text, index) => ({
      id: "abcd"[index],
      text: `$${text}$ cm`,
    })),
  }),
  ...[5, 6, 7, 8, 9].map((number) => question(number, "a")),
]

/** Of the made-up book: the lessons its two units begin with. */
const LESSONS = [6, 1].map((first_page) => ({
  book_id: "TEST_SE1",
  first_page,
}))

/** In the shape S07 hands to S09, so the real backend can load them too. */
export const releases = [
  {
    id: "TEST-UNIT",
    title: "امتحان الوحدة الأولى",
    kind: "unit",
    lessons: LESSONS,
    questions: nine.map((one, index) => ({
      ...one,
      lesson: LESSONS[Number(index > 3)],
    })),
  },
  {
    id: "TEST-SCHOOL",
    title: "امتحان مدرسي تجريبي",
    kind: "unit",
    counted_by_school: true,
  },
  {
    id: "TEST-LESSON",
    title: "امتحان الدرس الأول",
    kind: "lesson",
    lesson: { book_id: "TEST_SE1", first_page: 6 },
  },
].map((one) => ({
  subject: "الرياضيات",
  grade: 12,
  scope: "الوحدة 1",
  counted_by_school: false,
  lesson: null,
  lessons: [],
  duration_minutes: 60,
  questions: nine,
  ...one,
}))

const attempts = new Map()
const nowOf = (student) => student.now ?? Date.now()
const iso = (ms) => new Date(ms).toISOString()

/** The attempt that keeps help closed, as the API names it. */
export function runningExam(student) {
  const running = [...attempts.values()].findLast(
    (one) => one.student === student && !one.receipt,
  )
  if (running) settle(running, nowOf(student), { absent: true })
  return running && !running.receipt
    ? {
        attempt_id: running.id,
        message: "عندك امتحان جارٍ. التلميحات والشرح والحلول تفتح بعد تسليمه.",
      }
    : undefined
}

/**
 * D130: a lost connection stops the clock while there is allowance, and a fault
 * of the platform always. The faults here come after the attempt's outages.
 */
function clockOf(attempt, now, lost) {
  for (const { from, to = now } of attempt.student.faults ?? [])
    if (from >= attempt.started && from <= now)
      return clockWithout(attempt, now, lost, Math.min(to, now) - from)
  return clockWithout(attempt, now, lost, 0)
}

function clockWithout(attempt, now, lost, fault) {
  let remaining = attempt.exam.duration_minutes * MINUTE
  let allowance = attempt.exam.counted_by_school ? 0 : ALLOWANCE
  let at = attempt.started + fault
  const run = (until) => {
    if (until - at >= remaining) return at + remaining
    remaining -= until - at
    at = until
  }
  for (const [from, to] of [...attempt.outages, ...(lost ? [lost] : [])]) {
    const before = run(from)
    if (before !== undefined) return { ended: before }
    const stopped = Math.min(to - from, allowance)
    allowance -= stopped
    at += stopped
    const after = run(to)
    if (after !== undefined) return { ended: after }
  }
  const ended = run(now)
  return ended === undefined ? { remaining, allowance } : { ended }
}

function handIn(attempt, at, by) {
  const chosen = Object.values(attempt.answers).filter((one) => one.option_id)
  attempt.receipt = {
    receipt_id: randomUUID(),
    attempt_id: attempt.id,
    submitted_at: iso(at),
    submitted_by: by,
    answered: chosen.length,
    question_count: attempt.exam.questions.length,
  }
}

/** The holder is here, or, when `absent`, somebody else looks. */
function settle(attempt, now, { absent = false, moving = false } = {}) {
  if (attempt.receipt) return
  const silent = !attempt.away && now - attempt.heard > OUTAGE_FROM
  if (absent && !silent && !attempt.away) return
  const lost = silent && !moving ? [attempt.heard, now] : undefined
  const { ended } = clockOf(attempt, now, lost)
  if (!absent && lost) attempt.outages.push(lost)
  if (!absent && !silent && !attempt.away && attempt.viewing) {
    const row = rowOf(attempt, attempt.viewing)
    row.spent += (ended ?? now) - attempt.heard
  }
  if (ended !== undefined) return handIn(attempt, ended, "time")
  if (!absent) Object.assign(attempt, { heard: now, away: false })
}

function rowOf(attempt, id) {
  attempt.answers[id] ??= {
    question_id: id,
    option_id: null,
    sequence: 0,
    saved_at: null,
    marked: false,
    spent: 0,
    changes: [],
  }
  return attempt.answers[id]
}
const stored = ({ spent, changes, ...answer }) => answer

function status(attempt) {
  const { remaining, allowance } = attempt.receipt
    ? {}
    : clockOf(attempt, attempt.heard)
  return {
    id: attempt.id,
    exam_id: attempt.exam.id,
    state: attempt.receipt ? "submitted" : "in_progress",
    clock: attempt.receipt
      ? null
      : {
          remaining_ms: remaining,
          ends_at: iso(attempt.heard + remaining),
          allowance_left_ms: allowance,
          stopped_by_fault: !!attempt.student.faults?.some(({ to }) => !to),
          contact_every_ms: CONTACT_EVERY,
        },
    receipt: attempt.receipt ?? null,
  }
}

const paper = ({ id, text, figure, options, marks }) => ({
  id,
  text,
  figure,
  options: options.map((one) => ({ id: one.id, text: one.text })),
  marks,
})

function opened(attempt) {
  const { title, subject, kind, counted_by_school } = attempt.exam
  return {
    ...status(attempt),
    title,
    subject,
    kind,
    counted_by_school,
    questions: attempt.receipt ? [] : attempt.exam.questions.map(paper),
    answers: attempt.receipt ? [] : Object.values(attempt.answers).map(stored),
  }
}

function result({ exam, answers, receipt, started }) {
  const questions = exam.questions.map((one) => {
    const { option_id = null, spent = 0, changes = [] } = answers[one.id] ?? {}
    return {
      ...paper(one),
      option_id,
      outcome: !option_id
        ? "blank"
        : option_id === one.answer
          ? "correct"
          : "wrong",
      answer: one.answer,
      solution: one.solution,
      why_wrong:
        one.options.find(({ id }) => id === option_id)?.why_wrong ?? null,
      idea: one.idea,
      lesson: one.lesson ?? null,
      spent_seconds: Math.round(spent / 1000),
      changes,
    }
  })
  const count = (of) => questions.filter(({ outcome }) => outcome === of).length
  return {
    exam_id: exam.id,
    title: exam.title,
    subject: exam.subject,
    kind: exam.kind,
    review_status: "reviewed",
    started_at: iso(started),
    receipt,
    score: count("correct"),
    total_marks: questions.length,
    percentage: Math.round((100 * count("correct")) / questions.length),
    correct: count("correct"),
    wrong: count("wrong"),
    blank: count("blank"),
    questions,
  }
}

const attemptOf = (student, examId) =>
  [...attempts.values()].find(
    (one) => one.student === student && one.exam.id === examId,
  )

/** Where it stands for the device that looks: a move gives no time. */
function standing(attempt, session) {
  const now = nowOf(attempt.student)
  const here =
    attempt.device.browser === session?.browser &&
    attempt.student.study?.device?.browser === session.browser
  const lost =
    here && !attempt.away && now - attempt.heard > OUTAGE_FROM
      ? [attempt.heard, now]
      : undefined
  const { remaining = 0, ended } = clockOf(attempt, now, lost)
  return {
    remaining_ms: remaining,
    ends_at: iso(ended ?? now + remaining),
    stopped_by_fault: !!attempt.student.faults?.some(({ to }) => !to),
    answered: Object.values(attempt.answers).filter((one) => one.option_id)
      .length,
    other_device: !here,
  }
}

function known(student, exam, session) {
  const attempt = attemptOf(student, exam.id)
  if (attempt) settle(attempt, nowOf(student), { absent: true })
  const { questions, ...about } = exam
  const lessons = exam.lesson ? [exam.lesson] : exam.lessons
  const summary = attempt && {
    id: attempt.id,
    state: attempt.receipt ? "submitted" : "in_progress",
    started_at: iso(attempt.started),
    submitted_at: attempt.receipt?.submitted_at ?? null,
    score: attempt.receipt ? result(attempt).score : null,
    percentage: attempt.receipt ? result(attempt).percentage : null,
    running: attempt.receipt ? null : standing(attempt, session),
  }
  return {
    ...about,
    lessons,
    curriculum_version: null,
    question_count: questions.length,
    total_marks: questions.length,
    outage_allowance_seconds: exam.counted_by_school ? 0 : ALLOWANCE / 1000,
    review_status: "reviewed",
    attempt: summary ?? null,
  }
}

/** The feature each address asks for, and the lesson when it is about one. */
export function examRule(method, at, search) {
  const [, first, second, third] = at.split("/")
  if (first === "attempts") {
    const exam = attempts.get(second)?.exam
    const key = third === "result" ? "exam.results" : "exam.session"
    return exam && [key, { lesson: exam.lesson, kept: true }]
  }
  const lesson = first
    ? releases.find(({ id }) => id === first)?.lesson
    : search.get("book") && {
        book_id: search.get("book"),
        first_page: Number(search.get("first_page")),
      }
  return method === "POST"
    ? ["exam.session", { lesson }]
    : ["exam.scopes", { lesson, kept: true }]
}

export function exams(
  student,
  session,
  { method, url, headers },
  raw,
  csrfOk,
  takeStudy,
) {
  const { pathname, searchParams } = new URL(url, "http://stub")
  if (pathname === "/api/v1/stub/time") {
    student.now = nowOf(student) + JSON.parse(raw).advance_ms
    return [200, { now: student.now }]
  }
  // What backend/scripts/exam_fault.py does for the real one.
  if (pathname === "/api/v1/stub/fault") {
    student.faults ??= []
    if (JSON.parse(raw).open) student.faults.push({ from: nowOf(student) })
    else student.faults.at(-1).to = nowOf(student)
    return [200, {}]
  }
  const [, area, first, second, third] = pathname
    .replace("/api/v1", "")
    .split("/")
  if (area !== "exams") return undefined
  const now = nowOf(student)
  if (method === "GET" && first !== "attempts") {
    if (!first) {
      const found = releases.filter(({ grade, lesson }) =>
        searchParams.get("book")
          ? lesson?.book_id === searchParams.get("book") &&
            String(lesson.first_page) === searchParams.get("first_page")
          : grade === student.profile.grade,
      )
      return [200, { exams: found.map((one) => known(student, one, session)) }]
    }
    const exam = releases.find(({ id }) => id === first)
    return exam
      ? [200, known(student, exam, session)]
      : [404, { code: "exam_not_found" }]
  }

  const operation = headers["idempotency-key"]
  if (method !== "GET") {
    if (!csrfOk) return [403, { detail: "CSRF token validation failed" }]
    if (!operation) return [400, { code: "operation_id_required" }]
  }
  const attempt = attempts.get(first === "attempts" ? second : undefined)
  if (first === "attempts" && attempt?.student !== student)
    return [404, { code: "attempt_not_found" }]
  if (third === "result") {
    settle(attempt, now, { absent: true })
    if (!attempt.receipt) return [409, { code: "not_submitted" }]
    const other = runningExam(student)
    return other
      ? [409, { code: "exam_in_progress", ...other }]
      : [200, result(attempt)]
  }

  student.operations ??= new Map()
  const done = student.operations.get(operation)
  const keep = (answer) => {
    student.operations.set(operation, { raw, answer })
    return answer
  }
  if (first !== "attempts") {
    const exam = releases.find(({ id }) => id === first)
    if (!exam) return [404, { code: "exam_not_found" }]
    const refused = takeStudy(student, session)
    if (refused) return refused
    const { device } = student.study
    const existing = attemptOf(student, exam.id)
    if (existing && !done)
      return [409, { code: "attempt_exists", attempt_id: existing.id }]
    if (existing) {
      settle(existing, now)
      return [201, opened(existing)]
    }
    const made = {
      id: randomUUID(),
      student,
      exam,
      device,
      started: now,
      heard: now,
      away: false,
      viewing: null,
      outages: [],
      answers: {},
    }
    attempts.set(made.id, made)
    keep([201])
    return [201, opened(made)]
  }

  // The attempt is open where it was started or moved to, while study is there.
  const own = attempt.device.browser === session.browser
  const here = student.study?.device?.browser === session.browser
  if (!(own && here) && !attempt.receipt) {
    if (third === "move") {
      const refused = takeStudy(student, session)
      if (refused) return refused
      const { device, confirmed } = student.study
      if (!confirmed)
        return [
          403,
          { code: "study_confirmation_required", message: "اكتب كلمة المرور." },
        ]
      settle(attempt, now, { moving: true })
      Object.assign(attempt, { device, viewing: null })
      return [200, opened(attempt)]
    }
    settle(attempt, now, { absent: true })
    if (!attempt.receipt) {
      const saved = Object.values(attempt.answers).filter((one) => one.saved_at)
      return [
        409,
        {
          code: "attempt_on_other_device",
          attempt_id: attempt.id,
          answered: saved.length,
          last_saved_at:
            saved
              .map((one) => one.saved_at)
              .sort()
              .at(-1) ?? null,
        },
      ]
    }
  }
  settle(attempt, now)
  if (!third || third === "move") return [200, opened(attempt)]
  if (third === "submit") {
    if (!attempt.receipt) handIn(attempt, now, "student")
    return [200, attempt.receipt]
  }
  if (done && done.raw !== raw) return [409, { code: "operation_id_conflict" }]
  if (done?.answer) return done.answer
  const sent = JSON.parse(raw)
  if (third === "presence") {
    if (!attempt.receipt)
      Object.assign(attempt, { away: sent.away, viewing: sent.viewing })
    return [200, status(attempt)]
  }
  if (attempt.receipt)
    return [409, { code: "attempt_submitted", receipt: attempt.receipt }]
  const row = rowOf(attempt, sent.question_id)
  if (third === "marks") {
    row.marked = sent.marked
    return keep([200, stored(row)])
  }
  if (sent.sequence <= row.sequence)
    return [409, { code: "stale_answer", answer: stored(row) }]
  Object.assign(row, {
    option_id: sent.option_id,
    sequence: sent.sequence,
    saved_at: iso(now),
  })
  row.changes.push({ option_id: sent.option_id, saved_at: iso(now) })
  return keep([200, stored(row)])
}
