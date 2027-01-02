// «تقدّمي» of the stand-in backend, following docs/api-progress.md. It is worked out from the exams the student handed
// in to the stub, as the real one is from S09's.
import { exams } from "./stub-exams.mjs"
import { lessons } from "./synthetic-book.mjs"

/** Every submitted exam with its result, the first one first. */
function results(student, session) {
  const ask = (path) =>
    exams(student, session, {
      method: "GET",
      url: `/api/v1/${path}`,
      headers: {},
    })
  student.results ??= new Map()
  for (const exam of ask("exams")[1].exams) {
    const { attempt } = exam
    if (attempt?.state !== "submitted" || student.results.has(attempt.id))
      continue
    const [status, result] = ask(`exams/attempts/${attempt.id}/result`)
    if (status === 200)
      student.results.set(attempt.id, { id: attempt.id, exam, result })
  }
  return [...student.results.values()]
}

const tally = (questions) => {
  const count = (of) => questions.filter(({ outcome }) => outcome === of).length
  return {
    correct: count("correct"),
    wrong: count("wrong"),
    blank: count("blank"),
  }
}

function place(lesson) {
  const found = (lessons[lesson?.book_id] ?? []).find(
    ({ first_page }) => first_page === lesson.first_page,
  )
  if (!found) return null
  const { last_page, prepared, ...rest } = found
  return { book_id: lesson.book_id, ...rest }
}

function record(done) {
  const subjects = [...new Set(done.map(({ exam }) => exam.subject))]
  return {
    subjects: subjects.map((subject) => {
      const own = done.filter(({ exam }) => exam.subject === subject)
      const answers = own.flatMap(({ result }) => result.questions)
      const ideas = [...new Set(answers.map(({ idea }) => idea))]
      return {
        subject,
        grade: own[0].exam.grade,
        without_idea: 0,
        ...tally(answers),
        exams: own.toReversed().map(({ id, exam, result }) => ({
          attempt_id: id,
          exam_id: exam.id,
          title: exam.title,
          kind: exam.kind,
          scope: exam.scope,
          submitted_at: result.receipt.submitted_at,
          score: result.score,
          total_marks: result.total_marks,
          ...tally(result.questions),
        })),
        ideas: ideas.map((idea) => ({
          idea,
          ...tally(answers.filter((one) => one.idea === idea)),
          tries: own.flatMap(({ id, exam, result }) =>
            result.questions.flatMap((one, index) =>
              one.idea === idea && one.outcome !== "blank"
                ? [
                    {
                      attempt_id: id,
                      exam_title: exam.title,
                      question_number: index + 1,
                      submitted_at: result.receipt.submitted_at,
                      outcome: one.outcome,
                    },
                  ]
                : [],
            ),
          ),
        })),
        lessons: own.flatMap(({ exam, result }) => {
          const lesson = place(exam.lesson)
          const counts = tally(result.questions)
          const met = [...new Set(result.questions.map(({ idea }) => idea))]
          const help = { hints: 0, solutions: 0 }
          return lesson ? [{ lesson, ...counts, ...help, ideas: met }] : []
        }),
      }
    }),
  }
}

/** One card for each wrong answer: an option alone proves no cause (D141). */
function cards(student, done) {
  student.cards ??= {}
  return done.toReversed().flatMap(({ id, exam, result }) =>
    result.questions.flatMap((question, index) => {
      if (question.outcome !== "wrong") return []
      const card = `00000000-0000-4000-8000-${id.slice(-8)}${String(index).padStart(4, "0")}`
      const { note = null, restored = "" } = student.cards[card] ?? {}
      const since = [result.receipt.submitted_at, restored].sort().at(-1)
      const success = done.find(
        (one) =>
          one.result.receipt.submitted_at > since &&
          one.result.questions.some(
            ({ outcome, idea, text }) =>
              outcome === "correct" &&
              idea === question.idea &&
              text !== question.text,
          ),
      )
      return {
        id: card,
        subject: exam.subject,
        grade: exam.grade,
        idea: question.idea,
        cause: null,
        state: success ? "reviewed" : "active",
        reviewed_at: success?.result.receipt.submitted_at ?? null,
        note,
        lesson: place(exam.lesson),
        scope: exam.scope,
        occurrences: [
          {
            attempt_id: id,
            exam_title: exam.title,
            question_id: question.id,
            question_number: index + 1,
            submitted_at: result.receipt.submitted_at,
          },
        ],
        question,
        review_status: exam.review_status,
      }
    }),
  )
}

export function progress(
  student,
  session,
  { method, url, headers },
  raw,
  csrfOk,
) {
  const { pathname, searchParams } = new URL(url, "http://stub")
  const [, area, what, card, act] = pathname.replace("/api/v1", "").split("/")
  if (area !== "progress") return undefined
  const done = results(student, session)
  if (what === "record") return [200, record(done)]
  if (what !== "mistakes") return [404, { detail: "Not Found" }]
  const all = cards(student, done)
  if (!card) {
    const asked = Object.fromEntries(searchParams)
    const mistakes = all.filter(
      ({ subject, state, lesson }) =>
        (!asked.subject || subject === asked.subject) &&
        (!asked.state || state === asked.state) &&
        (!asked.unit || lesson?.unit_number === asked.unit) &&
        (!asked.book ||
          (lesson?.book_id === asked.book &&
            String(lesson.first_page) === asked.first_page)),
    )
    const count = (of) => all.filter(({ state }) => state === of).length
    const places = new Map(
      all
        .filter(({ lesson }) => lesson)
        .map(({ subject, lesson }) => [
          `${lesson.book_id}/${lesson.first_page}`,
          { subject, lesson },
        ]),
    )
    return [
      200,
      {
        active: count("active"),
        reviewed: count("reviewed"),
        subjects: [...new Set(all.map(({ subject }) => subject))],
        lessons: [...places.values()],
        mistakes: mistakes.map(({ question, review_status, ...one }) => one),
      },
    ]
  }
  const find = () => cards(student, done).find(({ id }) => id === card)
  if (!find()) return [404, { code: "mistake_not_found" }]
  if (method === "GET") return [200, find()]
  if (!csrfOk) return [403, { detail: "CSRF token validation failed" }]
  if (!headers["idempotency-key"])
    return [400, { code: "operation_id_required" }]
  student.cards[card] ??= {}
  const own = student.cards[card]
  if (act === "note") own.note = JSON.parse(raw).note.trim() || null
  else if (find().state === "reviewed")
    own.restored = new Date(student.now ?? Date.now()).toISOString()
  const { question, review_status, ...answer } = find()
  return [200, answer]
}
