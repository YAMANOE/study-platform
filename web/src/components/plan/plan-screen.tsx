import {
  type QueryClient,
  useQuery,
  useQueryClient,
  useSuspenseQuery,
} from "@tanstack/react-query"
import { Link, useNavigate } from "@tanstack/react-router"
import { useState } from "react"

import { Icon } from "@/components/app/icon"
import { Card, Page, PageTop } from "@/components/app/page"
import { useSmall } from "@/components/app/small"
import { LockNote } from "@/components/locked"
import { DayGrid } from "@/components/plan/grid"
import { LeadCard, NotReadyKey, Plus } from "@/components/plan/parts"
import {
  placesIn,
  StartLead,
  StoppedLead,
  StoppedToo,
  usePlaceName,
} from "@/components/plan/stopped"
import { TaskForm } from "@/components/plan/task-form"
import { Refused, Told } from "@/components/plan/told"
import {
  AskMove,
  Fold,
  groupsOf,
  NothingOn,
  TaskLines,
  useDrag,
  WeekGrid,
  WeekList,
} from "@/components/plan/week"
import { RecoveryReminder } from "@/components/recovery"
import {
  type ExamDay,
  type PlanTask,
  type StoredPlace,
  type StudyPlan,
  undoPlan,
} from "@/lib/api"
import {
  addDays,
  DAYS,
  dayKey,
  dayOf,
  longDay,
  monthName,
  weekRange,
  weekStart,
} from "@/lib/dates"
import { booksQuery } from "@/lib/library"
import type { Lock } from "@/lib/plan"
import {
  isNow,
  isWhereStopped,
  leadOf,
  lengthOf,
  nextDaysQuery,
  planChanged,
  startOfDay,
  taskLink,
  taskPlace,
  taskTitle,
  tell,
  timeWords,
  useNow,
  useStart,
  weekQuery,
} from "@/lib/planner"
import { placesQuery } from "@/lib/practice"
import { useOperation } from "@/lib/use-operation"
import { usePageTitle } from "@/lib/use-page-title"
import { cn } from "@/lib/utils"

/** What the screen reads before it is shown, a day or a week of it. */
export async function planLoader(queryClient: QueryClient, day: Date) {
  const [{ plan }] = await Promise.all([
    queryClient.fetchQuery(weekQuery(weekStart(day))),
    queryClient.ensureQueryData(booksQuery),
    // Fetched at every visit: the student has just come from a book.
    queryClient.fetchQuery(placesQuery),
  ])
  // The task of the moment, whichever week is on the screen.
  if (plan) await queryClient.fetchQuery(nextDaysQuery(startOfDay(new Date())))
}

/**
 * «خطتي», a day or a week of it: the student's own tasks, what they stopped in,
 * and making a plan or adding a task by hand (D143, D144). Studying never waits
 * for a plan (D121).
 */
export function PlanScreen({
  day,
  week,
  add,
}: {
  day: Date
  week?: boolean
  /** In the address, so that a phone's back button closes it: a day, or none. */
  add?: string
}) {
  const { data: places } = useSuspenseQuery(placesQuery)
  const { data: books } = useSuspenseQuery(booksQuery)
  const now = useNow()
  const today = startOfDay(now)
  const start = weekStart(day)
  const { data } = useSuspenseQuery(weekQuery(start))
  const { data: next } = useQuery({
    ...nextDaysQuery(today),
    enabled: !!data.plan,
  })
  const small = useSmall()
  const navigate = useNavigate()
  const { plan, lock } = data
  const form = (on?: string) =>
    navigate({
      to: ".",
      search: (now) => ({ ...now, add: on ?? "none" }),
      resetScroll: false,
    })
  const close = () =>
    navigate({
      to: ".",
      search: ({ add: _, ...rest }) => rest,
      replace: true,
      resetScroll: false,
    })
  usePageTitle(week ? "خطتي، الأسبوع" : "خطتي")

  const stopped = placesIn(places, books)
  const shared = {
    now,
    start,
    stopped,
    onAdd: form,
    lead: next?.plan && leadOf(next.plan.tasks, now),
  }
  const at = dayKey(day) === dayKey(today)
  const date = week
    ? small && weekRange(start, false)
    : at
      ? longDay(day)
      : `${day.getDate()} ${monthName(day)}`
  return (
    <Page>
      <PageTop
        title={
          week
            ? small
              ? "الأسبوع"
              : `${monthName(addDays(start, 3))} ${addDays(start, 3).getFullYear()}`
            : at
              ? "اليوم"
              : DAYS[day.getDay()]
        }
        beside={week && !small && <Weeks start={start} />}
        facts={[date]}
        tool={
          <>
            {!week && !small && plan && !plan.empty && <Lighten />}
            <nav aria-label="العرض" className="app-two">
              <Link
                to="/today"
                search={{}}
                activeOptions={{ exact: true, includeSearch: false }}
              >
                يوم
              </Link>
              <Link to="/week" activeOptions={{ includeSearch: false }}>
                أسبوع
              </Link>
            </nav>
          </>
        }
      />
      {!plan || plan.empty ? (
        <EmptyPlan {...shared} {...{ week, lock }} />
      ) : week ? (
        <Week {...shared} plan={plan} />
      ) : (
        <Day key={dayKey(day)} {...shared} plan={plan} day={day} />
      )}
      {add && plan && (
        <TaskForm day={dayOf(add) && add} now={now} onClose={close} />
      )}
      <Told />
    </Page>
  )
}

const Lighten = () => (
  <NotReadyKey icon="clock" plus>
    خفّف يومي
  </NotReadyKey>
)

type Shared = {
  now: Date
  start: Date
  stopped: ReturnType<typeof placesIn>
  onAdd: (day?: string) => void
  /** The task of the moment. */
  lead?: PlanTask
}

// --- the row on top ---------------------------------------------------------------

/** The task of the moment, with the blue key that opens its book. */
function TaskLead({
  task,
  now,
  places,
}: {
  task: PlanTask
  now: Date
  places: StoredPlace[]
}) {
  const begin = useStart()
  const name = usePlaceName({
    book_id: task.book_id,
    page: task.page,
    activity_id: task.activity_id,
  })
  const same = isWhereStopped(task, places)
  const today = task.day === dayKey(now)
  const { state } = task
  return (
    <LeadCard
      state={
        state === "done"
          ? "أنجزتها"
          : state === "missed"
            ? `فات موعدها ${timeWords(task, startOfDay(now))}`
            : isNow(task, now)
              ? "الآن"
              : state === "started"
                ? "بدأتها"
                : timeWords(task, startOfDay(now))
      }
      title={taskTitle(task)}
      about={`${task.subject}، ${lengthOf(task.minutes)}`}
      more={
        same && state !== "done"
          ? "مكانك محفوظ كما تركته."
          : [taskPlace(task), name].filter(Boolean).join("، ")
      }
      subject={task.subject}
    >
      <Link
        {...taskLink(task)}
        onClick={() => begin(task)}
        className="app-key app-key-main"
      >
        {state === "done"
          ? "افتحها للمراجعة"
          : !today || state === "missed"
            ? "ابدأها الآن"
            : same || state === "started"
              ? "كمّل مهمة اليوم"
              : "ابدأ مهمة اليوم"}
      </Link>
      <Link
        to="/task/$taskId"
        params={{ taskId: task.id }}
        className="app-quiet"
      >
        تفاصيل المهمة
      </Link>
    </LeadCard>
  )
}

/**
 * The task that leads, and beside it the book the student stopped in where it
 * is another. The same row over the day and the week, so that going from one to
 * the other moves only the hours.
 */
function LeadRow({ task, now, stopped }: Shared & { task?: PlanTask }) {
  const [first, second] = stopped
  const other = task
    ? stopped.find(({ place }) => !isWhereStopped(task, [place]))
    : second
  return (
    <section aria-label="التالي" className="pl-band">
      {task ? (
        <TaskLead
          task={task}
          now={now}
          places={stopped.map(({ place }) => place)}
        />
      ) : first ? (
        <StoppedLead {...first} />
      ) : (
        <StartLead />
      )}
      {other && <StoppedToo {...other} />}
    </section>
  )
}

/** The plan as a whole: made again, or taken back. */
function Whole({ plan }: { plan: StudyPlan }) {
  const queryClient = useQueryClient()
  const { run, error } = useOperation(async () => {
    await undoPlan(crypto.randomUUID())
    tell("رجعت خطتك كما كانت.")
    await planChanged(queryClient)
  })
  return (
    <>
      <Link to="/arrange" className="app-act">
        <Icon name="tune" />
        <span>جرّب قبل ما تعتمد</span>
        <Plus />
      </Link>
      {plan.last_plan && (
        <button type="button" onClick={run} className="app-act">
          <Icon name="undo" />
          <span>تراجع عن آخر خطة</span>
        </button>
      )}
      <Refused error={error} />
    </>
  )
}

function Exams({ exams, day }: { exams: ExamDay[]; day?: string }) {
  const own = exams.filter((one) => !day || one.day === day)
  if (own.length === 0) return null
  return (
    <p data-exams className="pl-exams">
      <Icon name="exam" />
      {own
        .map(
          (one) =>
            `امتحان ${one.subject}${day ? "" : `، ${longDay(dayOf(one.day) as Date)}`}`,
        )
        .join("، ")}
    </p>
  )
}

// --- the day ----------------------------------------------------------------------

function Day({
  plan,
  day,
  ...shared
}: Shared & { plan: StudyPlan; day: Date }) {
  const { now, start, lead, onAdd } = shared
  const small = useSmall()
  const key = dayKey(day)
  const own = plan.tasks.filter((task) => task.day === key)
  const [chosen, setChosen] = useState<string>()
  const task =
    own.find(({ id }) => id === chosen) ?? (key === dayKey(now) ? lead : own[0])
  const choose = ({ id }: PlanTask) => {
    setChosen(id)
    // On a phone it may be out of sight, above the hours.
    const calm = matchMedia("(prefers-reduced-motion: reduce)").matches
    if (matchMedia("(max-width: 860px)").matches)
      window.scrollTo({ top: 0, behavior: calm ? "instant" : "smooth" })
  }
  return (
    <>
      <LeadRow {...shared} task={task} />
      <Card aria-label="خطة اليوم" className="pl-hours">
        <Strip start={start} today={now} />
        <Exams exams={plan.exams} day={key} />
        {own.length === 0 && (
          <div className="pl-nothing">
            <NothingOn />
          </div>
        )}
        <DayGrid {...{ plan, day, now }} chosen={task?.id} onChoose={choose} />
      </Card>
      <div className="pg-slim">
        {small && <Lighten />}
        <button
          type="button"
          onClick={() => onAdd(key < dayKey(now) ? undefined : key)}
          className="app-act"
        >
          <Icon name="plus" />
          <span>أضف مهمة بيدك</span>
        </button>
        <Whole plan={plan} />
      </div>
      <Waiting plan={plan} now={now} />
      <RecoveryReminder />
    </>
  )
}

/** What has no time yet, under the hours of the day: it never just disappears. */
function Waiting({ plan, now }: { plan: StudyPlan; now: Date }) {
  const { loose } = groupsOf(plan, now)
  if (loose.length === 0) return null
  return (
    <Card data-waiting>
      <h2>بلا موعد</h2>
      <TaskLines tasks={loose} now={now} />
    </Card>
  )
}

// --- the week ----------------------------------------------------------------------

function Week({ plan, ...shared }: Shared & { plan: StudyPlan }) {
  const { now, start, lead, onAdd } = shared
  const small = useSmall()
  const dragging = useDrag(plan, start, now)
  const { today, loose, week } = groupsOf(plan, now)
  const { drag, asked, setAsked } = dragging
  const here = dayKey(weekStart(now)) === dayKey(start)
  return (
    <>
      <LeadRow {...shared} task={lead} />
      <Card aria-label="أيام الأسبوع" className="pl-hours">
        {small ? (
          <>
            <Weeks start={start} />
            <Exams exams={plan.exams} />
            <WeekList {...{ plan, start, now, onAdd }} />
          </>
        ) : (
          <>
            <div className="pl-wide">
              <Strip start={start} today={now} />
              <WeekGrid {...{ plan, start, now, dragging }} />
            </div>
            <Exams exams={plan.exams} />
            <p className="app-soft mt-3">
              اسحب أي مهمة إلى يوم أو ساعة أخرى. اضغطها لتفتحها.
            </p>
            {asked && (
              <AskMove {...{ asked, now }} onDone={() => setAsked(undefined)} />
            )}
          </>
        )}
      </Card>
      <div className="pl-lists">
        {!small && here && (
          <Card>
            <Fold title="مهام اليوم" onAdd={() => onAdd(dayKey(now))}>
              {today.length ? (
                <TaskLines tasks={today} now={now} drag={drag} />
              ) : (
                <NothingOn />
              )}
            </Fold>
          </Card>
        )}
        <div className="pl-beside">
          {!small && loose.length > 0 && (
            <Card data-waiting>
              <h2>بلا موعد</h2>
              <TaskLines tasks={loose} now={now} drag={drag} />
            </Card>
          )}
          <Card className="pl-more">
            <Lighten />
            <Whole plan={plan} />
          </Card>
        </div>
        {!small && (
          <Card>
            <Fold
              title={here ? "هذا الأسبوع" : "مهام الأسبوع"}
              start={false}
              onAdd={() =>
                onAdd(
                  here || dayKey(start) < dayKey(now)
                    ? undefined
                    : dayKey(start),
                )
              }
            >
              {week.length ? (
                <TaskLines tasks={week} now={now} day drag={drag} />
              ) : (
                <p className="app-soft">لا مهام أخرى في هذا الأسبوع.</p>
              )}
            </Fold>
          </Card>
        )}
      </div>
      <RecoveryReminder />
    </>
  )
}

// --- no plan ------------------------------------------------------------------------

function EmptyPlan({
  week,
  lock,
  ...shared
}: Shared & { week?: boolean; lock?: Lock }) {
  const { start, now, stopped, onAdd } = shared
  const small = useSmall()
  return (
    <>
      <LeadRow {...shared} />
      <Card
        aria-label={week ? "أيام الأسبوع" : "خطة اليوم"}
        className="pl-hours"
      >
        {week && small && <Weeks start={start} />}
        <Strip start={start} today={now} />
        <div data-no-plan className="pl-none">
          <h2 className="pl-t20">لا خطة بعد، وكتبك مفتوحة.</h2>
          <p>ادرس وتدرّب كما تريد. الخطة ترتّب وقتك فقط.</p>
          {lock ? (
            <div className="mt-6 w-full">
              <LockNote lock={lock} />
            </div>
          ) : (
            <div className="app-keys mt-6">
              <Link to="/arrange" className="app-key">
                أنشئ خطتي
              </Link>
              <button
                type="button"
                onClick={() => onAdd(dayKey(now))}
                className="app-key"
              >
                أضف مهمة بيدك
              </button>
            </div>
          )}
          {/* Without a place, the blue key already leads there. */}
          {stopped.length > 0 && (
            <Link to="/subjects" className="app-quiet">
              افتح موادي
            </Link>
          )}
        </div>
      </Card>
      <RecoveryReminder />
    </>
  )
}

// --- the days -----------------------------------------------------------------------

/** Seven equal days. A day pressed is the day on the screen. */
function Strip({ start, today }: { start: Date; today: Date }) {
  return (
    <nav aria-label="أيام الأسبوع" className="pl-strip">
      {DAYS.map((name, index) => {
        const at = addDays(start, index)
        const now = dayKey(at) === dayKey(today)
        return (
          <Link
            key={name}
            to="/today"
            search={now ? {} : { day: dayKey(at) }}
            data-day={dayKey(at)}
            // The router marks the day on the screen, or none in a week.
            activeOptions={{ exact: true }}
            aria-label={`${longDay(at)}${now ? "، اليوم" : ""}`}
            className={cn("pl-day", now && "pl-today")}
          >
            <span>{name}</span>
            <b>{at.getDate()}</b>
          </Link>
        )
      })}
    </nav>
  )
}

function Weeks({ start }: { start: Date }) {
  const to = (days: number) => ({
    to: "/week" as const,
    search: { from: dayKey(addDays(start, days)) },
  })
  return (
    <nav aria-label="التنقّل بين الأسابيع" className="pl-weeks">
      <Link {...to(-7)} aria-label="الأسبوع السابق" className="app-square">
        <Icon name="previous" size={24} />
      </Link>
      <Link to="/week" search={{}} className="pl-this-week">
        اليوم
      </Link>
      <Link {...to(7)} aria-label="الأسبوع التالي" className="app-square">
        <Icon name="next" size={24} />
      </Link>
    </nav>
  )
}
