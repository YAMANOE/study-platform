import { Link } from "@tanstack/react-router"

import { Icon } from "@/components/app/icon"
import type { PlanTask, ProtectedOn, StudyPlan } from "@/lib/api"
import { dayKey } from "@/lib/dates"
import { subjectStyle } from "@/lib/library"
import {
  clock,
  isNow,
  lengthOf,
  minuteOf,
  STATE_WORDS,
  taskTitle,
} from "@/lib/planner"
import { cn } from "@/lib/utils"

/** An hour is 64 px high on every screen, so a block's height is its length. */
export const HOUR = 64
const UNTIMED = 52

/** The hours the grid shows: the afternoon, and as much more as is planned. */
export function hoursOf(plan: StudyPlan | undefined) {
  const spans = [
    ...(plan?.tasks ?? []).flatMap(({ start_minute, minutes }) =>
      start_minute === null ? [] : [[start_minute, start_minute + minutes]],
    ),
    ...(plan?.protected ?? []).map((one) => [one.start_minute, one.end_minute]),
  ]
  return {
    from: Math.min(14, ...spans.map(([from]) => Math.floor(from / 60))),
    until: Math.max(20, ...spans.map(([, until]) => Math.ceil(until / 60))),
  }
}
export type GridHours = ReturnType<typeof hoursOf>

/** Tasks of a day without an hour stand above its hours, one under another. */
export const roomAbove = (most: number) => 12 + Math.max(most, 1) * UNTIMED

/** Where a block stands. `line` counts the ones without an hour. */
export const spotStyle = (
  { from }: GridHours,
  start: number | null,
  minutes: number,
  line = 0,
) => ({
  "--y":
    start === null
      ? `${8 + line * UNTIMED}px`
      : `calc(var(--above) + ${((start / 60 - from) * HOUR + 1).toFixed(2)}px)`,
  "--h": `${start === null ? 48 : Math.max((minutes / 60) * HOUR - 2, 22)}px`,
})

export function TimeGrid({
  hours,
  above,
  now,
  column = 0,
  className,
  ref,
  children,
}: {
  hours: GridHours
  above: number
  /** Only where today is on the grid. */
  now?: Date
  /** The day of the week the line of now is drawn over. */
  column?: number
  className?: string
  ref?: React.Ref<HTMLDivElement>
  children: React.ReactNode
}) {
  const at = now && minuteOf(now) / 60
  const inside = at !== undefined && at >= hours.from && at <= hours.until
  return (
    <div
      ref={ref}
      data-grid
      className={cn("pl-grid", className)}
      style={
        {
          "--above": `${above}px`,
          "--hours": hours.until - hours.from,
          "--now": column,
        } as React.CSSProperties
      }
    >
      <span className="pl-hour pl-hour-none">
        <span>
          بلا
          <br />
          موعد
        </span>
      </span>
      {Array.from({ length: hours.until - hours.from + 1 }, (_, index) => {
        const hour = hours.from + index
        return (
          <span
            key={hour}
            className="pl-hour"
            style={{ top: `calc(var(--above) + ${index * HOUR}px)` }}
          >
            {!(inside && Math.abs(at - hour) < 0.45) && (
              <time>{clock(hour * 60)}</time>
            )}
          </span>
        )
      })}
      {now && inside && (
        <span
          data-now
          className="pl-now"
          style={{
            top: `calc(var(--above) + ${Math.round((at - hours.from) * HOUR)}px)`,
          }}
        >
          <time>{clock(minuteOf(now))}</time>
          <i />
        </span>
      )}
      {children}
    </div>
  )
}

/** The word of a task on its block, with its sign. */
export function Standing({ task, now }: { task: PlanTask; now: Date }) {
  if (isNow(task, now) && task.state !== "missed") return <b>الآن</b>
  const word = STATE_WORDS[task.state]
  return (
    <>
      {task.state === "done" && <Icon name="tick" />}
      {task.pinned && task.state !== "done" && <Icon name="pin" />}
      {word}
    </>
  )
}

const blockClass = (task: PlanTask, now: Date) =>
  cn(
    "pl-block",
    (task.state === "done" || task.state === "missed") && "pl-block-over",
    task.state === "missed" && "pl-block-missed",
    isNow(task, now) && "pl-block-now",
  )

/** Everything a block says, for one who does not see where it stands. */
export function labelOf(task: PlanTask, now: Date, when: string) {
  const state = isNow(task, now) ? "الآن" : STATE_WORDS[task.state]
  return [
    task.subject,
    taskTitle(task),
    when,
    lengthOf(task.minutes),
    state,
    task.pinned && "مثبّتة",
  ]
    .filter(Boolean)
    .join("، ")
}

/** A block of the day: pressed, it is the task in the panel. */
export function DayBlock({
  task,
  now,
  style,
  pressed,
  onPress,
}: {
  task: PlanTask
  now: Date
  style: object
  pressed: boolean
  onPress: () => void
}) {
  return (
    <button
      type="button"
      data-task={task.id}
      data-state={task.state}
      aria-pressed={pressed}
      aria-label={labelOf(
        task,
        now,
        task.start_minute === null ? "بلا موعد" : clock(task.start_minute),
      )}
      onClick={onPress}
      className={cn(blockClass(task, now), "pl-block-day")}
      style={{ ...subjectStyle(task.subject), ...style } as React.CSSProperties}
    >
      <b>{task.subject}</b>
      <span className="pl-block-end">
        <Standing {...{ task, now }} />
        {task.state !== "done" && task.state !== "missed" && (
          <span>{lengthOf(task.minutes)}</span>
        )}
      </span>
      <span className="pl-block-name">{taskTitle(task)}</span>
    </button>
  )
}

/** A block of the week. It opens its task, and can be dragged. */
export function WeekBlock({
  task,
  now,
  when,
  style,
  className,
  ...drag
}: {
  task: PlanTask
  now: Date
  when: string
  style: object
} & Omit<React.ComponentProps<"a">, "href" | "style">) {
  const standing =
    isNow(task, now) || STATE_WORDS[task.state] || task.pinned ? (
      <Standing {...{ task, now }} />
    ) : null
  return (
    <Link
      to="/task/$taskId"
      params={{ taskId: task.id }}
      draggable={false}
      data-task={task.id}
      data-state={task.state}
      aria-label={labelOf(task, now, when)}
      className={cn(blockClass(task, now), "pl-block-week", className)}
      style={{ ...subjectStyle(task.subject), ...style } as React.CSSProperties}
      {...drag}
    >
      <b className="pl-cut">{task.subject}</b>
      <span className="pl-cut">
        {standing}
        {!STATE_WORDS[task.state] && !isNow(task, now) && taskTitle(task)}
      </span>
    </Link>
  )
}

/** A private lesson, school, rest: nothing is put over it. It is changed where it was written. */
export function ProtectedBlock({
  one,
  style,
  day,
}: {
  one: ProtectedOn
  style: object
  /** On the grid of one day. */
  day?: boolean
}) {
  return (
    <Link
      to="/arrange"
      draggable={false}
      data-protected
      aria-label={`${one.subject ? `${one.subject}، ` : ""}${one.label}، من ${clock(one.start_minute)} إلى ${clock(one.end_minute)}، وقت محميّ`}
      className={cn(
        "pl-block",
        day ? "pl-block-day" : "pl-block-week",
        !one.subject && "pl-block-plain",
      )}
      style={
        {
          ...(one.subject && subjectStyle(one.subject)),
          ...style,
        } as React.CSSProperties
      }
    >
      <b className="pl-cut">{one.subject ?? one.label}</b>
      {day ? (
        <>
          <span className="pl-block-end">
            <Icon name="pin" />
            {lengthOf(one.end_minute - one.start_minute)}
          </span>
          {one.subject && <span className="pl-block-name">{one.label}</span>}
        </>
      ) : (
        <span className="pl-cut">
          <Icon name="pin" />
          {one.subject ? one.label : "ثابت"}
        </span>
      )}
    </Link>
  )
}

/** The hours of one day. */
export function DayGrid({
  plan,
  day,
  now,
  chosen,
  onChoose,
}: {
  plan: StudyPlan
  day: Date
  now: Date
  chosen?: string
  onChoose: (task: PlanTask) => void
}) {
  const key = dayKey(day)
  const own = {
    ...plan,
    tasks: plan.tasks.filter((task) => task.day === key),
    protected: plan.protected.filter((one) => one.day === key),
  }
  const hours = hoursOf(own)
  const loose = own.tasks.filter(({ start_minute }) => start_minute === null)
  return (
    <TimeGrid
      hours={hours}
      above={roomAbove(loose.length)}
      now={key === dayKey(now) ? now : undefined}
    >
      {own.protected.map((one) => (
        <ProtectedBlock
          key={`${one.start_minute}`}
          one={one}
          day
          style={spotStyle(
            hours,
            one.start_minute,
            one.end_minute - one.start_minute,
          )}
        />
      ))}
      {own.tasks.map((task) => (
        <DayBlock
          key={task.id}
          {...{ task, now }}
          pressed={task.id === chosen}
          onPress={() => onChoose(task)}
          style={spotStyle(
            hours,
            task.start_minute,
            task.minutes,
            loose.indexOf(task),
          )}
        />
      ))}
    </TimeGrid>
  )
}
