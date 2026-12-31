import { queryOptions } from "@tanstack/react-query"
import { useSyncExternalStore } from "react"

import {
  ApiError,
  type ArchivedSheet,
  type Explanation,
  type ExplanationPosition,
  type ExplanationStep,
  getArchivedSheets,
  getBookPlaces,
  getExplanation,
  getExplanationPosition,
  getLessonWork,
  getSheet,
  type PlaceInBook,
  postSolutionsOpened,
  putBookPlace,
  putExplanationPosition,
  putSheet,
  restoreSheet,
  type SheetStart,
  type SheetWork,
  type StoredSheet,
  startNewSheet,
} from "@/lib/api"
import { examIn } from "@/lib/notices"

/**
 * The first part of a step's time is for writing it, the rest for reading it.
 * Until the writing is over the step does not count as written.
 */
const WRITING = 0.6

/** From 0, not begun, to 1, written in full, at a point of the explanation. */
export function writtenShare(step: ExplanationStep, at: number) {
  const time = (step.end_ms - step.start_ms) * WRITING
  if (time <= 0) return at >= step.start_ms ? 1 : 0
  return Math.min(Math.max((at - step.start_ms) / time, 0), 1)
}

/** The first moment at which a step stands written in full. */
export const writtenAt = ({ start_ms, end_ms }: ExplanationStep) =>
  Math.min(Math.ceil(start_ms + (end_ms - start_ms) * WRITING), end_ms)

/** The steps standing in full on the board (D104): the half-written is left. */
export const writtenSteps = (steps: ExplanationStep[], at: number) =>
  steps.filter((step) => writtenShare(step, at) === 1)

export const currentStep = (steps: ExplanationStep[], at: number) =>
  steps.filter(({ start_ms }) => start_ms <= at).at(-1) ?? steps[0]

const RETRY_MS = 5000

export type SaveState = "idle" | "saving" | "saved" | "failed"

/**
 * Sends one save at a time, and of the ones waiting only the newest. A save
 * whose answer never came is sent again exactly as it was, with its operation
 * id, before anything newer: the server may have done it already.
 */
class Outbox {
  state: SaveState = "idle"
  /** Why the last try failed, until one arrives. */
  error?: unknown
  /** The server said no to it: only the student can have it tried again. */
  refused = false
  private waiting?: () => string
  private sending?: { body: string; operationId: string }
  /** What is being sent, to be made anew when the server refuses it. */
  private current?: () => string
  private stopped = false
  private running?: Promise<void>
  private readonly watchers = new Set<() => void>()

  constructor(
    private readonly send: (body: string, operationId: string) => Promise<void>,
    /**
     * The server refused it, and sending the same again would not help.
     * Returns whether the student must choose between two copies first.
     */
    private readonly onRefused: (error: unknown) => boolean,
  ) {}

  /** `prepare` is called when its turn comes, and sees what is true by then. */
  put(prepare: () => string) {
    this.waiting = prepare
    if (!this.stopped) this.run()
  }

  /** Lets saving go on after a refusal. */
  resume() {
    this.stopped = false
    if (this.waiting) this.run()
    else {
      this.error = undefined
      this.show("saved")
    }
  }

  /** The student asks for what was refused to be tried again. */
  retry() {
    if ((this.waiting || this.sending) && !this.stopped) this.run()
  }

  /** Whether something here has not reached the server. */
  get pending() {
    return !!this.sending || !!this.waiting
  }

  /** Forgets what has not been sent. */
  drop() {
    this.waiting = undefined
  }

  /** Until the saves so far are answered, or have failed once. */
  async settled() {
    await this.running
  }

  /** The student signed out: nothing more is sent. */
  close() {
    this.stopped = true
    this.waiting = undefined
    this.sending = undefined
  }

  watch = (watcher: () => void) => {
    this.watchers.add(watcher)
    return () => {
      this.watchers.delete(watcher)
    }
  }

  notify() {
    for (const watcher of this.watchers) watcher()
  }

  private show(state: SaveState) {
    this.state = state
    this.notify()
  }

  private run() {
    this.running ??= this.work().finally(() => {
      this.running = undefined
    })
  }

  private async work() {
    this.show("saving")
    while (this.sending || this.waiting) {
      const { waiting } = this
      if (!this.sending && waiting) {
        this.sending = { body: waiting(), operationId: crypto.randomUUID() }
        this.waiting = undefined
        this.current = waiting
      }
      if (!this.sending) break
      try {
        await this.send(this.sending.body, this.sending.operationId)
        this.sending = undefined
        this.error = undefined
        this.refused = false
      } catch (error) {
        const status = error instanceof ApiError ? error.status : 0
        const later = [0, 408, 429].includes(status) || status >= 500
        this.error = error
        if (later) {
          this.refused = false
          // Refused for sending too often: earlier than this is refused again.
          const wait =
            error instanceof ApiError ? (error.retryAfterSeconds ?? 0) : 0
          setTimeout(
            () => !this.stopped && this.run(),
            Math.max(RETRY_MS, wait * 1000),
          )
        } else {
          this.sending = undefined
          // Going on over a newer copy is the student's choice, not ours.
          this.stopped = this.onRefused(error)
          this.refused = !this.stopped
          // What was changed meanwhile may be what the server takes.
          if (!this.stopped && this.waiting) continue
          // It is still here and nowhere else, so it is not forgotten.
          if (!this.stopped) this.waiting = this.current
        }
        this.show("failed")
        return
      }
    }
    this.show("saved")
  }
}

/** Where the student is in one explanation (D228). */
export class PositionKeeper {
  readonly outbox = new Outbox(
    async (body, operationId) => {
      await putExplanationPosition(body, operationId)
    },
    (error) => {
      this.elsewhere = storedIn<ExplanationPosition>(error, "client_sequence")
      return !!this.elsewhere
    },
  )
  /** Where another device went on with this explanation: ours is the old one. */
  elsewhere?: ExplanationPosition
  last?: ExplanationPosition

  constructor(
    private readonly activityId: string,
    private readonly version: number,
    private sequence: number,
  ) {}

  save(position: number, step: number) {
    const value: ExplanationPosition = {
      activity_id: this.activityId,
      explanation_version: this.version,
      position_ms: Math.round(position),
      step_index: step,
      client_sequence: ++this.sequence,
    }
    if (this.last?.position_ms === value.position_ms) return
    this.last = value
    this.outbox.put(() => JSON.stringify(value))
  }

  get pending() {
    return this.outbox.pending
  }

  /** Goes on here from where the other device was, which it returns. */
  takeOver() {
    const from = this.elsewhere
    if (!from) return undefined
    this.sequence = from.client_sequence
    this.last = from
    this.elsewhere = undefined
    this.outbox.drop()
    this.outbox.resume()
    return from.position_ms
  }
}

const hasWork = ({ strokes, typed }: SheetWork) =>
  strokes.length > 0 || typed.length > 0

/**
 * One activity's sheet: the newest work on this screen, saved in order. When
 * the server holds a newer one, saving stops until the student decides (D109).
 */
export class SheetKeeper {
  readonly outbox = new Outbox(
    async (body, operationId) => {
      this.revision = (await putSheet(body, operationId)).revision
    },
    (error) => {
      this.conflict = storedIn<StoredSheet>(error, "strokes")
      // The server has no sheet to go on from: the next try begins one.
      if (error instanceof ApiError && error.code === "no_sheet")
        this.revision = 0
      return !!this.conflict
    },
  )
  work: SheetWork | null = null
  revision = 0
  /** The newer sheet the server holds, when it refused ours. */
  conflict?: StoredSheet
  /** The sheets put away that the student is not going on from (D180). */
  previous: ArchivedSheet[] = []
  /** Of the explanation the work goes on from, when it does. */
  explanation: Explanation | null = null
  /** The same id for the same request until something else is done. */
  private operation?: { of: string; id: string }

  constructor(private readonly activityId: string) {}

  /** Whether there is work here that the server's sheet does not have. */
  get pending() {
    return this.outbox.pending || !!this.conflict
  }

  /** Takes what the server has, in place of what is here. */
  async load() {
    const stored = await getSheet(this.activityId)
    // Where nothing was ever saved, nothing was put away.
    const previous = stored ? await this.putAway() : []
    const work =
      stored && (hasWork(stored) || stored.started_from) ? stored : null
    await this.explain(work)
    this.work = work
    this.revision = stored?.revision ?? 0
    this.previous = previous
  }

  /** The last one put away comes first. */
  private async putAway() {
    return (await getArchivedSheets(this.activityId)).filter(
      ({ archived_at, restored_at }) =>
        !restored_at || Date.parse(archived_at) > Date.parse(restored_at),
    )
  }

  /** The board's lines are not in the sheet: they come from here (D104). */
  async explain(work = this.work) {
    if (work?.started_from)
      this.explanation ??= await getExplanation(this.activityId)
  }

  save(work: SheetWork) {
    this.work = work
    this.operation = undefined
    this.outbox.put(() =>
      JSON.stringify({
        activity_id: this.activityId,
        base_revision: this.revision,
        started_from: work.started_from,
        strokes: work.strokes,
        typed: work.typed,
      }),
    )
  }

  private operationId(of: string) {
    if (this.operation?.of !== of)
      this.operation = { of, id: crypto.randomUUID() }
    return this.operation.id
  }

  /** Only when the student says so: the stored copy is put away for ours. */
  async keepMine() {
    if (!this.conflict) return
    const { revision } = await startNewSheet(
      this.activityId,
      this.operationId("new"),
    )
    this.previous = await this.putAway()
    this.revision = revision
    this.conflict = undefined
    if (this.work) this.save(this.work)
    this.outbox.resume()
  }

  async takeStored() {
    if (!this.conflict) return
    await this.load()
    this.conflict = undefined
    this.outbox.drop()
    this.outbox.resume()
  }

  /**
   * «حلّ لحالك»: nothing on the sheet, and the last work put away (D180).
   * Returns false when what is here is not saved and needs the student first.
   */
  async startClean() {
    await this.outbox.settled()
    if (this.conflict || this.outbox.refused) return false
    if (this.pending) throw this.outbox.error
    if (!this.work) return true
    await startNewSheet(this.activityId, this.operationId("new"))
    await this.load()
    this.operation = undefined
    return true
  }

  /** The work here is put away in its turn, so it can come back too. */
  async backTo(id: string) {
    await this.outbox.settled()
    if (this.pending) throw this.outbox.error
    await restoreSheet(id, this.operationId(id))
    await this.load()
    this.operation = undefined
  }
}

/** What the server holds, as it sends it inside a 409. */
function storedIn<T>(error: unknown, field: string): T | undefined {
  if (!(error instanceof ApiError) || error.status !== 409) return undefined
  return Object.values(error.body ?? {}).find(
    (one) => !!one && typeof one === "object" && field in one,
  )
}

/** A page left sooner than this was only turned past. */
const STAYED_MS = 1500

/**
 * The place in one book: of the ones waiting, only the newest is sent. A page
 * counts once the student stays on it, opens something on it, or leaves the
 * book from it.
 */
class PlaceKeeper {
  readonly outbox = new Outbox(
    async (body, operationId) => {
      await putBookPlace(body, operationId)
    },
    () => false,
  )
  private last = ""
  private staying?: { body: string; timer: number }

  save(place: PlaceInBook) {
    const body = JSON.stringify(place)
    if (body === this.last) return
    this.last = body
    this.forget()
    const timer = window.setTimeout(() => this.flush(), STAYED_MS)
    this.staying = { body, timer }
    if (place.activity_id) this.flush()
  }

  /** The student stops here: sent without waiting. */
  flush() {
    const { staying } = this
    if (!staying) return
    this.forget()
    this.outbox.put(() => staying.body)
  }

  forget() {
    clearTimeout(this.staying?.timer)
    this.staying = undefined
  }
}

/** Longer than this the student does not wait for a slow line. */
const ASK_MS = 2000

/** Which solutions the student had shown. The server is told, and may refuse. */
class ShownSolutions {
  readonly outbox = new Outbox(
    async (body, operationId) => {
      await postSolutionsOpened(body, operationId)
      for (const id of JSON.parse(body).activity_ids) this.waiting.delete(id)
    },
    () => false,
  )
  private readonly waiting = new Set<string>()

  async ask(ids: string[]) {
    for (const id of ids) this.waiting.add(id)
    this.outbox.put(() => JSON.stringify({ activity_ids: [...this.waiting] }))
    await Promise.race([
      this.outbox.settled(),
      new Promise((done) => setTimeout(done, ASK_MS)),
    ])
    const exam = this.outbox.refused ? examIn(this.outbox.error) : undefined
    if (exam) {
      // They were not shown, so they are not told later.
      for (const id of ids) this.waiting.delete(id)
      this.outbox.drop()
    }
    return exam
  }
}

/**
 * Closing does not wait for the last save. Opening again does, and takes the
 * same keeper back when that save could not leave, so nothing is lost.
 */
const positions = new Map<string, PositionKeeper>()
const sheets = new Map<string, SheetKeeper>()
const places = new Map<string, PlaceKeeper>()
let solutions = new ShownSolutions()

/** The place in a book is saved behind the student's back (D54, D120). */
export function savePlace(place: PlaceInBook) {
  const keeper = places.get(place.book_id) ?? new PlaceKeeper()
  places.set(place.book_id, keeper)
  keeper.save(place)
}

/** The student leaves the book, or the app: the page on the screen is the place. */
export function flushPlaces() {
  for (const keeper of places.values()) keeper.flush()
}
window.addEventListener("pagehide", flushPlaces)
document.addEventListener("visibilitychange", () => {
  if (document.visibilityState === "hidden") flushPlaces()
})

/**
 * Before a solution is shown. The page may have been read before an exam began
 * in another tab, so the server is asked; the exam it answers with keeps the
 * solution closed. Without an answer it is shown: it came with the page (D253).
 */
export function askForSolutions(ids: string[]) {
  return solutions.ask(ids)
}

/** The solutions shown since this tab was opened: turning back finds them so. */
class Revealed {
  private ids: ReadonlySet<string> = new Set()
  private readonly watchers = new Set<() => void>()

  add(ids: string[]) {
    this.set(new Set([...this.ids, ...ids]))
  }

  clear() {
    this.set(new Set())
  }

  /** As a hook, the ones shown now. */
  use = () =>
    useSyncExternalStore(
      (watcher) => {
        this.watchers.add(watcher)
        return () => this.watchers.delete(watcher)
      },
      () => this.ids,
    )

  private set(ids: ReadonlySet<string>) {
    this.ids = ids
    for (const watcher of this.watchers) watcher()
  }
}
export const revealed = new Revealed()

const settled = (kept: Iterable<{ outbox: Outbox }>) =>
  Promise.all([...kept].map(({ outbox }) => outbox.settled()))

/** Where the student stopped in each book, the page just left included. */
export const placesQuery = queryOptions({
  queryKey: ["places"],
  queryFn: async () => {
    flushPlaces()
    await settled(places.values())
    return getBookPlaces()
  },
})

/** What the student did in a lesson, with what was done a moment ago. */
export const lessonWorkQuery = (bookId: string, firstPage: number) =>
  queryOptions({
    queryKey: ["lesson-work", bookId, firstPage],
    queryFn: async () => {
      await settled([...positions.values(), ...sheets.values(), solutions])
      return getLessonWork(bookId, firstPage)
    },
  })

async function unsaved<T extends { outbox: Outbox; pending: boolean }>(
  kept: Map<string, T>,
  id: string,
) {
  const keeper = kept.get(id)
  await keeper?.outbox.settled()
  return keeper?.pending ? keeper : undefined
}

/** Siblings share devices (D157). */
export function forgetWork() {
  for (const keeper of places.values()) keeper.forget()
  for (const kept of [positions, sheets, places]) {
    for (const { outbox } of kept.values()) outbox.close()
    kept.clear()
  }
  solutions.outbox.close()
  solutions = new ShownSolutions()
  revealed.clear()
}

const kept = () => [
  ...positions.values(),
  ...sheets.values(),
  ...places.values(),
  solutions,
]

/** What was refused while the student was on another device, or away. */
export function resumeWork() {
  for (const { outbox } of kept()) if (outbox.refused) outbox.retry()
}

/** Whether the student wrote something that has not reached the server. */
export const hasUnsavedWork = () =>
  [...sheets.values()].some(({ pending }) => pending)

export type OpenExplanation = {
  explanation: Explanation
  /** Where to go on from, or null to begin. */
  position: number | null
  /** The stored place was in another version of this explanation (D228). */
  changed: boolean
  keeper: PositionKeeper
}

export async function openExplanation(id: string): Promise<OpenExplanation> {
  const explanation = await getExplanation(id)
  const { activity_id: key, status } = explanation
  const version = explanation.version ?? 1
  const none = { explanation, position: null, changed: false }
  if (status === "not_prepared")
    return { ...none, keeper: new PositionKeeper(key, version, 0) }

  const kept = await unsaved(positions, key)
  if (kept?.last)
    return { ...none, position: kept.last.position_ms, keeper: kept }

  const stored = await getExplanationPosition(key)
  const same = stored?.explanation_version === version
  const keeper = new PositionKeeper(
    key,
    version,
    same ? stored.client_sequence : 0,
  )
  positions.set(key, keeper)
  return {
    explanation,
    position: same ? stored.position_ms : null,
    changed: !!stored && !same,
    keeper,
  }
}

export async function openSheet(id: string): Promise<SheetKeeper> {
  let keeper = await unsaved(sheets, id)
  if (!keeper) {
    keeper = new SheetKeeper(id)
    await keeper.load()
    sheets.set(id, keeper)
  }
  await keeper.explain()
  return keeper
}

/** The board's lines above work that began from a pause (D104). */
export function linesAt(
  explanation: Explanation | null,
  from: SheetStart | null | undefined,
) {
  if (!explanation || !from || explanation.version !== from.explanation_version)
    return []
  return writtenSteps(explanation.steps ?? [], from.position_ms)
}

/** The question as the sheet shows it: the shared part, then each branch. */
export const questionOf = ({ question, questions }: Explanation) =>
  [
    question,
    ...(questions ?? []).map(({ number, text }) =>
      number ? `السؤال ${number}: ${text}` : text,
    ),
  ]
    .filter(Boolean)
    .join("\n")
