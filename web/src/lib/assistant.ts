import {
  ApiError,
  type AskedPlace,
  type AssistantMessage,
  ask,
  type Citation,
  getTalk,
  type Sees,
  startTalk,
  stopAnswer,
} from "@/lib/api"
import { notice } from "@/lib/notices"

/*
 * The one assistant of the app. Its window comes and goes, and what was said,
 * with an answer that is still on its way, stays here until the page is left
 * or the student is another: lib/student.ts calls `meetStudent` and
 * `forgetAssistant`, and whatever is kept here has to be in both.
 */

/** Whose it is. What is kept on the device is kept under their id. */
let student: string | undefined

// --- the window -------------------------------------------------------------------

export type Window = {
  large: boolean
  /** The full screen it was opened in, which lets nothing outside it be used. */
  inside?: Element
}
export const assistantWindow = notice<Window>()

const keep = (key: string, value: string) => {
  if (!student) return
  try {
    localStorage.setItem(`${key}-${student}`, value)
  } catch {
    // It then holds until the page is closed.
  }
}
const kept = (key: string) => {
  try {
    return localStorage.getItem(`${key}-${student}`)
  } catch {
    return null
  }
}

const HIDDEN = "assistant-hidden"
/** Put away altogether. The settings bring it back. */
export const assistantHidden = notice<boolean>()
export function hideAssistant(hide: boolean) {
  assistantHidden.set(hide)
  keep(HIDDEN, hide ? "yes" : "no")
  if (hide) closeAssistant()
}

/** A place an answer names, marked on its page while the window is open. */
export const pointed = notice<Citation>()

export function closeAssistant() {
  assistantWindow.set(undefined)
  pointed.set(undefined)
}

// --- what it sees -----------------------------------------------------------------

/** Where the student is in a book. Said by the reader, and by nothing else. */
export type Standing = {
  place: AskedPlace
  book: string
  kind: string
  number: string
  lesson?: string
  /** What is open on the page. */
  activity?: { name: string; solved: boolean }
}
export const standing = notice<Standing>()

const SEES = "assistant-sees"
const DEFAULT: Sees = { page: true, question: true, writing: false }
/** What goes with a question. What was typed goes only when the student says so. */
const switches = notice<Sees>()
function readSwitches(): Sees {
  try {
    return { ...DEFAULT, ...JSON.parse(kept(SEES) ?? "{}") }
  } catch {
    return DEFAULT
  }
}
export const useSees = () => switches.use() ?? DEFAULT
export function setSees(change: Partial<Sees>) {
  const next = { ...DEFAULT, ...switches.get(), ...change }
  switches.set(next)
  keep(SEES, JSON.stringify(next))
}

// --- what is said -----------------------------------------------------------------

export type Talk = {
  id?: string
  messages: AssistantMessage[]
  /** An answer on its way: the sentences that passed so far, and their places. */
  coming?: { id?: string; text: string; citations: Citation[] }
  /** A question without an answer. Sent again, it is the same question. */
  failed?: { question: Question; error: ApiError }
  /** The subject or the book he chose, for the questions after it. */
  chosen?: Pick<Asked, "place" | "sees">
}
type Asked = { text: string; place?: AskedPlace; sees: Sees }
type Question = { asked: Asked; operationId: string }

const EMPTY: Talk = { messages: [] }
const NOTHING_YET = { text: "", citations: [] }
const talk = notice<Talk>()
export const useTalk = () => talk.use() ?? EMPTY

/** Another conversation, or an empty one. An answer on its way is then let go. */
export async function openTalk(id?: string) {
  const whose = student
  const found = id ? { id, messages: (await getTalk(id)).messages } : undefined
  if (student === whose) talk.set(found)
}

// --- whose it is ------------------------------------------------------------------

/** The student is known: their own choices on this device. */
export function meetStudent(id: string) {
  if (student === id) return
  forgetAssistant()
  student = id
  assistantHidden.set(kept(HIDDEN) === "yes")
  switches.set(readSwitches())
}

/** Siblings share devices (D157): nothing of this student is left in the page. */
export function forgetAssistant() {
  student = undefined
  closeAssistant()
  talk.set(undefined)
  standing.set(undefined)
  assistantHidden.set(undefined)
  switches.set(undefined)
}

const mine = (text: string): AssistantMessage => ({
  id: crypto.randomUUID(),
  author: "student",
  kind: null,
  state: "done",
  text,
  citations: [],
  actions: [],
  steps: [],
})

/** `place` is another than where the student is: a book chosen from two, or a subject. */
export function askAssistant(
  text: string,
  place?: AskedPlace,
  only?: Partial<Sees>,
) {
  const now = talk.get() ?? EMPTY
  if (now.coming) return
  const own = switches.get() ?? DEFAULT
  const chosen = place ? { place, sees: { ...own, ...only } } : now.chosen
  const here = standing.get()
  const asked =
    here && !place
      ? { text, place: here.place, sees: own }
      : { text, sees: own, ...chosen }
  talk.set({ id: now.id, chosen, messages: [...now.messages, mine(text)] })
  return hear({ asked, operationId: crypto.randomUUID() })
}

export function askAgain() {
  const failed = talk.get()?.failed
  if (failed) return hear(failed.question)
}

async function hear(question: Question) {
  const { asked, operationId } = question
  let now: Talk = {
    ...(talk.get() ?? EMPTY),
    failed: undefined,
    coming: NOTHING_YET,
  }
  talk.set(now)
  /** False once the student is in another conversation. */
  const change = (next: Partial<Talk>) => {
    if (talk.get() !== now) return false
    now = { ...now, ...next }
    talk.set(now)
    return true
  }
  try {
    const id = now.id ?? (await startTalk(crypto.randomUUID())).id
    if (!change({ id })) return
    for await (const { event, data } of ask(id, asked, operationId)) {
      const coming = now.coming ?? NOTHING_YET
      if (event === "error") throw new ApiError(503, data.code, undefined, data)
      const heard =
        event === "begin"
          ? { coming: { ...coming, id: data.answer_id } }
          : event === "text"
            ? {
                coming: {
                  ...coming,
                  text: coming.text + data.text,
                  citations: [...coming.citations, ...data.citations],
                },
              }
            : // It takes the place of what was heard: a later sentence may have failed.
              { messages: [...now.messages, data], coming: undefined }
      if (!change(heard) || event === "end") return
    }
    throw new ApiError(0)
  } catch (error) {
    if (!(error instanceof ApiError)) throw error
    change({ coming: undefined, failed: { question, error } })
  }
}

export function stopTalking() {
  const id = talk.get()?.coming?.id
  return id && stopAnswer(id)
}

// --- the sentences of an answer ---------------------------------------------------

export type Sentence = { text: string; cites: number[] }
const MARKS = /(?:\s*\[\[\d+\]\])+\s*[.؟?!،]*/g

/** The words up to each mark, with what they rest on. Neighbours that rest on the same stand together. */
export function sentencesOf(answer: string): Sentence[] {
  const found: Sentence[] = []
  const add = (text: string, cites: number[]) => {
    if (!/[\p{L}\d$]/u.test(text)) return
    const last = found.at(-1)
    if (last && cites.length > 0 && last.cites.join() === cites.join())
      last.text += ` ${text.trim()}`
    else found.push({ text: text.trim(), cites })
  }
  let from = 0
  for (const mark of answer.matchAll(MARKS)) {
    const stop = mark[0].replace(/\[\[\d+\]\]|\s/g, "")
    const cites = [...mark[0].matchAll(/\d+/g)].map(([n]) => Number(n))
    add(answer.slice(from, mark.index).trimEnd() + stop, [...new Set(cites)])
    from = mark.index + mark[0].length
  }
  add(answer.slice(from), [])
  return found
}
