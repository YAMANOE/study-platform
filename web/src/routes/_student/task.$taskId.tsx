import {
  useQuery,
  useQueryClient,
  useSuspenseQuery,
} from "@tanstack/react-query"
import {
  createFileRoute,
  type ErrorComponentProps,
  Link,
  useCanGoBack,
  useNavigate,
  useRouter,
} from "@tanstack/react-router"
import { useState } from "react"
import { z } from "zod"

import { AppSheet, Lead } from "@/components/app/frame"
import { Icon } from "@/components/app/icon"
import { PageFigure, usePagePart } from "@/components/plan/page-figure"
import { NotReady, Plus, Title } from "@/components/plan/parts"
import { TaskForm } from "@/components/plan/task-form"
import { Mover } from "@/components/plan/time-pick"
import { Refused, Told } from "@/components/plan/told"
import { useMove } from "@/components/plan/week"
import {
  changePlanTask,
  markPlanTask,
  type PlanTask,
  removePlanTask,
  undoPlanTask,
} from "@/lib/api"
import { dayKey } from "@/lib/dates"
import { booksQuery, subjectStyle } from "@/lib/library"
import {
  clock,
  isNow,
  isWhereStopped,
  lengthOf,
  NO_TIME,
  nextDaysQuery,
  planChanged,
  planErrorMessage,
  startOfDay,
  taskLink,
  taskPlace,
  taskQuery,
  taskTitle,
  tell,
  timeWords,
  useNow,
  useStart,
} from "@/lib/planner"
import { placesQuery } from "@/lib/practice"
import { useOperation } from "@/lib/use-operation"
import { usePageTitle } from "@/lib/use-page-title"

/** «تفاصيل المهمة»: one task on the real page of its book (D55, D255). */
export const Route = createFileRoute("/_student/task/$taskId")({
  validateSearch: z.object({
    edit: z.boolean().optional().catch(undefined),
  }),
  loader: ({ context: { queryClient }, params: { taskId } }) =>
    Promise.all([
      queryClient.fetchQuery(taskQuery(taskId)),
      queryClient.ensureQueryData(booksQuery),
      queryClient.ensureQueryData(placesQuery),
      queryClient.prefetchQuery(nextDaysQuery(startOfDay(new Date()))),
    ]),
  component: TaskPage,
  errorComponent: Gone,
})

function BackToPlan({ day }: { day?: string | null }) {
  const router = useRouter()
  const back = useCanGoBack()
  return (
    <Link
      to="/today"
      search={day && day !== dayKey(new Date()) ? { day } : {}}
      aria-label="ارجع إلى خطتي"
      onClick={(event) => {
        // To the day or the week it was opened from.
        if (!back) return
        event.preventDefault()
        router.history.back()
      }}
      className="app-square"
    >
      <Icon name="back" size={24} />
    </Link>
  )
}

function Gone({ error }: ErrorComponentProps) {
  usePageTitle("تفاصيل المهمة")
  return (
    <>
      <Title back={<BackToPlan />}>تفاصيل المهمة</Title>
      <AppSheet className="app-sheet-plain">
        <p role="alert">{planErrorMessage(error)}</p>
        <Link to="/today" className="app-quiet">
          افتح خطتي
        </Link>
      </AppSheet>
    </>
  )
}

const WHY = {
  next_in_book: "هي الدرس التالي في كتابك.",
  exam_near: "امتحان هذه المادة قريب، فجاءت أولًا.",
}

function TaskPage() {
  const { taskId } = Route.useParams()
  const { edit } = Route.useSearch()
  const { data: task } = useSuspenseQuery(taskQuery(taskId))
  const navigate = Route.useNavigate()
  const now = useNow()
  const title = taskTitle(task)
  const part = usePagePart(task.book_id, task.page, task.activity_id)
  usePageTitle(title)
  return (
    <>
      <Title back={<BackToPlan day={task.day} />}>{title}</Title>
      <AppSheet
        data-task-page={task.state}
        style={subjectStyle(task.subject) as React.CSSProperties}
      >
        <section aria-label="المهمة" className="app-panel">
          <Head task={task} now={now} name={part.name} />
          <Actions task={task} now={now} />
          {task.reason && (
            <div className="app-part pl-reason">
              <h2>
                لماذا هذه المهمة؟ <Plus />
              </h2>
              <p>{WHY[task.reason]}</p>
            </div>
          )}
        </section>
        <section aria-label="من كتابك" className="app-canvas">
          <PageFigure
            part={part}
            subject={task.subject}
            kind={task.book_kind}
            number={task.printed_page_number ?? task.page}
          />
        </section>
      </AppSheet>
      {edit && (
        <TaskForm
          task={task}
          now={now}
          onClose={() =>
            navigate({ search: {}, replace: true, resetScroll: false })
          }
        />
      )}
      <Told />
    </>
  )
}

function Head({
  task,
  now,
  name,
}: {
  task: PlanTask
  now: Date
  name?: string
}) {
  const begin = useStart()
  const { data: places } = useQuery(placesQuery)
  const today = startOfDay(now)
  const { state, start_minute, minutes, moved_from } = task
  const missed = state === "missed"
  const same = isWhereStopped(task, places ?? [])
  const going = state === "started" || (same && state === "planned")
  const until =
    start_minute === null ? "" : `حتى ${clock(start_minute + minutes)}، `
  return (
    <>
      <Lead
        state={
          state === "done"
            ? "أنجزتها"
            : missed
              ? `فات موعدها ${timeWords(task, today)}`
              : state === "started"
                ? "بدأتها"
                : moved_from
                  ? `نُقلت من ${timeWords(moved_from, today)}`
                  : task.day === null
                    ? "محفوظة في خطتك"
                    : isNow(task, now)
                      ? "الآن"
                      : "في موعدها"
        }
        title={missed ? NO_TIME : timeWords(task, today)}
        about={
          missed
            ? "محفوظة حتى تختار لها وقتًا."
            : task.day === null
              ? "تبقى ظاهرة في خطتك."
              : same && state !== "done"
                ? "مكانك محفوظ كما تركته."
                : `${until}${lengthOf(minutes)}`
        }
        more={[task.subject, taskPlace(task), name].filter(Boolean).join("، ")}
      />
      <Link
        {...taskLink(task)}
        onClick={() => begin(task)}
        className="app-key app-key-main"
      >
        {state === "done"
          ? "افتحها للمراجعة"
          : task.day !== dayKey(now) || missed
            ? "ابدأها الآن"
            : going
              ? "كمّل مهمة اليوم"
              : "ابدأ مهمة اليوم"}
      </Link>
    </>
  )
}

function Actions({ task, now }: { task: PlanTask; now: Date }) {
  const [moving, setMoving] = useState(false)
  const queryClient = useQueryClient()
  const navigate = useNavigate()
  const move = useMove()
  const [work, setWork] = useState<{ error?: unknown; busy?: boolean }>({})
  /** One change at a time. What it says comes with its way back. */
  const change = async (ask: () => Promise<PlanTask>, words: string) => {
    if (work.busy) return
    setWork({ busy: true })
    try {
      const changed = await ask()
      queryClient.setQueryData(taskQuery(task.id).queryKey, changed)
      tell(words, () => undoPlanTask(changed))
      setWork({})
    } catch (error) {
      setWork({ error })
    }
    await planChanged(queryClient)
  }
  const { run: remove, error: notRemoved } = useOperation(async () => {
    const removed = await removePlanTask(task)
    tell("حُذفت المهمة.", () => undoPlanTask(removed))
    await navigate({ to: "/today", replace: true })
    await planChanged(queryClient)
  })
  const done = task.state === "done"
  return (
    <div className="app-part pl-actions">
      {!done && (
        <button
          type="button"
          onClick={() => change(() => markPlanTask(task, true), "أنجزتها.")}
          className="app-act"
        >
          <Icon name="tick" />
          <span>أنجزت المهمة</span>
        </button>
      )}
      {done && task.done_by === "student" && (
        <button
          type="button"
          onClick={() =>
            change(() => markPlanTask(task, false), "رجعت المهمة إلى خطتك.")
          }
          className="app-act"
        >
          <Icon name="back" />
          <span>لم أنجزها بعد</span>
        </button>
      )}
      {task.done_by === "evidence" && (
        <p className="app-soft">سلّمت امتحان هذا الدرس.</p>
      )}
      {!done && (
        <>
          <NotReady icon="clock">عندي 10 دقايق</NotReady>
          <button
            type="button"
            aria-expanded={moving}
            onClick={() => setMoving(!moving)}
            className="app-act"
          >
            <Icon name="move" />
            <span>غيّر الموعد</span>
          </button>
          {moving && (
            <Mover
              {...{ task, now }}
              onMove={async (to) => {
                await move(task, to)
                setMoving(false)
              }}
              onCancel={() => setMoving(false)}
            />
          )}
          {task.start_minute !== null && task.state !== "missed" && (
            <button
              type="button"
              aria-pressed={task.pinned}
              onClick={() =>
                change(
                  () => changePlanTask(task, { pinned: !task.pinned }),
                  task.pinned
                    ? "الموعد مرن من جديد."
                    : "لا يتغيّر الموعد إلا إذا غيّرته أنت.",
                )
              }
              className="app-act"
            >
              <Icon name="pin" />
              <span>{task.pinned ? "الموعد مثبّت" : "ثبّت الموعد"}</span>
            </button>
          )}
          <Link
            to="/task/$taskId"
            params={{ taskId: task.id }}
            search={{ edit: true }}
            className="app-act"
          >
            <Icon name="pen" />
            <span>عدّل المهمة</span>
          </Link>
        </>
      )}
      <button type="button" onClick={remove} className="app-act">
        <Icon name="remove" />
        <span>احذف المهمة</span>
      </button>
      <Refused error={work.error ?? notRemoved} />
    </div>
  )
}
