import { useSyncExternalStore } from "react"

import { characters, westernDigits } from "@/lib/validation"

/**
 * What a new student typed so far, from the first step to the account. It is
 * kept for this tab, so that a refresh loses nothing. The password is not in
 * it: that one lives in the memory of the page and goes with it.
 */
export type SignupDraft = {
  username: string
  phone: string
  email: string
  /** The sign-up the server keeps, and what it was started with. */
  sent: {
    token: string
    username: string
    phone: string
    email: string
    /** When another code may be asked for, in milliseconds. */
    resendAt: number
    verified: boolean
  } | null
  code: string
  name: string
  grade: "" | "11" | "12"
  field: "" | FieldKey
  adult: boolean
  /** The account is there, and the password that opens it was lost by a refresh. */
  made: boolean
}

/** «الحقل» of grade 12. The key is what the server keeps. */
export type FieldKey = "health" | "stem" | "human" | "business"

const EMPTY: SignupDraft = {
  username: "",
  phone: "",
  email: "",
  sent: null,
  code: "",
  name: "",
  grade: "",
  field: "",
  adult: false,
  made: false,
}

const KEY = "signup"

function stored(): SignupDraft {
  try {
    return { ...EMPTY, ...JSON.parse(sessionStorage.getItem(KEY) ?? "{}") }
  } catch {
    // Storage that is closed or was changed by hand: start again.
    return EMPTY
  }
}

let draft = stored()
let password = ""
const watchers = new Set<() => void>()

export const getDraft = () => draft

export function changeDraft(change: Partial<SignupDraft>) {
  draft = { ...draft, ...change }
  try {
    sessionStorage.setItem(KEY, JSON.stringify(draft))
  } catch {
    // Then a refresh starts again, and nothing else is lost.
  }
  for (const watcher of watchers) watcher()
}

/** Siblings share devices (D157): nothing stays once the account is made. */
export function forgetDraft() {
  draft = EMPTY
  password = ""
  startedPassword = undefined
  sessionStorage.removeItem(KEY)
  for (const watcher of watchers) watcher()
}

export function useDraft() {
  return useSyncExternalStore((watcher) => {
    watchers.add(watcher)
    return () => watchers.delete(watcher)
  }, getDraft)
}

export const getPassword = () => password
export function keepPassword(value: string) {
  password = value
}

/** The one the server has. Nobody knows it any more after a refresh. */
let startedPassword: string | undefined
export const getStartedPassword = () => startedPassword
export function startedWith(value: string) {
  startedPassword = value
}

/**
 * Why a later step sent the student back to an earlier one: said there once.
 * `username`, `phone` and `email` cannot be used after all, `code` has to be
 * confirmed again, and `over`: the hour of the sign-up has passed.
 */
export type SentBack = "username" | "phone" | "email" | "code" | "over"
let sentBack: SentBack | undefined
export function sendBack(reason: SentBack) {
  sentBack = reason
}
export const whySentBack = () => sentBack
export function saidWhy() {
  sentBack = undefined
}

/** The refusals of the server that an earlier step has to answer. */
export const SENDS_BACK: Record<string, SentBack | undefined> = {
  username_taken: "username",
  phone_limit_reached: "phone",
  email_in_use: "email",
  contact_not_confirmed: "code",
  signup_not_found: "over",
}

/**
 * When the button to send again wakes. A device whose clock is wrong waits two
 * minutes at most, and the server has the last word.
 */
export function resendAt(at: string) {
  const left = Date.parse(at) - Date.now()
  return Date.now() + Math.min(120_000, Math.max(0, left))
}

/** The first thing wrong with a username, or nothing. A short one is not yet wrong. */
export function usernameFault(value: string) {
  if (/[\u0600-\u06FF]/.test(value)) return "arabic"
  if (/\s/.test(value)) return "space"
  if (/[^a-z0-9_]/.test(value)) return "symbol"
  if (value.length > 32) return "long"
  return undefined
}

const digitsOf = (typed: string) =>
  westernDigits(typed).replace(/[\s().-]|\p{Cf}/gu, "")

/** As the server stores it, or nothing when it is no Jordanian mobile number. */
export function phoneOf(typed: string) {
  const found = /^(?:(?:\+|00)?962)?0?(7[789]\d{7})$/.exec(digitsOf(typed))
  return found ? `+962${found[1]}` : undefined
}

/** Whole as a number, and still not one that a code can be sent to. */
export const isOtherPhone = (typed: string) =>
  !phoneOf(typed) && /^\+?\d{8,15}$/.test(digitsOf(typed))

/** As a family reads it out: 079 123 4567. */
export function readablePhone(phone: string) {
  return phone.replace(/^\+962(7\d)(\d{3})(\d{4})$/, "0$1 $2 $3")
}

export function emailOf(typed: string) {
  const email = typed.trim()
  return /^[^\s@]+@[^\s@]+\.[^\s@]{2,}$/.test(email) ? email : undefined
}

export const cleanName = (typed: string) => typed.trim().replace(/\s+/g, " ")

export function nameFault(name: string) {
  if (/[^\p{L}\p{M}\s'’.-]/u.test(name)) return "letters"
  if (characters(name) > 30) return "long"
  return undefined
}

export function nameIsWhole(name: string) {
  return !nameFault(name) && (name.match(/\p{L}/gu) ?? []).length >= 2
}
