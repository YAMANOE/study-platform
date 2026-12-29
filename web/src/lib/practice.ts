import {
  ApiError,
  type Explanation,
  type ExplanationPosition,
  type ExplanationStep,
  getExplanation,
  getExplanationPosition,
  getSheet,
  putExplanationPosition,
  putSheet,
  type SheetStart,
  type SheetWork,
  type StoredSheet,
} from "@/lib/api"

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
  private waiting?: () => string
  private sending?: { body: string; operationId: string }
  private stopped = false
  private running?: Promise<void>
  private readonly watchers = new Set<() => void>()

  constructor(
    private readonly send: (body: string, operationId: string) => Promise<void>,
    /** The server refused it, and sending it again would not help. */
    private readonly onRefused: (error: unknown) => void,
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
    else this.show("saved")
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
      if (!this.sending && this.waiting) {
        this.sending = {
          body: this.waiting(),
          operationId: crypto.randomUUID(),
        }
        this.waiting = undefined
      }
      if (!this.sending) break
      try {
        await this.send(this.sending.body, this.sending.operationId)
        this.sending = undefined
      } catch (error) {
        const status = error instanceof ApiError ? error.status : 0
        if (status === 0 || status === 429 || status >= 500) {
          setTimeout(() => !this.stopped && this.run(), RETRY_MS)
        } else {
          this.sending = undefined
          // Going on over a newer copy is the student's choice, not ours.
          this.stopped = status === 409
          this.onRefused(error)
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

const hasWork = (work: SheetWork | null): work is SheetWork =>
  !!work && (work.strokes.length > 0 || work.typed.length > 0)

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
    },
  )
  work: SheetWork | null
  revision: number
  /** The newer sheet the server holds, when it refused ours. */
  conflict?: StoredSheet
  /** What was on the sheet before the student asked for a clean one. */
  previous?: SheetWork

  constructor(
    private readonly activityId: string,
    stored: StoredSheet | null,
  ) {
    this.work = stored
    this.revision = stored?.revision ?? 0
  }

  private body(work: SheetWork, revision: number) {
    return JSON.stringify({
      activity_id: this.activityId,
      base_revision: revision,
      started_from: work.started_from,
      strokes: work.strokes,
      typed: work.typed,
    })
  }

  save(work: SheetWork) {
    this.work = work
    this.outbox.put(() => this.body(work, this.revision))
  }

  /**
   * The API holds one sheet for each activity, and a separate copy of any work
   * it refuses because the sheet moved on (D109). Work about to be replaced is
   * sent as such, so the server has it apart before the sheet changes.
   */
  private async keepCopy(work: SheetWork) {
    try {
      const body = this.body(work, 0)
      this.revision = (await putSheet(body, crypto.randomUUID())).revision
    } catch (error) {
      if (!(error instanceof ApiError && error.code === "sheet_conflict"))
        throw error
    }
  }

  /** Only when the student says so: what is here goes over what is stored. */
  async keepMine() {
    const { conflict, work } = this
    if (!conflict || !work) return
    await this.keepCopy(conflict)
    this.revision = conflict.revision
    this.conflict = undefined
    this.save(work)
    this.outbox.resume()
  }

  takeStored() {
    if (!this.conflict) return
    this.work = this.conflict
    this.revision = this.conflict.revision
    this.conflict = undefined
    this.outbox.drop()
    this.outbox.resume()
  }

  /** «حلّ لحالك»: nothing on the sheet, and the last work kept (D180). */
  async startClean() {
    if (!hasWork(this.work) || this.conflict) return
    await this.outbox.settled()
    await this.keepCopy(this.work)
    this.previous = this.work
    this.work = null
  }

  async backToPrevious() {
    const { previous, work } = this
    if (!previous) return
    if (hasWork(work)) await this.keepCopy(work)
    this.previous = hasWork(work) ? work : undefined
    this.save(previous)
  }
}

/** What the server holds, as it sends it inside a 409. */
function storedIn<T>(error: unknown, field: string): T | undefined {
  if (!(error instanceof ApiError) || error.status !== 409) return undefined
  return Object.values(error.body ?? {}).find(
    (one) => !!one && typeof one === "object" && field in one,
  )
}

/**
 * Closing does not wait for the last save. Opening again does, and takes the
 * same keeper back when that save could not leave, so nothing is lost.
 */
const positions = new Map<string, PositionKeeper>()
const sheets = new Map<string, SheetKeeper>()

async function unsaved<T extends { outbox: Outbox }>(
  kept: Map<string, T>,
  id: string,
) {
  const keeper = kept.get(id)
  await keeper?.outbox.settled()
  return keeper?.outbox.pending ? keeper : undefined
}

/** Siblings share devices (D157). */
export function forgetWork() {
  for (const kept of [positions, sheets]) {
    for (const { outbox } of kept.values()) outbox.close()
    kept.clear()
  }
}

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

export type OpenSheet = {
  keeper: SheetKeeper
  /** Of the explanation the sheet goes on from, when there is one. */
  explanation: Explanation | null
}

export async function openSheet(id: string): Promise<OpenSheet> {
  let keeper = await unsaved(sheets, id)
  if (!keeper) {
    keeper = new SheetKeeper(id, await getSheet(id))
    sheets.set(id, keeper)
  }
  const explanation = keeper.work?.started_from
    ? await getExplanation(id)
    : null
  return { keeper, explanation }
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
