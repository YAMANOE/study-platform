import {
  useQuery,
  useQueryClient,
  useSuspenseQuery,
} from "@tanstack/react-query"
import { useEffect, useId, useRef, useState } from "react"

import { Icon } from "@/components/app/icon"
import { Select } from "@/components/plan/select"
import {
  LengthPick,
  problemOf,
  TimePick,
  useTaken,
} from "@/components/plan/time-pick"
import { Refused } from "@/components/plan/told"
import {
  addPlanTask,
  changePlanTask,
  type PlanTask,
  removePlanTask,
  type TaskTime,
  undoPlanTask,
} from "@/lib/api"
import {
  BOOK_KIND,
  booksQuery,
  lessonsQuery,
  lessonTitle,
  nameOf,
  spoken,
  subjectsOf,
} from "@/lib/library"
import {
  firstFree,
  planChanged,
  startOfDay,
  tell,
  timeWords,
} from "@/lib/planner"
import { lessonWorkQuery } from "@/lib/practice"
import { meQuery } from "@/lib/student"
import { useOperation } from "@/lib/use-operation"
import { useOperationId } from "@/lib/use-operation-id"

/**
 * «أضف مهمة بيدك», and changing what a task is about: a sheet at the foot of a
 * phone, a panel at the side of a wide screen.
 */
export function TaskForm({
  task,
  day,
  now,
  onClose,
}: {
  /** The one to change. Its time has its own place, «غيّر الموعد». */
  task?: PlanTask
  /** The day it was asked for from, or none for one without a time. */
  day?: string
  now: Date
  onClose: () => void
}) {
  const dialog = useRef<HTMLDialogElement>(null)
  const id = useId()
  const queryClient = useQueryClient()
  const operationId = useOperationId()
  const { data: me } = useQuery(meQuery)
  const { data: books } = useSuspenseQuery(booksQuery)
  const own = subjectsOf(books, me?.grade ?? 0).flatMap(({ books }) => books)
  const [bookId, setBookId] = useState(task?.book_id ?? own[0]?.id ?? "")
  const { data: lessons } = useQuery({
    ...lessonsQuery(bookId),
    enabled: bookId !== "",
  })
  const [first, setFirst] = useState<number | undefined>(
    task?.lesson?.first_page,
  )
  const lesson =
    lessons?.find(({ first_page }) => first_page === first) ?? lessons?.[0]
  const [activityId, setActivityId] = useState(task?.activity_id ?? "")
  const { data: work } = useQuery({
    ...lessonWorkQuery(bookId, lesson?.first_page ?? 0),
    enabled: !!lesson,
    retry: false,
  })
  const [minutes, setMinutes] = useState(task?.minutes ?? 45)
  const { taken, plan } = useTaken(now)
  const [picked, setPicked] = useState<TaskTime>()
  const time: TaskTime = task
    ? { day: task.day, start_minute: task.start_minute }
    : (picked ??
      (day
        ? { day, start_minute: firstFree(taken, day, minutes, now) }
        : { day: null, start_minute: null }))
  const problem =
    task && minutes === task.minutes
      ? undefined
      : problemOf(taken, time, minutes, now, task?.id)
  const today = startOfDay(now)

  // What the day would come to, against the limit the student set (D143).
  const limit = plan?.daily_limit_minutes
  const total =
    minutes +
    (plan?.tasks ?? [])
      .filter((one) => one.day === time.day && one.id !== task?.id)
      .reduce((sum, one) => sum + one.minutes, 0)
  const over = time.day !== null && !!limit && total > limit

  const { run, busy, error } = useOperation(async () => {
    if (!lesson) return
    const place = {
      book_id: bookId,
      ...(activityId
        ? { activity_id: activityId }
        : { first_page: lesson.first_page }),
    }
    if (task) {
      const changed = await changePlanTask(task, { place, minutes })
      tell("تغيّرت المهمة.", () => undoPlanTask(changed))
    } else {
      const asked = { place, minutes, ...time }
      const added = await addPlanTask(asked, operationId(asked))
      tell(`أُضيفت المهمة: ${timeWords(time, today)}.`, () =>
        removePlanTask(added),
      )
    }
    await planChanged(queryClient)
    onClose()
  })

  useEffect(() => {
    const node = dialog.current
    const root = document.documentElement
    node?.showModal()
    root.style.overflow = "hidden"
    return () => {
      node?.close()
      root.style.overflow = ""
    }
  }, [])

  const title = task ? "عدّل المهمة" : "أضف مهمة بيدك"
  const stopped = !lesson || !!problem || busy
  return (
    <dialog
      ref={dialog}
      data-task-form
      aria-labelledby={id}
      onCancel={(event) => {
        event.preventDefault()
        onClose()
      }}
      onPointerDown={({ target }) => {
        // Beside the sheet is the screen it was opened from.
        if (target === dialog.current) onClose()
      }}
      className="pl-form"
    >
      <form
        onSubmit={(event) => {
          event.preventDefault()
          if (!stopped) run()
        }}
      >
        <header>
          <h2 id={id} tabIndex={-1} className="pl-t20">
            {title}
          </h2>
          <button
            type="button"
            aria-label="إغلاق"
            onClick={onClose}
            className="app-square"
          >
            <Icon name="close" size={24} />
          </button>
        </header>
        <div className="pl-fields">
          {own.length === 0 ? (
            <p>كتب صفك ليست هنا بعد، فلا يوجد ما تفتحه المهمة.</p>
          ) : (
            <>
              <Field name="الكتاب">
                <Select
                  label="الكتاب"
                  value={bookId}
                  options={own.map(({ id, title, kind, semester }) => [
                    id,
                    `${title}، ${BOOK_KIND[kind]}${semester === 2 ? "، الفصل الثاني" : ""}`,
                  ])}
                  onChange={(next) => {
                    setBookId(next)
                    setFirst(undefined)
                    setActivityId("")
                  }}
                />
              </Field>
              <Field name="الدرس">
                <Select
                  label="الدرس"
                  value={String(lesson?.first_page ?? "")}
                  options={(lessons ?? []).map((one) => [
                    String(one.first_page),
                    [
                      one.unit_number && `الوحدة ${one.unit_number}`,
                      spoken(lessonTitle(one)),
                    ]
                      .filter(Boolean)
                      .join("، "),
                  ])}
                  onChange={(next) => {
                    setFirst(Number(next))
                    setActivityId("")
                  }}
                />
              </Field>
              <Field name="المثال أو السؤال">
                <Select
                  label="المثال أو السؤال"
                  value={activityId}
                  all="الدرس كله"
                  options={(work ?? []).map((one) => [
                    one.activity_id,
                    `${spoken(nameOf(one.kind, one.label, one.number))}`,
                  ])}
                  onChange={setActivityId}
                />
              </Field>
              <Field name="المدة">
                <LengthPick minutes={minutes} onChange={setMinutes} />
              </Field>
              {!task && (
                <Field name="الموعد">
                  <TimePick
                    value={time}
                    onChange={setPicked}
                    {...{ minutes, taken, now }}
                  />
                </Field>
              )}
            </>
          )}
        </div>
        {own.length > 0 && (
          <footer>
            <Refused error={error} />
            <p aria-live="polite" className={problem ? "app-no" : undefined}>
              {problem ?? timeWords(time, today)}
              {!problem && over && (
                <span className="app-no block">
                  يصير مجموع يومك {total} دقيقة، وحدّك {limit}.
                </span>
              )}
            </p>
            <button
              type="submit"
              aria-disabled={stopped}
              className="app-key app-key-main app-key-low"
            >
              {task ? "احفظ التعديل" : "أضف المهمة"}
            </button>
          </footer>
        )}
      </form>
    </dialog>
  )
}

function Field({
  name,
  children,
}: {
  name: string
  children: React.ReactNode
}) {
  return (
    <div className="pl-field">
      <p className="app-strong">{name}</p>
      {children}
    </div>
  )
}
