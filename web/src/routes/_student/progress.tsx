import { useQuery, useSuspenseQuery } from "@tanstack/react-query"
import { createFileRoute, Link } from "@tanstack/react-router"

import { Arrow } from "@/components/book/arrow"
import { HelpClosed } from "@/components/exam/help-closed"
import { ExamText } from "@/components/exam/question"
import { LockNote } from "@/components/locked"
import { ProgressRefused } from "@/components/progress/refused"
import { Button } from "@/components/ui/button"
import type { SubjectRecord } from "@/lib/api"
import { lessonTitle, subjectColours } from "@/lib/library"
import { examIn } from "@/lib/notices"
import { lockOf } from "@/lib/plan"
import { answered, mistakesQuery, recordQuery, tallyText } from "@/lib/progress"
import { usePageTitle } from "@/lib/use-page-title"
import { cn, dayAndTime } from "@/lib/utils"
import { apiErrorMessage } from "@/lib/validation"

/**
 * «تقدّمي»: what the student answered right and wrong, from exams they handed
 * in. Counts and marks only: no share of readiness and no guess (D142).
 */
export const Route = createFileRoute("/_student/progress")({
  loader: ({ context: { queryClient } }) =>
    Promise.all([
      queryClient.fetchQuery(recordQuery),
      // Locked for some, which is no reason to keep the record back.
      queryClient.prefetchQuery(mistakesQuery({})),
    ]),
  errorComponent: ({ error }) => (
    <ProgressRefused error={error} title="تقدّمي" />
  ),
  component: ProgressPage,
})

function ProgressPage() {
  const { data: subjects } = useSuspenseQuery(recordQuery)
  usePageTitle("تقدّمي")
  return (
    <div className="flex w-full max-w-160 flex-col gap-5 lg:mx-auto">
      <div>
        <h1 className="text-title">تقدّمي</h1>
        {subjects.length === 0 && (
          <p data-nothing-yet className="mt-1.5 text-body text-ink-secondary">
            لم يُسجَّل شيء بعد. بعد أن تسلّم أول امتحان تظهر هنا نتيجته، وما أجبت
            عنه في كل فكرة.
          </p>
        )}
        <Button asChild variant="quiet">
          <Link to="/exams">امتحاناتي</Link>
        </Button>
      </div>
      <Notebook />
      {subjects.map((one) => (
        <Subject key={`${one.grade} ${one.subject}`} record={one} />
      ))}
    </div>
  )
}

/** The way to «دفتر أخطائي», or why it is closed (from Plus, D251). */
function Notebook() {
  const { data, error } = useQuery(mistakesQuery({}))
  const lock = lockOf(error)
  const exam = examIn(error)
  return (
    <section aria-labelledby="notebook" className="flex flex-col gap-2">
      <h2 id="notebook" className="text-section">
        دفتر أخطائي
      </h2>
      {lock && <LockNote lock={lock} />}
      {exam && <HelpClosed exam={exam} />}
      {error && !lock && !exam && (
        <p role="alert" className="text-body">
          {apiErrorMessage(error)}
        </p>
      )}
      {data && (
        <Link
          to="/progress/mistakes"
          data-notebook
          className="flex min-h-15 items-center justify-between gap-3 rounded-task bg-brand-tint px-3.5 py-2.5"
        >
          <span className="text-body">
            {data.active + data.reviewed === 0
              ? "لا أخطاء مسجّلة."
              : `للمراجعة: ${data.active} · راجعتها: ${data.reviewed}`}
          </span>
          <span className="flex-none text-brand-link">
            <Arrow d="M20 12H4M10 6l-6 6 6 6" />
          </span>
        </Link>
      )}
    </section>
  )
}

function Subject({ record }: { record: SubjectRecord }) {
  const { subject, exams, ideas, lessons } = record
  return (
    <section
      data-subject={subject}
      aria-label={subject}
      className="flex flex-col gap-3"
    >
      <div
        className={cn("rounded-task px-3.5 py-2.5", subjectColours(subject))}
      >
        <h2 className="text-subject">{subject}</h2>
        <p data-tally className="text-meta">
          {answered(record)
            ? tallyText(record)
            : "لا إجابات مسجّلة في هذه المادة بعد."}
        </p>
      </div>
      {exams.length > 0 && (
        <Part name="نتائج امتحاناتي">
          {exams.map((exam) => (
            <li key={exam.attempt_id}>
              <Link
                to="/result/$attemptId"
                params={{ attemptId: exam.attempt_id }}
                data-result={exam.attempt_id}
                className="flex min-h-13 items-center justify-between gap-3 border-b border-border py-2"
              >
                <span className="min-w-0">
                  <span className="block text-body">{exam.title}</span>
                  <span className="block text-meta text-ink-secondary">
                    {dayAndTime(exam.submitted_at)} · {tallyText(exam)}
                  </span>
                </span>
                <span className="flex-none text-meta font-bold text-brand-link">
                  {exam.score} من&nbsp;{exam.total_marks}
                </span>
              </Link>
            </li>
          ))}
        </Part>
      )}
      {ideas.length > 0 && (
        <Part name="حسب الفكرة">
          {ideas.map((one) => (
            <li
              key={one.idea}
              data-idea
              className="flex flex-wrap items-baseline justify-between gap-x-3 border-b border-border py-2"
            >
              <ExamText text={one.idea} className="min-w-0 text-body" />
              <span className="text-meta text-ink-secondary">
                {tallyText(one)}
              </span>
            </li>
          ))}
        </Part>
      )}
      {lessons.length > 0 && (
        <Part name="حسب الدرس">
          {lessons.map((one) => (
            <li key={`${one.lesson.book_id} ${one.lesson.first_page}`}>
              <Link
                to="/book/$bookId/lesson/$first"
                params={{
                  bookId: one.lesson.book_id,
                  first: String(one.lesson.first_page),
                }}
                data-lesson
                className="flex min-h-13 flex-col justify-center border-b border-border py-2"
              >
                <span className="text-body text-brand-link">
                  {lessonTitle(one.lesson)}
                </span>
                <span className="text-meta text-ink-secondary">
                  {[
                    answered(one) && tallyText(one),
                    one.hints > 0 && `أسئلة فتحت تلميحها: ${one.hints}`,
                    one.solutions > 0 && `أسئلة فتحت حلّها: ${one.solutions}`,
                  ]
                    .filter(Boolean)
                    .join(" · ")}
                </span>
              </Link>
            </li>
          ))}
        </Part>
      )}
    </section>
  )
}

function Part({ name, children }: { name: string; children: React.ReactNode }) {
  return (
    <div>
      <h3 className="text-meta font-bold">{name}</h3>
      <ul>{children}</ul>
    </div>
  )
}
