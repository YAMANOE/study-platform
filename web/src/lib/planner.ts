import {
  type QueryClient,
  queryOptions,
  useQueryClient,
} from "@tanstack/react-query"
import { useEffect, useState, useSyncExternalStore } from "react"

import {
  ApiError,
  getPlanSetup,
  getPlanTask,
  getStudyPlan,
  type PlanTask,
  type ProtectedOn,
  type StoredPlace,
  type StudyPlan,
  startPlanTask,
  type TaskTime,
} from "@/lib/api"
import { addDays, DAYS, dayKey, dayOf, monthName } from "@/lib/dates"
import { BOOK_KIND, elementKey, spoken } from "@/lib/library"
import { type Lock, lockOf } from "@/lib/plan"
import { apiErrorMessage } from "@/lib/validation"

const KEY = "study-plan"

/** Some days of the plan. One that is locked is an answer, and no failure. */
export const daysQuery = (first: Date, last: Date) =>
  queryOptions({
    queryKey: [KEY, dayKey(first), dayKey(last)],
    queryFn: async (): Promise<{ plan?: StudyPlan; lock?: Lock }> => {
      try {
        return { plan: await getStudyPlan(dayKey(first), dayKey(last)) }
      } catch (error) {
        const lock = lockOf(error)
        if (!lock) throw error
        return { lock }
      }
    },
  })

export const weekQuery = (start: Date) => daysQuery(start, addDays(start, 6))
/** The days a task can be moved to with one press. */
export const nextDaysQuery = (today: Date) =>
  daysQuery(today, addDays(today, 6))

export const taskQuery = (id: string) =>
  queryOptions({ queryKey: [KEY, "task", id], queryFn: () => getPlanTask(id) })

export const setupQuery = queryOptions({
  queryKey: [KEY, "setup"],
  queryFn: getPlanSetup,
  // Read at every visit, and never under the student's hands.
  staleTime: 0,
  refetchOnWindowFocus: false,
  refetchOnReconnect: false,
})

/** Something in the plan changed: every screen of it asks again. */
export const planChanged = (queryClient: QueryClient) =>
  queryClient.invalidateQueries({
    predicate: ({ queryKey: [area, kind] }) => area === KEY && kind !== "setup",
  })

/** The server's own words for the student, where it sent some. */
export function planErrorMessage(error: unknown) {
  if (error instanceof ApiError && error.code?.startsWith("plan_")) {
    const { message } = (error.body ?? {}) as { message?: unknown }
    if (typeof message === "string") return message
  }
  if (error instanceof ApiError && error.code === "plan_task_not_found")
    return "لم تعد هذه المهمة في خطتك."
  return apiErrorMessage(error)
}

// --- words --------------------------------------------------------------------

export const clock = (minute: number) =>
  `${String(Math.floor(minute / 60)).padStart(2, "0")}:${String(minute % 60).padStart(2, "0")}`

export const lengthOf = (minutes: number) =>
  `${minutes} ${minutes <= 10 ? "دقائق" : "دقيقة"}`

/** «درس واحد», «درسان», «3 دروس», «11 درسًا». */
const counted =
  (one: string, two: string, few: string, many: string) => (count: number) =>
    count === 1
      ? one
      : count === 2
        ? two
        : `${count} ${count % 100 >= 3 && count % 100 <= 10 ? few : many}`
export const lessonsCount = counted("درس واحد", "درسان", "دروس", "درسًا")
export const sessionsCount = counted("جلسة واحدة", "جلستان", "جلسات", "جلسة")
export const tasksCount = counted("مهمة واحدة", "مهمتان", "مهام", "مهمة")

export const NO_TIME = "بلا موعد"

/** «اليوم 16:00», «الأربعاء بلا موعد», «الأحد 17/1 16:00» further away. */
export function timeWords({ day, start_minute }: TaskTime, today: Date) {
  const at = dayOf(day ?? undefined)
  if (!at) return NO_TIME
  const away = Math.round((at.getTime() - today.getTime()) / 86_400_000)
  const name =
    away === 0
      ? "اليوم"
      : away === -1
        ? "أمس"
        : Math.abs(away) < 7
          ? DAYS[at.getDay()]
          : `${DAYS[at.getDay()]} ${at.getDate()} ${monthName(at)}`
  return `${name} ${start_minute === null ? NO_TIME : clock(start_minute)}`
}

/** The lesson, or the book where the page is in none. */
export const taskTitle = ({
  lesson,
  book_kind,
}: Pick<PlanTask, "lesson" | "book_kind">) =>
  lesson?.lesson_name ? spoken(lesson.lesson_name) : BOOK_KIND[book_kind]

/** «كتاب الطالب، صفحة 105». Of a session it is where it begins. */
export const taskPlace = ({
  book_kind,
  page,
  printed_page_number,
}: Pick<PlanTask, "book_kind" | "page" | "printed_page_number">) =>
  `${BOOK_KIND[book_kind]}، صفحة ${printed_page_number ?? page}`

export const STATE_WORDS: Partial<Record<PlanTask["state"], string>> = {
  started: "بدأتها",
  done: "أنجزتها",
  missed: "فات موعدها",
}

// --- time ---------------------------------------------------------------------

export const startOfDay = (at: Date) =>
  new Date(at.getFullYear(), at.getMonth(), at.getDate())
export const minuteOf = (at: Date) => at.getHours() * 60 + at.getMinutes()

/** The present moment, moved on twice a minute. */
export function useNow() {
  const [now, setNow] = useState(() => new Date())
  useEffect(() => {
    const timer = setInterval(() => setNow(new Date()), 30_000)
    return () => clearInterval(timer)
  }, [])
  return now
}

export const isNow = (
  { day, start_minute, minutes, state }: PlanTask,
  now: Date,
) => {
  const minute = minuteOf(now)
  return (
    state !== "done" &&
    day === dayKey(now) &&
    start_minute !== null &&
    start_minute <= minute &&
    minute < start_minute + minutes
  )
}

/** An hour that is taken, by a task or by a protected time. */
export type Taken = {
  id?: string
  day: string
  from: number
  until: number
  name: string
}
export const takenIn = (plan: StudyPlan | undefined): Taken[] => [
  ...(plan?.tasks ?? []).flatMap(
    ({ id, day, start_minute, minutes, subject }) =>
      day && start_minute !== null
        ? [
            {
              id,
              day,
              from: start_minute,
              until: start_minute + minutes,
              name: subject,
            },
          ]
        : [],
  ),
  ...(plan?.protected ?? []).map((one: ProtectedOn) => ({
    day: one.day,
    from: one.start_minute,
    until: one.end_minute,
    name: one.label,
  })),
]

export const DAY_MINUTES = 24 * 60

/** Why a task cannot stand there, as the server would say it. */
export function clashAt(
  taken: Taken[],
  { day, start_minute }: TaskTime,
  minutes: number,
  now: Date,
  own?: string,
): { past: true } | { past?: undefined; by: Taken } | undefined {
  if (day === null) return undefined
  const today = dayKey(now)
  if (
    day < today ||
    (day === today && start_minute !== null && start_minute < minuteOf(now))
  )
    return { past: true }
  if (start_minute === null) return undefined
  const by = taken.find(
    (one) =>
      // A protected time has no id, and neither has a task that is being added.
      (own === undefined || one.id !== own) &&
      one.day === day &&
      start_minute < one.until &&
      one.from < start_minute + minutes,
  )
  return by && { by }
}

/** The first quarter of an hour with room, from five in the afternoon. */
export function firstFree(
  taken: Taken[],
  day: string,
  minutes: number,
  now: Date,
  own?: string,
) {
  const fits = (start_minute: number) =>
    !clashAt(taken, { day, start_minute }, minutes, now, own)
  const quarters = Array.from({ length: 96 }, (_, index) => index * 15).filter(
    (start) => start + minutes <= DAY_MINUTES,
  )
  return (
    quarters.find((start) => start >= 17 * 60 && fits(start)) ??
    quarters.filter(fits).at(-1) ??
    17 * 60
  )
}

// --- the task of the moment -----------------------------------------------------

/**
 * What the panel begins with: the task of this hour, or the next one today, or
 * one of today without an hour, or the first of the days after.
 */
export function leadOf(tasks: PlanTask[], now: Date) {
  const open = tasks.filter(
    ({ state }) => state !== "done" && state !== "missed",
  )
  const today = open.filter(({ day }) => day === dayKey(now))
  const minute = minuteOf(now)
  return (
    today.find((one) => isNow(one, now)) ??
    today.find(
      ({ start_minute }) => start_minute !== null && start_minute >= minute,
    ) ??
    today[0] ??
    open[0]
  )
}

/** The way to the task in its book: the branch itself is open (D55). */
export const taskLink = ({
  book_id,
  page,
  activity_id,
}: Pick<PlanTask, "book_id" | "page" | "activity_id">) =>
  ({
    to: "/book/$bookId/$page",
    params: { bookId: book_id, page: String(page) },
    search: activity_id ? { open: elementKey(activity_id) } : {},
  }) as const

/** Whether the task is the place where the student stopped (D121). */
export const isWhereStopped = (task: PlanTask, places: StoredPlace[]) =>
  places.some(
    ({ book_id, page, activity_id }) =>
      book_id === task.book_id &&
      (task.activity_id
        ? activity_id === task.activity_id
        : page >= task.page && page <= task.last_page),
  )

/** Says that the task was opened. The book does not wait for it. */
export function useStart() {
  const queryClient = useQueryClient()
  return (task: PlanTask) => {
    if (task.state === "planned")
      startPlanTask(task).then(
        () => planChanged(queryClient),
        // The task only looks unopened then. Nothing the student did is lost.
        () => {},
      )
  }
}

// --- a short word with «تراجع» ---------------------------------------------------

type Told = { text: string; undo?: () => Promise<unknown> }
let told: Told | undefined
let timer: ReturnType<typeof setTimeout> | undefined
const watchers = new Set<() => void>()

/** It outlives the screen it was said on: a removed task leaves its own. */
export function tell(text?: string, undo?: Told["undo"]) {
  clearTimeout(timer)
  told = text ? { text, undo } : undefined
  if (told) timer = setTimeout(() => tell(), undo ? 8000 : 4200)
  for (const watcher of watchers) watcher()
}

const watch = (watcher: () => void) => {
  watchers.add(watcher)
  return () => {
    watchers.delete(watcher)
  }
}
export const useTold = () => useSyncExternalStore(watch, () => told)
