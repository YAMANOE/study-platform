import { useSyncExternalStore } from "react"

import {
  type ApiError,
  type RunningExam,
  type StudyDevice,
  watchRefusals,
} from "@/lib/api"

/** One value that the whole app watches. */
export function notice<T>() {
  let value: T | undefined
  const watchers = new Set<() => void>()
  const watch = (watcher: () => void) => {
    watchers.add(watcher)
    return () => {
      watchers.delete(watcher)
    }
  }
  const get = () => value
  return {
    get,
    set(next: T | undefined) {
      if (value === next) return
      value = next
      for (const watcher of watchers) watcher()
    },
    use: () => useSyncExternalStore(watch, get),
  }
}

/** Why this device may not study now, with the server's own words (D160). */
export type StudyStop = {
  code: "study_on_another_device" | "device_not_registered"
  message: string
  study?: StudyDevice
}

export const studyStop = notice<StudyStop>()
/** Another student is signed in on this browser now (D157). */
export const displaced = notice<true>()

export function stopOf(error: unknown): StudyStop | undefined {
  const { status, code, body } = (error ?? {}) as Partial<ApiError>
  if (
    status !== 409 ||
    (code !== "study_on_another_device" && code !== "device_not_registered")
  )
    return undefined
  const { message, study } = (body ?? {}) as Partial<StudyStop>
  return typeof message === "string" ? { code, message, study } : undefined
}

/** Help is closed while an exam runs (D131, D132). */
export function examIn(error: unknown): RunningExam | undefined {
  const { code, body } = (error ?? {}) as Partial<ApiError>
  return code === "exam_in_progress" ? (body as RunningExam) : undefined
}

// Whichever request is the first to hear of it: a save, a page, a place.
watchRefusals((error) => {
  const stop = stopOf(error)
  if (stop) studyStop.set(stop)
  if (error.code === "another_account") displaced.set(true)
})
