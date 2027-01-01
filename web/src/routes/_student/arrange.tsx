import {
  keepPreviousData,
  type QueryClient,
  queryOptions,
  useQueries,
  useQuery,
  useQueryClient,
  useSuspenseQuery,
} from "@tanstack/react-query"
import { createFileRoute, Link, useNavigate } from "@tanstack/react-router"
import { useEffect, useId, useState } from "react"

import { Icon } from "@/components/app/icon"
import { Card, Page, PageTop } from "@/components/app/page"
import { LockNote } from "@/components/locked"
import { Plus } from "@/components/plan/parts"
import { Select } from "@/components/plan/select"
import { Stepper } from "@/components/plan/time-pick"
import { Refused, Told } from "@/components/plan/told"
import {
  ApiError,
  applyPlan,
  type PlanPreview,
  type PlanSettings,
  type PlanSetup,
  previewPlan,
  putPlanSettings,
  undoPlan,
} from "@/lib/api"
import { DAYS, dayKey, dayOf, monthName } from "@/lib/dates"
import { lessonTitle, spoken, subjectStyle } from "@/lib/library"
import { lockOf } from "@/lib/plan"
import {
  clock,
  lengthOf,
  lessonsCount,
  planChanged,
  sessionsCount,
  setupQuery,
  taskPlace,
  tasksCount,
  taskTitle,
  tell,
} from "@/lib/planner"
import { useOperation } from "@/lib/use-operation"
import { useOperationId } from "@/lib/use-operation-id"
import { usePageTitle } from "@/lib/use-page-title"

/**
 * «أنشئ خطتي»: the student's times and subjects at one side, and the plan they
 * give at the other. Nothing is saved before «اعتمد الخطة» (D144).
 */
export const Route = createFileRoute("/_student/arrange")({
  // It holds a student's own hours: nothing of it waits for whoever comes next (D157).
  gcTime: 0,
  loader: ({ context: { queryClient } }) =>
    // `undefined` for one who may not: the page says why.
    queryClient.fetchQuery(setupQuery).catch((error: unknown) => {
      if (lockOf(error)) return undefined
      throw error
    }),
  component: Arrange,
})

const PREVIEW = "plan-preview"

const previewQuery = (settings: PlanSettings) =>
  queryOptions({
    queryKey: [PREVIEW, settings],
    queryFn: ({ signal }) => previewPlan(settings, signal),
    retry: false,
    staleTime: 0,
  })

const forgetPreviews = (queryClient: QueryClient) =>
  queryClient.invalidateQueries({ queryKey: [PREVIEW] })

function Arrange() {
  const setup = Route.useLoaderData()
  usePageTitle("أنشئ خطتي")
  return (
    <Page>
      {setup ? <Times key={setup.version} /> : <Closed />}
      <Told />
    </Page>
  )
}

const TOP = {
  back: (
    <Link to="/today" aria-label="ارجع إلى خطتي" className="app-square">
      <Icon name="back" size={24} />
    </Link>
  ),
  title: "أنشئ خطتي",
}

function Closed() {
  const { error } = useQuery({ ...setupQuery, retry: false })
  const lock = lockOf(error)
  return (
    <>
      <PageTop {...TOP} />
      {lock && (
        <div className="pg-notes">
          <LockNote lock={lock} />
        </div>
      )}
    </>
  )
}

type Window = PlanSettings["free"][number]
type Kept = PlanSettings["protected"][number]

/** What is wrong with the times, before the server is asked. */
function wrongWith({ free, protected: kept }: PlanSettings) {
  const backwards = [...free, ...kept].some(
    ({ start_minute, end_minute }) => end_minute <= start_minute,
  )
  if (backwards) return "وقت ينتهي قبل أن يبدأ. صحّحه أولًا."
  const over = free.some((one, index) =>
    free.some(
      (other, at) =>
        at > index &&
        other.weekday === one.weekday &&
        other.start_minute < one.end_minute &&
        one.start_minute < other.end_minute,
    ),
  )
  if (over) return "وقتان في اليوم نفسه يتداخلان. صحّحهما أولًا."
  if (kept.some(({ label }) => !label.trim())) return "اكتب اسمًا لكل وقت محميّ."
  return undefined
}

/** The last value that stood still for a moment: typing asks nothing yet. */
function useSettled<T>(value: T, ms = 350) {
  const [settled, setSettled] = useState(value)
  useEffect(() => {
    const timer = setTimeout(() => setSettled(value), ms)
    return () => clearTimeout(timer)
  }, [value, ms])
  return settled
}

function Times() {
  const { data: setup } = useSuspenseQuery(setupQuery)
  const queryClient = useQueryClient()
  const navigate = useNavigate()
  const operationId = useOperationId()
  const [settings, setSettings] = useState(setup.settings)
  const change = (part: Partial<PlanSettings>) =>
    setSettings((now) => ({ ...now, ...part }))
  const wrong = wrongWith(settings)
  const settled = useSettled(settings)
  const empty = settings.free.length === 0
  const {
    data: preview,
    error,
    isPlaceholderData,
    isFetching,
    refetch,
  } = useQuery({
    ...previewQuery(settled),
    // Asked without hours too: it is how a plan that has no planner is known.
    enabled: !wrongWith(settled),
    placeholderData: keepPreviousData,
  })
  const lock = lockOf(error)
  const waits =
    settled !== settings || isPlaceholderData || (isFetching && !preview)
  const asked = { version: setup.version, settings }

  const apply = useOperation(async () => {
    if (!preview) return
    const sent = { ...asked, fingerprint: preview.fingerprint }
    try {
      const { added } = await applyPlan(sent, operationId(sent))
      const undo = crypto.randomUUID()
      tell(`اعتُمدت الخطة: ${tasksCount(added)}.`, () => undoPlan(undo))
    } catch (failure) {
      if (failure instanceof ApiError && failure.code === "plan_preview_stale")
        await refetch()
      throw failure
    }
    await finish("/week")
  })
  const save = useOperation(async () => {
    await putPlanSettings(asked, operationId(asked))
    tell("حُفظت أوقاتك.")
    await finish("/today")
  })
  const finish = async (to: "/today" | "/week") => {
    await planChanged(queryClient)
    forgetPreviews(queryClient)
    await navigate({ to })
  }

  const none = !preview || preview.sessions.length === 0
  const stopped = !!wrong || waits || none || apply.busy
  const savable = !wrong && !save.busy
  return (
    <>
      <section aria-label="الخطة" className="pl-make">
        {lock ? (
          <>
            <PageTop
              {...TOP}
              lead="رتّب أوقاتك"
              facts={[
                "أسبوعك بيدك",
                "احفظ أوقاتك المحميّة وامتحاناتك، وأضف مهامك بيدك.",
              ]}
            >
              <SaveKey main ready={savable} onPress={save.run} />
            </PageTop>
            <div className="pg-notes">
              <LockNote lock={lock} />
            </div>
          </>
        ) : (
          <>
            <PageTop
              {...TOP}
              {...summaryOf({
                preview,
                empty,
                wrong,
                limit: settings.daily_limit_minutes,
              })}
            >
              <button
                type="button"
                aria-disabled={stopped}
                onClick={() => !stopped && apply.run()}
                className="app-key app-key-main"
              >
                اعتمد الخطة
              </button>
            </PageTop>
            <div className="pg-slim">
              <p>لا يتغيّر شيء في خطتك قبل أن تعتمد.</p>
              <SaveKey ready={savable} onPress={save.run} />
            </div>
          </>
        )}
        <Refused
          error={apply.error ?? save.error ?? (lock ? undefined : error)}
        />
        {!lock && preview && !none && <Outlook preview={preview} />}
      </section>
      <Card aria-label="أوقاتك وموادك" className="pl-setup">
        {!lock && <Free settings={settings} onChange={change} />}
        {!lock && <Limits settings={settings} onChange={change} />}
        {!lock && (
          <Subjects setup={setup} settings={settings} onChange={change} />
        )}
        <Protected setup={setup} settings={settings} onChange={change} />
        <Exams setup={setup} settings={settings} onChange={change} />
        {!lock && !empty && !wrong && (
          <Compare settings={settled} onChange={change} />
        )}
        {preview && !none && !lock && <Sessions preview={preview} />}
      </Card>
    </>
  )
}

function SaveKey({
  main,
  ready,
  onPress,
}: {
  main?: boolean
  ready: boolean
  onPress: () => void
}) {
  return (
    <button
      type="button"
      aria-disabled={!ready}
      onClick={() => ready && onPress()}
      className={main ? "app-key app-key-main" : "app-quiet"}
    >
      {main ? "احفظ أوقاتي" : "احفظ أوقاتي فقط"}
    </button>
  )
}

const dayName = (day: string) => {
  const at = dayOf(day) as Date
  return `${DAYS[at.getDay()]} ${at.getDate()} ${monthName(at)}`
}

/** The line under the name: what the plan comes to, or what it still needs. */
function summaryOf({
  preview,
  empty,
  wrong,
  limit,
}: {
  preview?: PlanPreview
  empty: boolean
  wrong?: string
  limit: number
}) {
  const count = preview?.sessions.length ?? 0
  if (wrong) return { lead: "راجع أوقاتك", facts: ["معاينة", wrong] }
  if (empty)
    return {
      lead: "متى تدرس؟",
      facts: [
        "معاينة",
        "حدّد وقت تفرّغك في يوم واحد على الأقل. الباقي لا نفترضه.",
      ],
    }
  if (count === 0)
    return {
      lead: "لا جلسة بعد",
      facts: ["معاينة", "لا يتّسع هذا الوقت لجلسة. زد وقت تفرّغك أو حدّك اليومي."],
    }
  return {
    lead: sessionsCount(count),
    facts: [
      "معاينة",
      `حتى ${dayName(preview?.last_day ?? "")}`,
      `${lengthOf(limit)} في اليوم على الأكثر`,
    ],
  }
}

/** What the plan reaches, subject by subject, and what it does not. */
function Outlook({ preview }: { preview: PlanPreview }) {
  return (
    <Card data-outlook className="pl-outlook">
      {preview.subjects.map((one) => (
        <div key={one.subject}>
          <p className="app-strong">
            {one.subject}
            <i
              aria-hidden="true"
              className="app-dot"
              style={{
                background: subjectStyle(one.subject)["--subject-edge"],
              }}
            />
          </p>
          <p>
            {one.lessons_finished > 0
              ? `تنهي ${lessonsCount(one.lessons_finished)}.`
              : "لا ينتهي درس في هذه الأيام."}
          </p>
          {one.lessons_after > 0 && (
            <p className="app-soft">
              يبقى بعدها {lessonsCount(one.lessons_after)}
              {one.finished_on && `، وتنتهي ${dayName(one.finished_on)}`}.
            </p>
          )}
          {one.lessons_after_exam > 0 && one.exam_on && (
            <p className="app-no">
              لا يتّسع الوقت قبل الامتحان لـ
              {lessonsCount(one.lessons_after_exam)}.
            </p>
          )}
        </div>
      ))}
      {(preview.replaced > 0 || preview.kept > 0) && (
        <p className="app-t14 app-soft">
          {[
            preview.replaced > 0 &&
              `تحلّ محلّ ${tasksCount(preview.replaced)} من خطتك السابقة.`,
            preview.kept > 0 &&
              `تبقى ${tasksCount(preview.kept)} كما هي: ما أضفته أو ثبّته أو بدأته.`,
          ]
            .filter(Boolean)
            .join(" ")}
        </p>
      )}
    </Card>
  )
}

// --- the student's times ------------------------------------------------------------

type Part = {
  settings: PlanSettings
  onChange: (part: Partial<PlanSettings>) => void
}

function Section({
  title,
  about,
  plus,
  children,
}: {
  title: string
  about?: string
  plus?: boolean
  children: React.ReactNode
}) {
  const id = useId()
  return (
    <section aria-labelledby={id} className="pl-setup-part">
      <h2 id={id} className="pl-t20">
        {title} {plus && <Plus />}
      </h2>
      {about && <p className="app-soft">{about}</p>}
      {children}
    </section>
  )
}

const HALF_HOURS = Array.from({ length: 49 }, (_, index) => index * 30)

function Between({
  name,
  one: { start_minute, end_minute },
  onChange,
}: {
  /** Whose time it is, for one who only hears it. */
  name: string
  one: { start_minute: number; end_minute: number }
  onChange: (hours: { start_minute: number; end_minute: number }) => void
}) {
  const pick = (
    label: string,
    value: number,
    minutes: number[],
    put: (minute: number) => void,
  ) => (
    <Select
      label={`${name}، ${label}`}
      value={String(value)}
      options={[...new Set([...minutes, value])]
        .sort((a, b) => a - b)
        .map((minute) => [String(minute), clock(minute)])}
      onChange={(next) => put(Number(next))}
    />
  )
  return (
    <div className="pl-between">
      {pick("من", start_minute, HALF_HOURS.slice(0, -1), (next) =>
        onChange({ start_minute: next, end_minute }),
      )}
      <span>إلى</span>
      {pick("إلى", end_minute, HALF_HOURS.slice(1), (next) =>
        onChange({ start_minute, end_minute: next }),
      )}
    </div>
  )
}

const without = <T,>(all: T[], one: T) => all.filter((other) => other !== one)
const replaced = <T,>(all: T[], one: T, next: T) =>
  all.map((other) => (other === one ? next : other))

function RemoveKey({ name, onPress }: { name: string; onPress: () => void }) {
  return (
    <button
      type="button"
      aria-label={name}
      onClick={onPress}
      className="app-square"
    >
      <Icon name="close" />
    </button>
  )
}

function Free({ settings: { free }, onChange }: Part) {
  // A new day begins with the hours chosen last.
  const [last, setLast] = useState({ start_minute: 960, end_minute: 1140 })
  const put = (next: Window[]) => onChange({ free: next })
  return (
    <Section
      title="متى تكون متفرّغًا للدراسة؟"
      about="الأيام التي لا تحدّد لها وقتًا تبقى فارغة."
    >
      <ul className="pl-rows">
        {DAYS.map((name, weekday) => {
          const own = free.filter((one) => one.weekday === weekday)
          return (
            <li key={name} data-weekday={weekday} className="pl-row-day">
              <span className="app-strong">{name}</span>
              <div>
                {own.map((one) => (
                  <div key={own.indexOf(one)} className="pl-row-hours">
                    <Between
                      name={name}
                      one={one}
                      onChange={(hours) => {
                        setLast(hours)
                        put(replaced(free, one, { ...hours, weekday }))
                      }}
                    />
                    <RemoveKey
                      name={`احذف وقت ${name}`}
                      onPress={() => put(without(free, one))}
                    />
                  </div>
                ))}
                {own.length < 4 && (
                  <button
                    type="button"
                    aria-label={`أضف وقتًا إلى ${name}`}
                    onClick={() => {
                      const end = Math.max(
                        ...own.map((one) => one.end_minute),
                        -1,
                      )
                      const hours =
                        end < 0
                          ? last
                          : {
                              start_minute: Math.min(end + 60, 1380),
                              end_minute: Math.min(end + 120, 1440),
                            }
                      put([...free, { ...hours, weekday }])
                    }}
                    className="app-quiet"
                  >
                    {own.length ? "أضف وقتًا آخر" : "أضف وقتًا"}
                  </button>
                )}
              </div>
            </li>
          )
        })}
      </ul>
    </Section>
  )
}

function Limits({
  settings: { daily_limit_minutes: limit, session_minutes: session },
  onChange,
}: Part) {
  const daily = (next: number) =>
    next >= session && next <= 720
      ? () => onChange({ daily_limit_minutes: next })
      : undefined
  const length = (next: number) =>
    next >= 15 && next <= Math.min(120, limit)
      ? () => onChange({ session_minutes: next })
      : undefined
  return (
    <Section title="كم تدرس في اليوم؟">
      <div className="pl-two-fields">
        <div className="pl-field">
          <p className="app-strong">حدّك اليومي</p>
          <Stepper
            less="حدّ أقل بربع ساعة"
            more="حدّ أكثر بربع ساعة"
            onLess={daily(limit - 15)}
            onMore={daily(limit + 15)}
          >
            <output data-limit>{lengthOf(limit)}</output>
          </Stepper>
        </div>
        <div className="pl-field">
          <p className="app-strong">طول الجلسة</p>
          <Stepper
            less="جلسة أقصر بربع ساعة"
            more="جلسة أطول بربع ساعة"
            onLess={length(session - 15)}
            onMore={length(session + 15)}
          >
            <output data-session>{lengthOf(session)}</output>
          </Stepper>
        </div>
      </div>
      <p className="app-soft">بين كل جلستين استراحة ربع ساعة.</p>
    </Section>
  )
}

function Subjects({
  setup,
  settings: { subjects },
  onChange,
}: Part & { setup: PlanSetup }) {
  const put = (subject: string, part: object) => {
    const now = subjects.find((one) => one.subject === subject) ?? {
      subject,
      included: true,
      book_id: null,
      first_page: null,
    }
    onChange({
      subjects: [
        ...subjects.filter((one) => one.subject !== subject),
        { ...now, ...part },
      ],
    })
  }
  return (
    <Section
      title="من أين تبدأ كل مادة؟"
      about="نرتّب الدروس كما هي في كتابك. اختر الدرس الذي تريد أن تبدأ منه."
    >
      {setup.subjects.length === 0 && (
        <p>كتب صفك ليست هنا بعد، فلا يوجد ما نرتّبه.</p>
      )}
      <ul className="pl-rows">
        {setup.subjects.map(({ subject, lessons, begins_at }) => {
          const choice = subjects.find((one) => one.subject === subject)
          const included = choice?.included ?? true
          const at = choice?.book_id
            ? lessons.findIndex(
                (one) =>
                  one.book_id === choice.book_id &&
                  one.first_page === choice.first_page,
              )
            : begins_at
          return (
            <li key={subject} className="pl-row-subject">
              <label className="pl-check">
                <input
                  type="checkbox"
                  checked={included}
                  onChange={({ target }) =>
                    put(subject, { included: target.checked })
                  }
                />
                <span className="app-strong">{subject}</span>
              </label>
              {included &&
                (at === null || at < 0 ? (
                  <p className="app-soft">أنهيت دروس هذه المادة هنا.</p>
                ) : (
                  <Select
                    label={`أول درس في ${subject}`}
                    value={String(at)}
                    options={lessons.flatMap((one, index) =>
                      // The workbook follows the same lesson by itself.
                      index > 0 &&
                      index !== at &&
                      lessons[index - 1].book_id !== one.book_id &&
                      lessons[index - 1].lesson_number === one.lesson_number
                        ? []
                        : [
                            [
                              String(index),
                              `${one.unit_number ? `الوحدة ${one.unit_number}، ` : ""}${spoken(lessonTitle(one))}${one.behind ? " (أنهيته)" : ""}`,
                            ] as const,
                          ],
                    )}
                    onChange={(next) => {
                      const { book_id, first_page } = lessons[Number(next)]
                      put(subject, { book_id, first_page })
                    }}
                  />
                ))}
            </li>
          )
        })}
      </ul>
    </Section>
  )
}

function Protected({
  setup,
  settings: { protected: kept },
  onChange,
}: Part & { setup: PlanSetup }) {
  const put = (next: Kept[]) => onChange({ protected: next })
  return (
    <Section
      title="أوقات محميّة"
      about="المدرسة والحصص الخصوصية والرياضة والراحة. لا نضع فوقها أي مهمة."
    >
      <ul className="pl-rows">
        {kept.map((one, index) => (
          <li key={index} data-protected-time className="pl-row-kept">
            <input
              type="text"
              aria-label="اسم الوقت المحميّ"
              placeholder="مثلًا: حصة خصوصية"
              maxLength={60}
              value={one.label}
              onChange={({ target }) =>
                put(replaced(kept, one, { ...one, label: target.value }))
              }
              className="pl-input"
            />
            <Select
              label="المادة"
              all="بلا مادة"
              value={one.subject ?? ""}
              options={setup.subjects.map(({ subject }) => [subject, subject])}
              onChange={(next) =>
                put(replaced(kept, one, { ...one, subject: next || null }))
              }
            />
            {one.weekday === null ? (
              <p>{one.day && dayName(one.day)}</p>
            ) : (
              <Select
                label="يوم الوقت المحميّ"
                value={String(one.weekday)}
                options={DAYS.map((name, day) => [String(day), `كل ${name}`])}
                onChange={(next) =>
                  put(replaced(kept, one, { ...one, weekday: Number(next) }))
                }
              />
            )}
            <div className="pl-row-hours">
              <Between
                name={one.label || "وقت محميّ"}
                one={one}
                onChange={(hours) =>
                  put(replaced(kept, one, { ...one, ...hours }))
                }
              />
              <RemoveKey
                name={`احذف ${one.label || "الوقت المحميّ"}`}
                onPress={() => put(without(kept, one))}
              />
            </div>
          </li>
        ))}
      </ul>
      {kept.length < 40 && (
        <button
          type="button"
          onClick={() =>
            put([
              ...kept,
              {
                label: "",
                subject: null,
                weekday: 0,
                day: null,
                start_minute: 960,
                end_minute: 1020,
              },
            ])
          }
          className="app-quiet"
        >
          أضف وقتًا محميًّا
        </button>
      )}
    </Section>
  )
}

function Exams({
  setup,
  settings: { exams },
  onChange,
}: Part & { setup: PlanSetup }) {
  const today = dayKey(new Date())
  const [first] = setup.subjects
  return (
    <Section
      title="امتحانات قريبة"
      about="المادة التي امتحانها خلال أسبوع تأتي أولًا."
    >
      <ul className="pl-rows">
        {exams.map((one, index) => (
          <li key={index} data-exam-day className="pl-row-exam">
            <Select
              label="مادة الامتحان"
              value={one.subject}
              options={setup.subjects.map(({ subject }) => [subject, subject])}
              onChange={(subject) =>
                onChange({ exams: replaced(exams, one, { ...one, subject }) })
              }
            />
            <input
              type="date"
              aria-label="يوم الامتحان"
              required
              value={one.day}
              onChange={({ target }) =>
                // Half a date is none: the day before stays.
                dayOf(target.value) &&
                onChange({
                  exams: replaced(exams, one, { ...one, day: target.value }),
                })
              }
              className="pl-input"
            />
            <RemoveKey
              name={`احذف امتحان ${one.subject}`}
              onPress={() => onChange({ exams: without(exams, one) })}
            />
          </li>
        ))}
      </ul>
      {first && exams.length < 30 && (
        <button
          type="button"
          onClick={() =>
            onChange({
              exams: [...exams, { subject: first.subject, day: today }],
            })
          }
          className="app-quiet"
        >
          أضف امتحانًا
        </button>
      )}
    </Section>
  )
}

// --- the plan before it is one --------------------------------------------------------

/** «شو بصير لو درست ساعتين باليوم بدل ثلاث؟» (D144) */
function Compare({ settings, onChange }: Part) {
  const now = settings.daily_limit_minutes
  const limits = [now - 60, now, now + 60].filter(
    (limit) => limit >= settings.session_minutes && limit <= 720,
  )
  const answers = useQueries({
    queries: limits.map((limit) => ({
      ...previewQuery({ ...settings, daily_limit_minutes: limit }),
      placeholderData: keepPreviousData,
    })),
  })
  if (!answers.every(({ data }) => data)) return null
  const lastOf = ({ subjects }: PlanPreview) => {
    const days = subjects.map(({ finished_on }) => finished_on)
    return days.includes(null)
      ? "بعد أكثر من سنة"
      : dayName(days.sort().at(-1) as string)
  }
  return (
    <Section
      title="جرّب قبل ما تعتمد"
      about="ماذا يتغيّر لو درست أقل أو أكثر في اليوم؟"
    >
      <ul data-compare className="pl-weigh">
        {limits.map((limit, index) => {
          const preview = answers[index].data as PlanPreview
          const finished = preview.subjects.reduce(
            (sum, one) => sum + one.lessons_finished,
            0,
          )
          return (
            <li key={limit}>
              <button
                type="button"
                aria-pressed={limit === now}
                onClick={() => onChange({ daily_limit_minutes: limit })}
              >
                <b>{lengthOf(limit)} في اليوم</b>
                <span>{sessionsCount(preview.sessions.length)}</span>
                <span>
                  {finished ? `تنهي ${lessonsCount(finished)}` : "لا ينتهي درس"}
                </span>
                {preview.subjects.length > 0 && (
                  <span className="app-soft">آخر درس: {lastOf(preview)}</span>
                )}
              </button>
            </li>
          )
        })}
      </ul>
    </Section>
  )
}

function Sessions({ preview }: { preview: PlanPreview }) {
  const days = [...new Set(preview.sessions.map(({ day }) => day))]
  return (
    <Section title="هذه خطتك إذا اعتمدتها">
      <div data-sessions className="pl-agenda">
        {days.map((day) => (
          <div key={day} className="contents">
            <h3 className="pl-agenda-day">{dayName(day)}</h3>
            {preview.sessions
              .filter((one) => one.day === day)
              .map((one) => (
                <div
                  key={one.start_minute}
                  className="pl-block pl-block-row"
                  style={subjectStyle(one.subject) as React.CSSProperties}
                >
                  <b>{one.subject}</b>
                  <span className="pl-block-end">
                    {clock(one.start_minute)}
                  </span>
                  <span className="pl-block-name">
                    {taskTitle(one)}، {taskPlace(one)}
                  </span>
                </div>
              ))}
          </div>
        ))}
      </div>
    </Section>
  )
}
