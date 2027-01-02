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
import { useId, useState } from "react"
import { z } from "zod"

import { Icon } from "@/components/app/icon"
import { Card, Page, PageTop } from "@/components/app/page"
import { PageFigure, usePagePart } from "@/components/plan/page-figure"
import { LeadCard, NotReadyKey, Plus } from "@/components/plan/parts"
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
    <Page>
      <PageTop back={<BackToPlan />} title="تفاصيل المهمة" />
      <Card>
        <p role="alert">{planErrorMessage(error)}</p>
        <Link to="/today" className="app-quiet">
          افتح خطتي
        </Link>
      </Card>
    </Page>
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
    <Page data-task-page={task.state} className="pl-task">
      <PageTop back={<BackToPlan day={task.day} />} title={title} />
      <section aria-label="المهمة" className="pl-task-head">
        <Head task={task} now={now} name={part.name} />
        <Actions task={task} now={now} />
      </section>
      <Card
        aria-label="من كتابك"
        style={subjectStyle(task.subject) as React.CSSProperties}
      >
        <PageFigure
          part={part}
          subject={task.subject}
          kind={task.book_kind}
          number={task.printed_page_number ?? task.page}
        />
      </Card>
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
    </Page>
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
    <LeadCard
      slim
      subject={task.subject}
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
    >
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
    </LeadCard>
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
    <>
      <div className="pl-task-line">
        {!done && (
          <div className="pl-task-keys">
            <NotReadyKey icon="clock">عندي 10 دقايق</NotReadyKey>
            <button
              type="button"
              aria-expanded={moving}
              onClick={() => setMoving(!moving)}
              className="app-act"
            >
              <Icon name="move" />
              <span>غيّر الموعد</span>
            </button>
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
          </div>
        )}
        {task.reason && <Why reason={task.reason} />}
      </div>
      {moving && !done && (
        <Card className="pl-task-mover">
          <Mover
            {...{ task, now }}
            onMove={async (to) => {
              await move(task, to)
              setMoving(false)
            }}
            onCancel={() => setMoving(false)}
          />
        </Card>
      )}
      <div className="pl-task-line">
        {!done && (
          <>
            <button
              type="button"
              onClick={() => change(() => markPlanTask(task, true), "أنجزتها.")}
              className="app-act"
            >
              <Icon name="tick" />
              <span>أنجزت المهمة</span>
            </button>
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
        <button type="button" onClick={remove} className="app-act">
          <Icon name="remove" />
          <span>احذف المهمة</span>
        </button>
        {task.done_by === "evidence" && (
          <p className="app-soft">سلّمت امتحان هذا الدرس.</p>
        )}
      </div>
      <Refused error={work.error ?? notRemoved} />
    </>
  )
}

/** The planner's own rule, opened when it is asked for. */
function Why({ reason }: { reason: keyof typeof WHY }) {
  const id = useId()
  const [open, setOpen] = useState(false)
  return (
    <>
      <h2>
        <button
          type="button"
          aria-expanded={open}
          aria-controls={id}
          onClick={() => setOpen(!open)}
          className="app-act"
        >
          <Icon name={open ? "up" : "down"} />
          <span>لماذا هذه المهمة؟</span>
          <Plus />
        </button>
      </h2>
      <p id={id} hidden={!open} className="pl-task-why">
        {WHY[reason]}
      </p>
    </>
  )
}
