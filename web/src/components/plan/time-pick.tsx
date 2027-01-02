import { useQuery } from "@tanstack/react-query"
import { useState } from "react"

import { Icon } from "@/components/app/icon"
import { Refused } from "@/components/plan/told"
import type { PlanTask, TaskTime } from "@/lib/api"
import { addDays, DAYS, dayKey } from "@/lib/dates"
import {
  clashAt,
  clock,
  DAY_MINUTES,
  firstFree,
  lengthOf,
  NO_TIME,
  nextDaysQuery,
  startOfDay,
  type Taken,
  takenIn,
  timeWords,
} from "@/lib/planner"
import { useOperation } from "@/lib/use-operation"

const QUARTER = 15

/** Two keys with what they change between them. */
export function Stepper({
  less,
  more,
  onLess,
  onMore,
  children,
}: {
  less: string
  more: string
  onLess?: () => void
  onMore?: () => void
  children: React.ReactNode
}) {
  const key = (name: string, icon: "plus" | "minus", press?: () => void) => (
    <button
      type="button"
      aria-label={name}
      aria-disabled={!press}
      onClick={press}
      className="app-square"
    >
      <Icon name={icon} size={24} />
    </button>
  )
  return (
    <div className="pl-stepper">
      {key(less, "minus", onLess)}
      {children}
      {key(more, "plus", onMore)}
    </div>
  )
}

export function LengthPick({
  minutes,
  onChange,
}: {
  minutes: number
  onChange: (minutes: number) => void
}) {
  const to = (next: number) =>
    next >= QUARTER && next <= 240 ? () => onChange(next) : undefined
  return (
    <Stepper
      less="أقصر بربع ساعة"
      more="أطول بربع ساعة"
      onLess={to(minutes - QUARTER)}
      onMore={to(minutes + QUARTER)}
    >
      <output data-length>{lengthOf(minutes)}</output>
    </Stepper>
  )
}

/** The seven days from today with their hours, and none. */
export function useTaken(now: Date) {
  const { data } = useQuery(nextDaysQuery(startOfDay(now)))
  return { taken: takenIn(data?.plan), plan: data?.plan }
}

/** A day and an hour, or none. What is wrong with them is said by `problemOf`. */
export function TimePick({
  value,
  minutes,
  taken,
  now,
  own,
  onChange,
}: {
  value: TaskTime
  minutes: number
  taken: Taken[]
  now: Date
  own?: string
  onChange: (value: TaskTime) => void
}) {
  const today = startOfDay(now)
  const start = value.start_minute
  const toDay = (day: string) =>
    onChange({
      day,
      start_minute:
        start !== null &&
        !clashAt(taken, { day, start_minute: start }, minutes, now, own)
          ? start
          : firstFree(taken, day, minutes, now, own),
    })
  const toHour = (next: number) =>
    next >= 0 && next + minutes <= DAY_MINUTES
      ? () => onChange({ day: value.day, start_minute: next })
      : undefined
  return (
    <>
      {/* biome-ignore lint/a11y/useSemanticElements: a fieldset draws a frame. */}
      <div role="group" aria-label="اليوم" className="pl-days">
        {Array.from({ length: 7 }, (_, index) => {
          const at = addDays(today, index)
          const day = dayKey(at)
          return (
            <button
              key={day}
              type="button"
              aria-pressed={value.day === day}
              onClick={() => toDay(day)}
              className="app-choice"
            >
              {index === 0 ? "اليوم" : `${DAYS[at.getDay()]} ${at.getDate()}`}
            </button>
          )
        })}
        <button
          type="button"
          aria-pressed={value.day === null}
          onClick={() => onChange({ day: null, start_minute: null })}
          className="app-choice"
        >
          {NO_TIME}
        </button>
      </div>
      {start !== null && (
        <Stepper
          less="أبكر بربع ساعة"
          more="أبعد بربع ساعة"
          onLess={toHour(start - QUARTER)}
          onMore={toHour(start + QUARTER)}
        >
          <select
            aria-label="الساعة"
            value={start}
            onChange={({ target }) => toHour(Number(target.value))?.()}
          >
            {Array.from({ length: 96 }, (_, index) => index * QUARTER)
              .concat(start % QUARTER ? [start] : [])
              .sort((a, b) => a - b)
              .map((minute) => (
                <option key={minute} value={minute}>
                  {clock(minute)}
                </option>
              ))}
          </select>
        </Stepper>
      )}
    </>
  )
}

/** What is wrong with a time, in the words of the boards. */
export function problemOf(
  taken: Taken[],
  value: TaskTime,
  minutes: number,
  now: Date,
  own?: string,
) {
  const clash = clashAt(taken, value, minutes, now, own)
  if (!clash) return undefined
  return clash.past
    ? "هذا الوقت مضى."
    : `هذا الوقت فيه ${clash.by.name} حتى ${clock(clash.by.until)}.`
}

/** «غيّر الموعد»: day, hour, what it does, and the yes. The way without a hand on the grid. */
export function Mover({
  task,
  now,
  onMove,
  onCancel,
}: {
  task: PlanTask
  now: Date
  /** Throws when the server says no. */
  onMove: (to: TaskTime) => Promise<unknown>
  onCancel: () => void
}) {
  const from: TaskTime = { day: task.day, start_minute: task.start_minute }
  const [to, setTo] = useState(from)
  const { taken } = useTaken(now)
  const { run, busy, error } = useOperation(() => onMove(to))
  const today = startOfDay(now)
  const same = to.day === from.day && to.start_minute === from.start_minute
  const problem = same
    ? undefined
    : problemOf(taken, to, task.minutes, now, task.id)
  const stopped = same || !!problem
  return (
    <div data-mover className="pl-mover">
      <TimePick
        value={to}
        minutes={task.minutes}
        own={task.id}
        onChange={setTo}
        {...{ taken, now }}
      />
      <p aria-live="polite" className={problem ? "app-no" : undefined}>
        {same
          ? "اختر يومًا أو ساعة."
          : (problem ??
            (from.day === null
              ? `إلى ${timeWords(to, today)}`
              : `من ${timeWords(from, today)} إلى ${timeWords(to, today)}`))}
      </p>
      <Refused error={error} />
      <div className="app-keys">
        <button
          type="button"
          aria-disabled={stopped || busy}
          aria-busy={busy}
          onClick={() => !stopped && run()}
          className="app-key app-key-main"
        >
          انقلها
        </button>
        <button type="button" onClick={onCancel} className="app-key">
          إلغاء
        </button>
      </div>
    </div>
  )
}
