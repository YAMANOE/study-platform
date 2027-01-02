import { queryOptions } from "@tanstack/react-query"

import type { SheetStroke } from "@/components/mathlab"
import {
  ApiError,
  type Attempt,
  type AttemptClock,
  type AttemptStatus,
  getAttempt,
  getExam,
  getExamResult,
  getExams,
  getStudyDevice,
  moveAttempt,
  moveStudyHere,
  postPresence,
  putAnswer,
  putMark,
  type Receipt,
  type StoredAnswer,
  submitAttempt,
} from "@/lib/api"
import { type Lock, lockOf } from "@/lib/plan"

export const examsQuery = queryOptions({
  queryKey: ["exams"],
  queryFn: () => getExams(),
})

export const lessonExamsQuery = (bookId: string, first: number) =>
  queryOptions({
    queryKey: ["exams", "lesson", bookId, first],
    queryFn: () => getExams({ bookId, first }),
  })

export const examQuery = (id: string) =>
  queryOptions({ queryKey: ["exams", id], queryFn: () => getExam(id) })

export const resultQuery = (attemptId: string) =>
  queryOptions({
    queryKey: ["exam-result", attemptId],
    queryFn: () => getExamResult(attemptId),
    staleTime: Number.POSITIVE_INFINITY,
  })

/** The letters of the options, in the order they are printed. */
export const LETTERS = ["أ", "ب", "ج", "د", "هـ", "و"]

/** «38:12», or «1:05:00» from an hour on. A second begun is still there. */
export function timeLeft(ms: number) {
  const seconds = Math.ceil(ms / 1000)
  const two = (value: number) => String(value).padStart(2, "0")
  const hours = Math.floor(seconds / 3600)
  const minutes = Math.floor(seconds / 60) % 60
  return [
    ...(hours ? [hours, two(minutes)] : [two(minutes)]),
    two(seconds % 60),
  ].join(":")
}

const UNIT =
  "(?:rad|mol|min|cm|mm|km|kg|Hz|Pa|m|s|h|g|N|J|W|V|K|L)(?:[²³]|(?![A-Za-z²³]))"
const UNITS = `${UNIT}(?:/${UNIT})?`
const AFTER_FORMULA = new RegExp(`^\\s?(${UNITS})`)
const AFTER_NUMBER = new RegExp(
  `(?<![\\p{L}\\d.])(\\d+(?:\\.\\d+)?)\\s?(${UNITS})`,
  "gu",
)

const unitInMaths = (unit: string) =>
  `\\ ${unit
    .replace(/[A-Za-z]+/g, (letters) => `\\text{${letters}}`)
    .replace("²", "^2")
    .replace("³", "^3")}`

/**
 * A number and its unit as one formula: «12 cm» and «$5\\pi$ cm²». Between
 * Arabic words they would change places, and part at the end of a line (D102).
 */
export function withUnits(text: string) {
  const pieces = text.split("$")
  for (let index = 1; index < pieces.length - 1; index += 2)
    pieces[index + 1] = pieces[index + 1].replace(AFTER_FORMULA, (_, unit) => {
      pieces[index] += unitInMaths(unit)
      return ""
    })
  return pieces
    .map((piece, index) =>
      index % 2
        ? piece
        : piece.replace(
            AFTER_NUMBER,
            (_, number, unit) => `$${number}${unitInMaths(unit)}$`,
          ),
    )
    .join("$")
}

/** While the connection is lost, this often until it answers. */
const TRY_AGAIN_MS = 2000

export type Saving = "saving" | "saved" | "none"

export type Phase =
  | { is: "opening" }
  | { is: "open" }
  /** Nothing arrives: the paper is hidden (D122, D130). */
  | { is: "lost" }
  | { is: "submitted"; receipt: Receipt }
  | { is: "elsewhere"; answered: number; savedAt: string | null }
  | { is: "locked"; lock: Lock }
  /** The API refused, and asking again would not help. */
  | { is: "refused"; error: unknown }

/** A choice the server has not confirmed yet. */
type Pending = {
  option: string
  sequence: number
  operationId: string
}

/** Nothing arrived, or nothing that can be trusted to have been stored. */
const unanswered = (error: unknown) =>
  !(error instanceof ApiError) ||
  error.status === 0 ||
  error.status === 408 ||
  error.status >= 500

/**
 * One attempt on this screen. The server owns the clock, the answers and the
 * submission; this shows what it confirmed, says that the paper is open, and
 * hides it as soon as the server is not heard any more.
 */
export class ExamKeeper {
  phase: Phase = { is: "opening" }
  /** Only while the connection works: a hidden paper is not even here. */
  attempt?: Attempt
  title = ""
  subject = ""
  kind: Attempt["kind"] = "unit"
  countedBySchool = false
  /** The questions by their ids alone, which also stay while they are hidden. */
  order: string[] = []
  /** What the student scribbled beside each question (D132): of this page alone. */
  readonly drafts = new Map<string, SheetStroke[]>()
  current = 0
  /** «تسليم» was pressed, and no receipt has come yet. */
  submitting = false
  /** It did not arrive, and there is time left: the student decides again. */
  submitMissed = false
  /** The last choice came after the submission, and was not counted. */
  tooLate = false
  /** What the clock said, and when, on a clock of the browser that only counts. */
  private clock?: AttemptClock & { at: number }
  private answers = new Map<string, StoredAnswer>()
  private pending = new Map<string, Pending>()
  private sending = new Set<string>()
  private submitId?: string
  private moveId?: string
  private timer?: ReturnType<typeof setTimeout>
  private asking = false
  private running = false
  private version = 0
  private readonly watchers = new Set<() => void>()

  constructor(readonly id: string) {}

  // --- for React

  watch = (watcher: () => void) => {
    this.watchers.add(watcher)
    return () => {
      this.watchers.delete(watcher)
    }
  }

  snapshot = () => this.version

  private changed() {
    this.version += 1
    for (const watcher of this.watchers) watcher()
  }

  // --- coming and going

  start() {
    if (this.running) return
    this.running = true
    window.addEventListener("offline", this.lose)
    window.addEventListener("online", this.comeBack)
    document.addEventListener("visibilitychange", this.lookedAt)
    this.reopen()
  }

  stop() {
    if (!this.running) return
    this.running = false
    clearTimeout(this.timer)
    window.removeEventListener("offline", this.lose)
    window.removeEventListener("online", this.comeBack)
    document.removeEventListener("visibilitychange", this.lookedAt)
    if (this.phase.is === "open") this.sayAway()
  }

  /** Leaving is no lost connection, and the server should know which it was. */
  private sayAway() {
    postPresence(
      this.id,
      { away: true, viewing: null },
      crypto.randomUUID(),
    ).catch(() => {})
  }

  private lookedAt = () => {
    if (this.phase.is !== "open") return
    if (document.hidden) this.sayAway()
    else this.beThere()
  }

  private comeBack = () => {
    if (this.phase.is === "lost") this.reopen()
  }

  private lose = () => {
    if (this.phase.is !== "open" && this.phase.is !== "opening") return
    this.phase = { is: "lost" }
    this.attempt = undefined
    this.again(TRY_AGAIN_MS)
    this.changed()
  }

  /** Asked by the student. Says whether the server answered. */
  async tryNow() {
    if (this.phase.is === "lost") await this.reopen()
    return this.phase.is !== "lost"
  }

  private again(ms: number) {
    clearTimeout(this.timer)
    if (this.running)
      this.timer = setTimeout(
        () => (this.phase.is === "open" ? this.beThere() : this.reopen()),
        ms,
      )
  }

  /** The same paper with what the server confirmed, or where things stand. */
  private async reopen() {
    if (this.asking || !this.running) return
    this.asking = true
    try {
      this.take(await getAttempt(this.id))
    } catch (error) {
      this.failed(error)
    } finally {
      this.asking = false
    }
  }

  private take(attempt: Attempt) {
    this.title = attempt.title
    this.subject = attempt.subject
    this.kind = attempt.kind
    this.countedBySchool = attempt.counted_by_school
    if (attempt.receipt) return this.handedIn(attempt.receipt)
    this.attempt = attempt
    this.order = attempt.questions.map(({ id }) => id)
    this.answers = new Map(attempt.answers.map((one) => [one.question_id, one]))
    for (const [question, { sequence }] of this.pending)
      if ((this.answers.get(question)?.sequence ?? 0) >= sequence)
        this.pending.delete(question)
    if (this.submitting) {
      this.submitting = false
      this.submitMissed = true
      this.submitId = undefined
    }
    this.phase = { is: "open" }
    this.setClock(attempt)
    this.changed()
    // Chosen before the line went dead, and never confirmed.
    for (const question of this.pending.keys()) this.send(question)
    this.again(0)
  }

  private setClock({ clock }: AttemptStatus) {
    if (clock) this.clock = { ...clock, at: performance.now() }
  }

  private handedIn(receipt: Receipt) {
    clearTimeout(this.timer)
    this.attempt = undefined
    this.pending.clear()
    this.submitting = false
    this.phase = { is: "submitted", receipt }
    this.changed()
  }

  /** What any request of a running exam may be refused with. */
  private failed(error: unknown) {
    if (!this.running || this.phase.is === "submitted") return
    if (unanswered(error)) {
      if (this.phase.is === "lost") this.again(TRY_AGAIN_MS)
      else this.lose()
      return
    }
    const { code, status, body } = error as ApiError
    const said = (body ?? {}) as {
      receipt?: Receipt
      answered?: number
      last_saved_at?: string | null
    }
    if (code === "attempt_submitted" && said.receipt)
      return this.handedIn(said.receipt)
    if (status === 429) return this.again(this.clock?.contact_every_ms ?? 5000)
    clearTimeout(this.timer)
    this.attempt = undefined
    // Another device goes on from what was confirmed, and not from this.
    this.pending.clear()
    const lock = lockOf(error)
    this.phase = lock
      ? { is: "locked", lock }
      : code === "attempt_on_other_device"
        ? {
            is: "elsewhere",
            answered: said.answered ?? 0,
            savedAt: said.last_saved_at ?? null,
          }
        : { is: "refused", error }
    this.changed()
  }

  /** Says that the paper is open, and learns the time left. */
  private beThere = async () => {
    if (this.asking || this.phase.is !== "open") return
    this.asking = true
    clearTimeout(this.timer)
    const viewing = this.current
    try {
      const status = await postPresence(
        this.id,
        {
          away: document.hidden,
          viewing: this.attempt?.questions[viewing]?.id ?? null,
        },
        crypto.randomUUID(),
      )
      if (status.receipt) this.handedIn(status.receipt)
      else if (this.phase.is === "open") {
        this.setClock(status)
        this.changed()
        // Also at the very end, when the server hands it in.
        const { contact_every_ms = 5000, remaining_ms = 0 } = status.clock ?? {}
        this.again(
          viewing === this.current
            ? Math.min(contact_every_ms, remaining_ms + 50)
            : 0,
        )
      }
    } catch (error) {
      this.failed(error)
    } finally {
      this.asking = false
    }
  }

  // --- the time

  /**
   * What is left now. The server stops the clock for a lost connection while
   * there is allowance, so this does too: it guesses what the server will say
   * at the return, and the server's word replaces it then.
   */
  get left() {
    const { clock } = this
    if (!clock) return undefined
    const passed = clock.stopped_by_fault ? 0 : performance.now() - clock.at
    const lost = this.phase.is === "lost"
    const stopped = lost ? Math.min(passed, clock.allowance_left_ms) : 0
    return {
      time: Math.max(clock.remaining_ms - (passed - stopped), 0),
      allowance: clock.allowance_left_ms - stopped,
    }
  }

  /**
   * When the time ends, or undefined while it stands still. An outage moved it
   * by as much of the allowance as was used since the server was last heard.
   */
  get endsAt() {
    const { clock, left } = this
    if (!clock || !left || this.fault) return undefined
    if (this.phase.is === "lost" && left.allowance > 0) return undefined
    return new Date(
      Date.parse(clock.ends_at) + clock.allowance_left_ms - left.allowance,
    )
  }

  /** The clock stands still for a fault of the platform (D130). */
  get fault() {
    return !!this.clock?.stopped_by_fault
  }

  // --- answering

  go(index: number) {
    if (index === this.current || !this.attempt?.questions[index]) return
    this.current = index
    this.changed()
    // The time on each question is measured from this (D134).
    this.beThere()
  }

  /** What to show under a question: chosen, saved, marked. */
  under(question: string): {
    option: string | null
    saving: Saving
    marked: boolean
  } {
    const stored = this.answers.get(question)
    const pending = this.pending.get(question)
    return {
      option: pending?.option ?? stored?.option_id ?? null,
      saving: pending ? "saving" : stored?.option_id ? "saved" : "none",
      marked: stored?.marked ?? false,
    }
  }

  /** How many choices the server confirmed, also while the paper is hidden. */
  get confirmedCount() {
    return this.order.filter((id) => this.answers.get(id)?.option_id).length
  }

  /** The numbers of the questions with a choice that is still on this device. */
  get waiting() {
    return this.order.flatMap((id, index) =>
      this.pending.has(id) ? [index + 1] : [],
    )
  }

  /** How many choices the server has not confirmed. */
  get unsaved() {
    return this.pending.size
  }

  choose(question: string, option: string) {
    if (this.phase.is !== "open" || this.submitting) return
    if (this.under(question).option === option) return
    const last =
      this.pending.get(question)?.sequence ??
      this.answers.get(question)?.sequence ??
      0
    this.pending.set(question, {
      option,
      sequence: last + 1,
      operationId: crypto.randomUUID(),
    })
    this.changed()
    this.send(question)
  }

  /**
   * One at a time for a question. A choice whose answer never came is sent
   * again as it was, with its operation id, so it cannot count twice.
   */
  private async send(question: string) {
    if (this.sending.has(question)) return
    this.sending.add(question)
    try {
      for (;;) {
        const pending = this.pending.get(question)
        if (!pending || this.phase.is !== "open") return
        const { option, sequence, operationId } = pending
        const stored = await putAnswer(
          this.id,
          { question_id: question, option_id: option, sequence },
          operationId,
        )
        this.confirmed(stored)
        if (this.pending.get(question) === pending)
          this.pending.delete(question)
        this.changed()
      }
    } catch (error) {
      if (error instanceof ApiError && error.code === "stale_answer") {
        // Another page of this browser went on. What is stored is the answer.
        const { answer } = error.body as { answer: StoredAnswer }
        this.confirmed(answer)
        this.pending.delete(question)
        this.changed()
      } else if (error instanceof ApiError && error.status === 429)
        setTimeout(() => this.send(question), TRY_AGAIN_MS)
      else {
        if (error instanceof ApiError && error.code === "attempt_submitted")
          this.tooLate = true
        this.failed(error)
      }
    } finally {
      this.sending.delete(question)
    }
  }

  private confirmed(answer: StoredAnswer) {
    const known = this.answers.get(answer.question_id)
    // A mark and a choice cross on the way: each answer brings only its own.
    if ((known?.sequence ?? 0) <= answer.sequence)
      this.answers.set(answer.question_id, {
        ...answer,
        marked: known?.marked ?? answer.marked,
      })
  }

  async mark(question: string) {
    if (this.phase.is !== "open") return
    const marked = !this.under(question).marked
    const known = this.answers.get(question)
    const show = (value: boolean) => {
      const now = this.answers.get(question)
      this.answers.set(question, {
        question_id: question,
        option_id: now?.option_id ?? null,
        sequence: now?.sequence ?? 0,
        marked: value,
      })
      this.changed()
    }
    show(marked)
    try {
      await putMark(
        this.id,
        { question_id: question, marked },
        crypto.randomUUID(),
      )
    } catch (error) {
      show(known?.marked ?? false)
      this.failed(error)
    }
  }

  /** Of this page alone: it is not sent anywhere. */
  draft(question: string, strokes: SheetStroke[]) {
    this.drafts.set(question, strokes)
    this.changed()
  }

  // --- the end

  /**
   * «تسليم». Every choice is confirmed first. When no answer comes, the return
   * tells whether it arrived: it is never sent a second time by itself (D130).
   */
  async submit() {
    if (this.submitting || this.phase.is !== "open") return
    this.submitting = true
    this.submitMissed = false
    this.changed()
    while (this.pending.size > 0) {
      if (this.phase.is !== "open") return
      await new Promise((done) => {
        const forget = this.watch(() => {
          forget()
          done(undefined)
        })
      })
    }
    if (this.phase.is !== "open") return
    this.submitId ??= crypto.randomUUID()
    try {
      this.handedIn(await submitAttempt(this.id, this.submitId))
    } catch (error) {
      if (!unanswered(error)) this.submitting = false
      this.failed(error)
      this.changed()
    }
  }

  /**
   * Goes on with the attempt here. The password moves study to this device, and
   * the attempt follows it; the other device stops (D160).
   */
  async moveHere(password: string) {
    try {
      const { version } = await getStudyDevice()
      await moveStudyHere({ version, password }, crypto.randomUUID())
      this.moveId ??= crypto.randomUUID()
      const attempt = await moveAttempt(this.id, this.moveId)
      this.moveId = undefined
      this.take(attempt)
    } catch (error) {
      // Signed out meanwhile, which this screen says in its own way.
      if (error instanceof ApiError && error.status === 401) this.failed(error)
      throw error
    }
  }
}
