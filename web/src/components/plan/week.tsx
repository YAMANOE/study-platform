import { useQueryClient } from "@tanstack/react-query"
import { Link } from "@tanstack/react-router"
import { useEffect, useRef, useState } from "react"

import { Icon } from "@/components/app/icon"
import {
  type GridHours,
  HOUR,
  hoursOf,
  labelOf,
  ProtectedBlock,
  roomAbove,
  Standing,
  spotStyle,
  TimeGrid,
  WeekBlock,
} from "@/components/plan/grid"
import { Mark } from "@/components/plan/parts"
import { Mover } from "@/components/plan/time-pick"
import { Refused } from "@/components/plan/told"
import {
  changePlanTask,
  type PlanTask,
  type StudyPlan,
  type TaskTime,
  undoPlanTask,
} from "@/lib/api"
import { addDays, DAYS, dayKey } from "@/lib/dates"
import { subjectStyle } from "@/lib/library"
import {
  clashAt,
  clock,
  DAY_MINUTES,
  isNow,
  lengthOf,
  NO_TIME,
  planChanged,
  STATE_WORDS,
  startOfDay,
  takenIn,
  taskTitle,
  tell,
  timeWords,
} from "@/lib/planner"
import { useOperation } from "@/lib/use-operation"
import { cn } from "@/lib/utils"

/** Moves a task and says so, with the way back. Throws when it may not. */
export function useMove() {
  const queryClient = useQueryClient()
  return async (task: PlanTask, when: TaskTime) => {
    const moved = await changePlanTask(task, { when })
    await planChanged(queryClient)
    tell(`نُقلت إلى ${timeWords(when, startOfDay(new Date()))}.`, () =>
      undoPlanTask(moved),
    )
  }
}

// --- the lists under the grid ----------------------------------------------------

export type Groups = Record<"today" | "loose" | "week", PlanTask[]>

/** The same tasks as on the grid, in the lists under it (D143, D233). */
export function groupsOf(plan: StudyPlan, now: Date): Groups {
  const today = dayKey(now)
  const missed = plan.tasks.filter(({ state }) => state === "missed")
  return {
    today: plan.tasks.filter(
      ({ day, state }) => day === today && state !== "missed",
    ),
    loose: [...plan.waiting, ...missed],
    week: plan.tasks.filter(
      ({ day, state }) => day !== today && state !== "missed",
    ),
  }
}

export function Fold({
  title,
  start = true,
  onAdd,
  children,
}: {
  title: string
  start?: boolean
  onAdd?: () => void
  children: React.ReactNode
}) {
  const [open, setOpen] = useState(start)
  return (
    <>
      <div className="pl-fold">
        <h2>
          <button
            type="button"
            aria-expanded={open}
            onClick={() => setOpen(!open)}
            className="app-act"
          >
            <Icon name={open ? "up" : "down"} />
            <span>{title}</span>
          </button>
        </h2>
        {onAdd && (
          <button
            type="button"
            aria-label={`أضف مهمة إلى ${title}`}
            onClick={onAdd}
            className="app-square"
          >
            <Icon name="plus" size={24} />
          </button>
        )}
      </div>
      {open && children}
    </>
  )
}

/** What stands at the end of a task's line. */
function whenOf(task: PlanTask, now: Date, day: boolean) {
  if (isNow(task, now)) return "الآن"
  const word = STATE_WORDS[task.state]
  if (word) return word
  if (task.start_minute === null) return NO_TIME
  return day ? timeWords(task, startOfDay(now)) : clock(task.start_minute)
}

export function TaskLines({
  tasks,
  now,
  day = false,
  drag,
}: {
  tasks: PlanTask[]
  now: Date
  /** Whether the day is said too. */
  day?: boolean
  drag?: (task: PlanTask) => React.ComponentProps<"a">
}) {
  return (
    <ul>
      {tasks.map((task) => (
        <li key={task.id}>
          <Link
            to="/task/$taskId"
            params={{ taskId: task.id }}
            draggable={false}
            data-line={task.id}
            className="pl-line"
            style={subjectStyle(task.subject) as React.CSSProperties}
            {...drag?.(task)}
          >
            <Mark
              done={
                task.state === "done"
                  ? "tick"
                  : isNow(task, now)
                    ? "full"
                    : undefined
              }
            />
            <span className="pl-words">
              <span className="block">{task.subject}</span>
              <span className="block pl-cut">{taskTitle(task)}</span>
            </span>
            <span className="pl-end app-t14 app-soft">
              {whenOf(task, now, day)}
            </span>
          </Link>
        </li>
      ))}
    </ul>
  )
}

// --- the grid of a wide screen, with a task in the hand -----------------------------

type Spot = TaskTime & { problem?: "past" | "taken" }
type Hand = {
  task: PlanTask
  /** From the corner of the block to the finger. */
  dx: number
  dy: number
  x: number
  y: number
  spot?: Spot
}

/** So near to the edge of the window the page moves, so much in a frame. */
const EDGE = 56
const STEP = 8

/**
 * Dragging a task, from the grid or from a list, to an hour of the week. The
 * place it would land on is shown, and letting go asks before anything moves.
 */
export function useDrag(plan: StudyPlan, start: Date, now: Date) {
  const grid = useRef<HTMLDivElement>(null)
  const pressed = useRef<{
    task: PlanTask
    x: number
    y: number
    dx: number
    dy: number
  }>(undefined)
  const skip = useRef(false)
  const [hand, setHand] = useState<Hand>()
  const [asked, setAsked] = useState<{ task: PlanTask; to: TaskTime }>()
  const hours = hoursOf(plan)
  const taken = takenIn(plan)
  const most = Math.max(
    ...DAYS.map((_, index) => {
      const day = dayKey(addDays(start, index))
      return plan.tasks.filter(
        (one) => one.day === day && one.start_minute === null,
      ).length
    }),
  )
  const above = roomAbove(most)

  const spotAt = (
    task: PlanTask,
    x: number,
    y: number,
    dy: number,
  ): Spot | undefined => {
    const box = grid.current?.getBoundingClientRect()
    if (!box) return undefined
    const column = Math.floor((box.right - 56 - x) / ((box.width - 56) / 7))
    const top = y - box.top
    if (column < 0 || column > 6 || top < -16 || y > box.bottom + 16)
      return undefined
    const quarter =
      Math.round((((top - dy - above) / HOUR) * 60) / 15) * 15 + hours.from * 60
    const to = {
      day: dayKey(addDays(start, column)),
      start_minute:
        top < above
          ? null
          : Math.min(
              Math.max(quarter, hours.from * 60),
              DAY_MINUTES - task.minutes,
            ),
    }
    const clash = clashAt(taken, to, task.minutes, now, task.id)
    return { ...to, problem: clash && (clash.past ? "past" : "taken") }
  }

  // The lists stand under the hours: a task held at the edge of the window
  // brings the rest of the page to it.
  const held = useRef<Hand>(undefined)
  held.current = hand
  const inHand = !!hand
  const spotOf = useRef(spotAt)
  spotOf.current = spotAt
  useEffect(() => {
    if (!inHand) return
    let frame = requestAnimationFrame(function next() {
      const { current } = held
      if (current) {
        const { task, x, y, dy } = current
        const by =
          y < EDGE
            ? -STEP
            : y > document.documentElement.clientHeight - EDGE
              ? STEP
              : 0
        const before = window.scrollY
        if (by) window.scrollBy({ top: by, behavior: "instant" })
        if (window.scrollY !== before)
          setHand({ ...current, spot: spotOf.current(task, x, y, dy) })
      }
      frame = requestAnimationFrame(next)
    })
    return () => cancelAnimationFrame(frame)
  }, [inHand])

  const drag = (task: PlanTask) => ({
    onPointerDown: (event: React.PointerEvent<HTMLAnchorElement>) => {
      skip.current = false
      if (event.button || asked) return
      const node = event.currentTarget
      const block = node.dataset.task ? node.getBoundingClientRect() : undefined
      pressed.current = {
        task,
        x: event.clientX,
        y: event.clientY,
        dx: block ? block.right - event.clientX : 48,
        dy: block ? event.clientY - block.top : 24,
      }
      node.setPointerCapture(event.pointerId)
    },
    onPointerMove: ({ clientX: x, clientY: y }: React.PointerEvent) => {
      const held = pressed.current
      if (!held) return
      if (!skip.current) {
        if (Math.hypot(x - held.x, y - held.y) < 6) return
        skip.current = true
        if (task.state === "done") {
          pressed.current = undefined
          tell("هذه المهمة منجزة، وتبقى في مكانها.")
          return
        }
        tell()
      }
      const { dx, dy } = held
      setHand({ task, dx, dy, x, y, spot: spotAt(task, x, y, dy) })
    },
    onPointerUp: () => {
      pressed.current = undefined
      if (!hand) return
      setHand(undefined)
      const { spot } = hand
      if (!spot) return
      if (spot.problem)
        return tell(
          spot.problem === "taken"
            ? "هذا الوقت محجوز. اختر وقتًا فارغًا."
            : "هذا الوقت مضى. اختر وقتًا قادمًا.",
        )
      const { day, start_minute } = spot
      if (day !== task.day || start_minute !== task.start_minute)
        setAsked({ task, to: { day, start_minute } })
    },
    onPointerCancel: () => {
      pressed.current = undefined
      setHand(undefined)
    },
    onClickCapture: (event: React.MouseEvent) => {
      // The press that ended a drag opens nothing.
      if (!skip.current) return
      skip.current = false
      event.preventDefault()
      event.stopPropagation()
    },
  })
  return { grid, drag, hand, asked, setAsked, hours, above }
}

export function WeekGrid({
  plan,
  start,
  now,
  dragging: { grid, drag, hand, asked, hours, above },
}: {
  plan: StudyPlan
  start: Date
  now: Date
  dragging: ReturnType<typeof useDrag>
}) {
  const days = DAYS.map((_, index) => dayKey(addDays(start, index)))
  const moved = hand?.task ?? asked?.task
  const box = grid.current?.getBoundingClientRect()
  // A task from the list has no block here until it is let go.
  const shown =
    moved && !plan.tasks.some(({ id }) => id === moved.id)
      ? [...plan.tasks, moved]
      : plan.tasks
  const today = startOfDay(now)
  const lineOf = (task: PlanTask) =>
    plan.tasks
      .filter((one) => one.day === task.day && one.start_minute === null)
      .indexOf(task)
  const column = days.indexOf(dayKey(now))
  return (
    <TimeGrid
      ref={grid}
      {...{ hours, above }}
      now={column < 0 ? undefined : now}
      column={column}
      className="pl-grid-week"
    >
      {DAYS.slice(1).map((name, index) => (
        <i
          key={name}
          className="pl-column"
          style={{ "--d": index + 1 } as React.CSSProperties}
        />
      ))}
      {hand?.spot && (
        <Slot spot={hand.spot} {...{ hours, days }} task={hand.task} />
      )}
      {plan.protected.map((one) => (
        <ProtectedBlock
          key={`${one.day} ${one.start_minute}`}
          one={one}
          style={{
            "--d": days.indexOf(one.day),
            ...spotStyle(
              hours,
              one.start_minute,
              one.end_minute - one.start_minute,
            ),
          }}
        />
      ))}
      {shown.map((task) => {
        const held = hand?.task.id === task.id && hand
        const at = asked?.task.id === task.id ? asked.to : task
        const day = days.indexOf(at.day ?? "")
        if (day < 0 && !held) return null
        return (
          <WeekBlock
            key={task.id}
            {...{ task, now }}
            when={timeWords(at, today)}
            className={cn(
              held && "pl-held",
              asked?.task.id === task.id && "pl-asked",
            )}
            style={{
              "--d": Math.max(day, 0),
              ...spotStyle(
                hours,
                at.start_minute,
                task.minutes,
                Math.max(lineOf(task), 0),
              ),
              ...(held &&
                box && {
                  right: box.right - held.x - held.dx,
                  top: held.y - box.top - held.dy,
                }),
            }}
            {...drag(task)}
          />
        )
      })}
    </TimeGrid>
  )
}

function Slot({
  spot,
  hours,
  days,
  task,
}: {
  spot: Spot
  hours: GridHours
  days: string[]
  task: PlanTask
}) {
  return (
    <span
      data-slot={spot.problem ?? "free"}
      className="pl-slot"
      style={
        {
          "--d": days.indexOf(spot.day ?? ""),
          ...spotStyle(hours, spot.start_minute, task.minutes),
        } as React.CSSProperties
      }
    >
      <b>
        {spot.problem === "past"
          ? "وقت مضى"
          : spot.problem === "taken"
            ? "محجوز"
            : spot.start_minute === null
              ? NO_TIME
              : clock(spot.start_minute)}
      </b>
    </span>
  )
}

/** A question above everything, until it is answered. Escape is a no. */
function Answer({
  label,
  onNo,
  children,
}: {
  label: string
  onNo: () => void
  children: React.ReactNode
}) {
  const node = useRef<HTMLElement>(null)
  useEffect(() => {
    const before = document.activeElement
    node.current?.focus({ preventScroll: true })
    return () =>
      (before as HTMLElement | null)?.focus?.({ preventScroll: true })
  }, [])
  return (
    <section
      ref={node}
      tabIndex={-1}
      aria-label={label}
      onKeyDown={({ key }) => key === "Escape" && onNo()}
      className="pl-answer"
    >
      {children}
    </section>
  )
}

/** After a drag: nothing has moved until the yes. */
export function AskMove({
  asked: { task, to },
  now,
  onDone,
}: {
  asked: { task: PlanTask; to: TaskTime }
  now: Date
  onDone: () => void
}) {
  const move = useMove()
  const { run, busy, error } = useOperation(async () => {
    await move(task, to)
    onDone()
  })
  const today = startOfDay(now)
  return (
    <Answer label="نقل المهمة" onNo={onDone}>
      <div>
        <p className="app-strong pl-cut">
          {task.subject}، {taskTitle(task)}
        </p>
        <p>
          من {timeWords(task, today)} إلى {timeWords(to, today)}
        </p>
      </div>
      <Refused error={error} />
      <div className="app-keys">
        <button
          type="button"
          aria-disabled={busy}
          aria-busy={busy}
          onClick={run}
          className="app-key app-key-main"
        >
          انقلها
        </button>
        <button type="button" onClick={onDone} className="app-key">
          أرجعها
        </button>
      </div>
    </Answer>
  )
}

// --- the week of a phone, as one list -----------------------------------------------

export function WeekList({
  plan,
  start,
  now,
  onAdd,
}: {
  plan: StudyPlan
  start: Date
  now: Date
  onAdd: (day?: string) => void
}) {
  const [open, setOpen] = useState<PlanTask>()
  const today = dayKey(now)
  const groups = groupsOf(plan, now)
  const days = DAYS.map((_, index) => addDays(start, index))
  const row = (task: PlanTask) => (
    <Row
      key={task.id}
      {...{ task, now }}
      open={task.id === open?.id}
      onOpen={() => setOpen(task)}
    />
  )
  const fixed = (day: string) =>
    plan.protected
      .filter((one) => one.day === day)
      .map((one) => ({
        at: one.start_minute,
        node: (
          <Link
            key={`${one.day} ${one.start_minute}`}
            to="/arrange"
            data-protected
            className={cn(
              "pl-block pl-block-row",
              !one.subject && "pl-block-plain",
            )}
            style={
              (one.subject
                ? subjectStyle(one.subject)
                : undefined) as React.CSSProperties
            }
          >
            <b>{one.subject ?? one.label}</b>
            <span className="pl-block-end">
              <Icon name="pin" />
              {clock(one.start_minute)}
            </span>
            <span className="pl-block-name">
              {one.subject ? one.label : "وقت محميّ"}
            </span>
          </Link>
        ),
      }))
  /** Tasks and protected times of a day, in the order of the day. */
  const linesOf = (day: string) =>
    [
      ...fixed(day),
      ...plan.tasks
        .filter((task) => task.day === day && task.state !== "missed")
        .map((task) => ({ at: task.start_minute ?? 9999, node: row(task) })),
    ]
      .sort((a, b) => a.at - b.at)
      .map(({ node }) => node)
  const here = days.some((day) => dayKey(day) === today)
  return (
    <div className="pl-agenda">
      {here && (
        <Fold title="مهام اليوم" onAdd={() => onAdd(today)}>
          {linesOf(today)}
          {linesOf(today).length === 0 && <NothingOn />}
        </Fold>
      )}
      {groups.loose.length > 0 && (
        <>
          <h2 className="pl-agenda-day">{NO_TIME}</h2>
          {groups.loose.map(row)}
        </>
      )}
      <Fold
        title={here ? "هذا الأسبوع" : "مهام الأسبوع"}
        onAdd={() => onAdd(here ? undefined : dayKey(start))}
      >
        {days.map((day) => {
          const lines = dayKey(day) === today ? [] : linesOf(dayKey(day))
          return (
            lines.length > 0 && (
              <div key={dayKey(day)} className="contents">
                <h3 className="pl-agenda-day">
                  {DAYS[day.getDay()]} {day.getDate()}
                </h3>
                {lines}
              </div>
            )
          )
        })}
        {groups.week.length === 0 && plan.protected.length === 0 && (
          <p className="app-soft">لا مهام أخرى في هذا الأسبوع.</p>
        )}
      </Fold>
      {open && (
        <TaskSheet
          key={open.id}
          task={open}
          now={now}
          onClose={() => setOpen(undefined)}
        />
      )}
    </div>
  )
}

export const NothingOn = () => (
  <p data-nothing className="app-soft">
    لا مهام في هذا اليوم.
  </p>
)

function Row({
  task,
  now,
  open,
  onOpen,
}: {
  task: PlanTask
  now: Date
  open: boolean
  onOpen: () => void
}) {
  const when = whenOf(task, now, false)
  return (
    <button
      type="button"
      data-task={task.id}
      data-state={task.state}
      aria-expanded={open}
      aria-label={labelOf(task, now, timeWords(task, startOfDay(now)))}
      onClick={onOpen}
      className={cn(
        "pl-block pl-block-row",
        (task.state === "done" || task.state === "missed") && "pl-block-over",
        task.state === "missed" && "pl-block-missed",
        (isNow(task, now) || open) && "pl-block-now",
      )}
      style={subjectStyle(task.subject) as React.CSSProperties}
    >
      <b>{task.subject}</b>
      <span className="pl-block-end">
        {task.state === "done" && task.start_minute !== null ? (
          <>
            <Icon name="tick" />
            {clock(task.start_minute)}
          </>
        ) : task.state === "planned" ? (
          <>
            {task.pinned && <Icon name="pin" />}
            {when}
          </>
        ) : (
          <Standing {...{ task, now }} />
        )}
      </span>
      <span className="pl-block-name">{taskTitle(task)}</span>
    </button>
  )
}

/** Pressed on a phone: open it, or give it another time, without dragging. */
function TaskSheet({
  task,
  now,
  onClose,
}: {
  task: PlanTask
  now: Date
  onClose: () => void
}) {
  const [moving, setMoving] = useState(false)
  const move = useMove()
  const about = [
    timeWords(task, startOfDay(now)),
    lengthOf(task.minutes),
    STATE_WORDS[task.state],
  ]
  return (
    <Answer label="المهمة" onNo={onClose}>
      <div>
        <p className="app-strong pl-cut">
          {task.subject}، {taskTitle(task)}
        </p>
        <p className="app-soft">{about.filter(Boolean).join("، ")}.</p>
      </div>
      {moving ? (
        <Mover
          {...{ task, now }}
          onMove={async (to) => {
            await move(task, to)
            onClose()
          }}
          onCancel={onClose}
        />
      ) : (
        <>
          <div className="app-keys">
            <Link
              to="/task/$taskId"
              params={{ taskId: task.id }}
              className="app-key app-key-main"
            >
              افتح المهمة
            </Link>
            {task.state !== "done" && (
              <button
                type="button"
                onClick={() => setMoving(true)}
                className="app-key"
              >
                غيّر الموعد
              </button>
            )}
          </div>
          <button type="button" onClick={onClose} className="app-quiet">
            إغلاق
          </button>
        </>
      )}
    </Answer>
  )
}
