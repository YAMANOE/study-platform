import { useSuspenseQuery } from "@tanstack/react-query"
import { createFileRoute, Link } from "@tanstack/react-router"
import { useId } from "react"
import { z } from "zod"

import { AppSheet, Lead } from "@/components/app/frame"
import { ExamText } from "@/components/exam/question"
import { Mark, Plus, Title } from "@/components/plan/parts"
import { Select } from "@/components/plan/select"
import { Back, ProgressRefused } from "@/components/progress/refused"
import { Restore } from "@/components/progress/restore"
import type { Mistake, MistakeFilter, MistakeList } from "@/lib/api"
import { shortDay } from "@/lib/dates"
import { lessonTitle, spoken, subjectStyle } from "@/lib/library"
import {
  mistakesQuery,
  mistakesText,
  timesText,
  unitTitle,
} from "@/lib/progress"
import { usePageTitle } from "@/lib/use-page-title"
import { cn } from "@/lib/utils"

/** What is filtered stands in the address, so that «رجوع» finds it again. */
const filterSchema = z.object({
  state: z.enum(["active", "reviewed"]).optional().catch(undefined),
  subject: z.string().optional().catch(undefined),
  unit: z.coerce.string().optional().catch(undefined),
  book: z.string().optional().catch(undefined),
  first_page: z.number().int().positive().optional().catch(undefined),
})

const ACTIVE = { state: "active" } as const

const back = <Back to="/progress" label="تقدّمي" />

/** «دفتر أخطائي» (D141). */
export const Route = createFileRoute("/_student/progress_/mistakes")({
  validateSearch: (search): MistakeFilter => filterSchema.parse(search),
  loaderDeps: ({ search }) => search,
  loader: ({ context: { queryClient }, deps }) =>
    Promise.all([
      queryClient.fetchQuery(mistakesQuery({ ...ACTIVE, ...given(deps) })),
      // What the panel leads to, whatever the filter.
      queryClient.fetchQuery(mistakesQuery(ACTIVE)),
    ]),
  errorComponent: ({ error }) => (
    <ProgressRefused error={error} title="دفتر أخطائي" back={back} />
  ),
  component: MistakesPage,
})

/** Without the keys that hold nothing, which would hide what they are over. */
const given = (filter: MistakeFilter): MistakeFilter =>
  Object.fromEntries(
    Object.entries(filter).filter(([, value]) => value !== undefined),
  )

const cardName = ({ cause, idea, occurrences: [last] }: Mistake) =>
  cause ?? idea ?? `السؤال ${last.question_number}`

function MistakesPage() {
  const filter = Route.useSearch()
  const { data } = useSuspenseQuery(
    mistakesQuery({ ...ACTIVE, ...given(filter) }),
  )
  const { data: active } = useSuspenseQuery(mistakesQuery(ACTIVE))
  usePageTitle("دفتر أخطائي")
  const none = data.active + data.reviewed === 0
  return (
    <>
      <Title
        back={back}
        beside={<Plus />}
        tool={!none && <States filter={filter} />}
      >
        دفتر أخطائي
      </Title>
      <AppSheet>
        <section aria-label="التالي" className="app-panel">
          <Next last={active.mistakes[0]} count={data.active} none={none} />
        </section>
        <section aria-label="البطاقات" className="app-canvas">
          {none ? (
            <div data-nothing-yet className="pl-none">
              <h2 className="pl-t20">لا أخطاء مسجّلة</h2>
              <p className="app-soft">السؤال الذي تركته لا يُحسب خطأ.</p>
              <Link to="/progress" className="app-quiet">
                افتح تقدّمي
              </Link>
            </div>
          ) : (
            <>
              <Filters data={data} filter={filter} />
              <Cards data={data} filter={filter} />
            </>
          )}
        </section>
      </AppSheet>
    </>
  )
}

function Next({
  last,
  count,
  none,
}: {
  last?: Mistake
  count: number
  none: boolean
}) {
  const id = useId()
  if (!last)
    return (
      <>
        <Lead
          state={
            <>
              {none ? "الدفتر يمتلئ وحده" : "راجعت كل ما فيه"} <Plus />
            </>
          }
          title={none ? "لا بطاقات الآن" : "لا شيء للمراجعة"}
          about="الخطأ في امتحان تسلّمه يُحفظ هنا."
          more="لا تحتاج أن تحفظ شيئًا بنفسك."
        />
        <Link to="/subjects" className="app-key app-key-main">
          افتح موادي
        </Link>
      </>
    )
  return (
    <>
      <Lead
        state={
          <>
            للمراجعة <Plus />
          </>
        }
        title={mistakesText(count)}
        about={`الأخير: ${spoken(cardName(last))}`}
        more={`${last.subject}، ${shortDay(last.occurrences[0].submitted_at)}`}
      />
      <Link
        to="/progress/mistakes/$cardId"
        params={{ cardId: last.id }}
        className="app-key app-key-main"
      >
        افتح آخر خطأ
      </Link>
      <div className="app-part">
        <button
          type="button"
          aria-disabled="true"
          aria-describedby={id}
          className="app-key"
        >
          راجع معي
        </button>
        <p id={id} data-not-ready className="app-soft mt-2">
          جولة بأسئلة جديدة. غير جاهزة بعد.
        </p>
      </div>
    </>
  )
}

function States({ filter }: { filter: MistakeFilter }) {
  const navigate = Route.useNavigate()
  return (
    <fieldset aria-label="حالة المراجعة" className="app-two">
      {(["active", "reviewed"] as const).map((state) => (
        <button
          key={state}
          type="button"
          aria-pressed={(filter.state ?? "active") === state}
          onClick={() =>
            navigate({
              search: {
                ...filter,
                state: state === "active" ? undefined : state,
              },
              replace: true,
            })
          }
        >
          {state === "active" ? "للمراجعة" : "راجعتها"}
        </button>
      ))}
    </fieldset>
  )
}

/** By the kind of mistake too, once anything proves a kind (D141). */
function Filters({
  data,
  filter,
}: {
  data: MistakeList
  filter: MistakeFilter
}) {
  const navigate = Route.useNavigate()
  const go = (search: MistakeFilter) => navigate({ search, replace: true })
  const { state } = filter
  const lessons = data.lessons.filter(
    ({ subject }) => !filter.subject || subject === filter.subject,
  )
  const units = new Map(
    lessons.flatMap(({ lesson }) =>
      lesson.unit_number
        ? [[lesson.unit_number, spoken(unitTitle(lesson))] as const]
        : [],
    ),
  )
  const key = (book?: string, first?: number) =>
    book && first ? `${book} ${first}` : ""
  return (
    <fieldset aria-label="تصفية البطاقات" className="pl-filters">
      <Select
        label="المادة"
        all="كل المواد"
        value={filter.subject ?? ""}
        onChange={(subject) => go({ state, subject: subject || undefined })}
        options={data.subjects.map((one) => [one, one])}
      />
      {units.size > 0 && (
        <Select
          label="الوحدة"
          all="كل الوحدات"
          value={filter.unit ?? ""}
          onChange={(unit) =>
            go({ state, subject: filter.subject, unit: unit || undefined })
          }
          options={[...units]}
        />
      )}
      {lessons.length > 0 && (
        <Select
          label="الدرس"
          all="كل الدروس"
          value={key(filter.book, filter.first_page)}
          onChange={(chosen) => {
            const [book, first] = chosen.split(" ")
            go({
              ...filter,
              book: chosen ? book : undefined,
              first_page: chosen ? Number(first) : undefined,
            })
          }}
          options={lessons
            .filter(
              ({ lesson }) =>
                !filter.unit || lesson.unit_number === filter.unit,
            )
            .map(({ lesson }) => [
              key(lesson.book_id, lesson.first_page),
              spoken(lessonTitle(lesson)),
            ])}
        />
      )}
    </fieldset>
  )
}

function Cards({ data, filter }: { data: MistakeList; filter: MistakeFilter }) {
  const navigate = Route.useNavigate()
  const { state } = filter
  if (data.mistakes.length === 0)
    return (
      <div className="pl-none">
        <h2 className="pl-t20">لا بطاقات هنا</h2>
        {(filter.subject || filter.unit || filter.book) && (
          <button
            type="button"
            onClick={() => navigate({ search: { state }, replace: true })}
            className="app-quiet"
          >
            أظهر كل البطاقات
          </button>
        )}
      </div>
    )
  if (state === "reviewed")
    return (
      <ul className="grid gap-2">
        {data.mistakes.map((one) => (
          <li key={one.id}>
            <Card card={one} />
            <Restore card={one} name={spoken(cardName(one))} />
          </li>
        ))}
      </ul>
    )
  const proven = data.mistakes.filter(({ cause }) => cause !== null)
  const alone = data.mistakes.filter(({ cause }) => cause === null)
  return (
    <>
      {proven.length > 0 && (
        <ul className="mb-8 grid gap-2">
          {proven.map((one) => (
            <li key={one.id}>
              <Card card={one} />
            </li>
          ))}
        </ul>
      )}
      {alone.length > 0 && (
        <section aria-labelledby="unknown" className="pt-2">
          <h2 id="unknown" className="app-strong">
            إجابات غير صحيحة، وسببها غير معروف
          </h2>
          <p className="app-soft">محفوظة كما هي، ولا نخمّن السبب.</p>
          <ul className="mt-2">
            {alone.map((one) => (
              <li
                key={one.id}
                style={subjectStyle(one.subject) as React.CSSProperties}
              >
                <Line card={one} />
              </li>
            ))}
          </ul>
        </section>
      )}
    </>
  )
}

const where = ({ subject, occurrences: [last] }: Mistake) =>
  `${subject}، ${last.exam_title}، السؤال ${last.question_number}`

/** A mistake whose cause is proven, or one that was reviewed. */
function Card({ card }: { card: Mistake }) {
  return (
    <Link
      to="/progress/mistakes/$cardId"
      params={{ cardId: card.id }}
      data-mistake={card.occurrences[0].question_id}
      data-state={card.state}
      style={subjectStyle(card.subject) as React.CSSProperties}
      className={cn("pl-card", card.state === "reviewed" && "pl-card-done")}
    >
      <ExamText text={cardName(card)} className="pl-t20 min-w-0" />
      <span>{timesText(card.occurrences.length)}</span>
      <span className="min-w-0">{where(card)}</span>
      <span>
        {card.reviewed_at
          ? `حللت سؤالًا جديدًا وحدك، ${shortDay(card.reviewed_at)}`
          : shortDay(card.occurrences[0].submitted_at)}
      </span>
    </Link>
  )
}

function Line({ card }: { card: Mistake }) {
  return (
    <Link
      to="/progress/mistakes/$cardId"
      params={{ cardId: card.id }}
      data-mistake={card.occurrences[0].question_id}
      data-state={card.state}
      className="pl-line"
    >
      <Mark />
      <div className="pl-words">
        <ExamText text={cardName(card)} />
        <div>{where(card)}</div>
      </div>
      <span className="pl-end app-t14 app-soft">
        {shortDay(card.occurrences[0].submitted_at)}
      </span>
    </Link>
  )
}
