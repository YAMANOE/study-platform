import { useSuspenseQuery } from "@tanstack/react-query"
import { createFileRoute, Link } from "@tanstack/react-router"
import { z } from "zod"

import { Arrow } from "@/components/book/arrow"
import { ExamText } from "@/components/exam/question"
import { ProgressRefused } from "@/components/progress/refused"
import type { Mistake, MistakeFilter, MistakeList } from "@/lib/api"
import { lessonTitle, subjectColours } from "@/lib/library"
import { mistakesQuery, unitTitle } from "@/lib/progress"
import { usePageTitle } from "@/lib/use-page-title"
import { cn, dayAndTime } from "@/lib/utils"

/** What is filtered stands in the address, so that «رجوع» finds it again. */
const filterSchema = z.object({
  state: z.enum(["active", "reviewed"]).optional().catch(undefined),
  subject: z.string().optional().catch(undefined),
  unit: z.coerce.string().optional().catch(undefined),
  book: z.string().optional().catch(undefined),
  first_page: z.number().int().positive().optional().catch(undefined),
})

/** «دفتر أخطائي» (D141). */
export const Route = createFileRoute("/_student/progress_/mistakes")({
  validateSearch: (search): MistakeFilter => filterSchema.parse(search),
  loaderDeps: ({ search }) => search,
  loader: ({ context: { queryClient }, deps }) =>
    queryClient.fetchQuery(mistakesQuery(deps)),
  errorComponent: ({ error }) => (
    <ProgressRefused error={error} title="دفتر أخطائي" />
  ),
  component: MistakesPage,
})

function MistakesPage() {
  const filter = Route.useSearch()
  const { data } = useSuspenseQuery(mistakesQuery(filter))
  usePageTitle("دفتر أخطائي")
  const none = data.active + data.reviewed === 0
  return (
    <div className="flex w-full max-w-160 flex-col gap-5 lg:mx-auto">
      <div className="flex items-center gap-1">
        <Link
          to="/progress"
          aria-label="رجوع"
          className="-ms-2.5 grid size-11 flex-none place-items-center rounded-chip"
        >
          <Arrow d="M4 12h16M14 6l6 6-6 6" />
        </Link>
        <h1 className="text-title">دفتر أخطائي</h1>
      </div>
      {none ? (
        <p data-nothing-yet className="text-body text-ink-secondary">
          لا أخطاء مسجّلة. بعد تسليم أي امتحان، يُضاف هنا كل سؤال أجبت عنه خطأ.
          السؤال الذي تركته لا يُحسب خطأ.
        </p>
      ) : (
        <>
          <Filters data={data} filter={filter} />
          {data.mistakes.length === 0 && (
            <p className="text-body text-ink-secondary">لا بطاقات هنا.</p>
          )}
          <ul className="flex flex-col gap-3">
            {data.mistakes.map((one) => (
              <li key={one.id}>
                <Card mistake={one} />
              </li>
            ))}
          </ul>
        </>
      )}
    </div>
  )
}

function Filters({
  data,
  filter,
}: {
  data: MistakeList
  filter: MistakeFilter
}) {
  const lessons = data.lessons.filter(
    ({ subject }) => !filter.subject || subject === filter.subject,
  )
  const units = new Map(
    lessons.flatMap(({ lesson }) =>
      lesson.unit_number ? [[lesson.unit_number, unitTitle(lesson)]] : [],
    ),
  )
  return (
    <div className="flex flex-col gap-2">
      <fieldset aria-label="حالة المراجعة" className="flex flex-wrap gap-2">
        <Chip to={{ ...filter, state: undefined }} on={!filter.state}>
          الكل ({data.active + data.reviewed})
        </Chip>
        <Chip
          to={{ ...filter, state: "active" }}
          on={filter.state === "active"}
        >
          للمراجعة ({data.active})
        </Chip>
        <Chip
          to={{ ...filter, state: "reviewed" }}
          on={filter.state === "reviewed"}
        >
          راجعتها ({data.reviewed})
        </Chip>
      </fieldset>
      {data.subjects.length > 1 && (
        <fieldset aria-label="المادة" className="flex flex-wrap gap-2">
          <Chip to={{ state: filter.state }} on={!filter.subject}>
            كل المواد
          </Chip>
          {data.subjects.map((subject) => (
            <Chip
              key={subject}
              to={{ state: filter.state, subject }}
              on={filter.subject === subject}
            >
              {subject}
            </Chip>
          ))}
        </fieldset>
      )}
      {(units.size > 1 || filter.unit) && (
        <fieldset aria-label="الوحدة" className="flex flex-wrap gap-2">
          {[...units].map(([unit, title]) => (
            <Chip
              key={unit}
              to={{
                state: filter.state,
                subject: filter.subject,
                unit: filter.unit === unit ? undefined : unit,
              }}
              on={filter.unit === unit}
            >
              {title}
            </Chip>
          ))}
        </fieldset>
      )}
      {(lessons.length > 1 || filter.book) && (
        <fieldset aria-label="الدرس" className="flex flex-wrap gap-2">
          {lessons
            .filter(
              ({ lesson }) =>
                !filter.unit || lesson.unit_number === filter.unit,
            )
            .map(({ lesson }) => {
              const on =
                filter.book === lesson.book_id &&
                filter.first_page === lesson.first_page
              return (
                <Chip
                  key={`${lesson.book_id} ${lesson.first_page}`}
                  to={{
                    ...filter,
                    book: on ? undefined : lesson.book_id,
                    first_page: on ? undefined : lesson.first_page,
                  }}
                  on={on}
                >
                  {lessonTitle(lesson)}
                </Chip>
              )
            })}
        </fieldset>
      )}
    </div>
  )
}

function Chip({
  to,
  on,
  children,
}: {
  to: MistakeFilter
  on: boolean
  children: React.ReactNode
}) {
  const navigate = Route.useNavigate()
  return (
    <button
      type="button"
      aria-pressed={on}
      onClick={() => navigate({ search: to, replace: true })}
      className="min-h-11 rounded-chip bg-brand-tint px-3.5 text-meta text-brand-link aria-pressed:bg-brand aria-pressed:font-bold aria-pressed:text-on-brand"
    >
      {children}
    </button>
  )
}

function Card({ mistake }: { mistake: Mistake }) {
  const [last] = mistake.occurrences
  return (
    <Link
      to="/progress/mistakes/$cardId"
      params={{ cardId: mistake.id }}
      data-mistake={last.question_id}
      data-state={mistake.state}
      className={cn(
        "flex min-h-15 items-center justify-between gap-3 rounded-task px-3.5 py-2.5",
        subjectColours(mistake.subject),
      )}
    >
      <span className="min-w-0">
        {mistake.idea ? (
          <ExamText text={mistake.idea} className="text-subject" />
        ) : (
          <span className="block text-subject">
            السؤال {last.question_number}
          </span>
        )}
        <span className="block text-meta">
          {mistake.subject} · {last.exam_title} · السؤال&nbsp;
          {last.question_number}
        </span>
        <span className="block text-meta">{dayAndTime(last.submitted_at)}</span>
      </span>
      <span className="flex-none text-meta font-bold">
        {mistake.state === "reviewed" ? "راجعتها" : "للمراجعة"}
      </span>
    </Link>
  )
}
