import { useQuery, useSuspenseQuery } from "@tanstack/react-query"
import { createFileRoute, Link } from "@tanstack/react-router"
import { questions } from "@/components/exam/question"
import { ExamError } from "@/components/exam/refused"
import type { Exam } from "@/lib/api"
import { examsQuery } from "@/lib/exam"
import { subjectColours } from "@/lib/library"
import { meQuery } from "@/lib/student"
import { usePageTitle } from "@/lib/use-page-title"
import { cn, dayAndTime } from "@/lib/utils"

/** «امتحاناتي» (D135): the exams there are, and what the student did in each. */
export const Route = createFileRoute("/_student/exams")({
  loader: ({ context: { queryClient } }) => queryClient.fetchQuery(examsQuery),
  errorComponent: ExamError,
  component: ExamsPage,
})

const GROUPS: { name: string; has: (exam: Exam) => boolean }[] = [
  {
    name: "امتحان جارٍ",
    has: ({ attempt }) => attempt?.state === "in_progress",
  },
  { name: "امتحانات لم تبدأها", has: ({ attempt }) => !attempt },
  {
    name: "امتحانات سلّمتها",
    has: ({ attempt }) => attempt?.state === "submitted",
  },
]

function ExamsPage() {
  const { data: exams } = useSuspenseQuery(examsQuery)
  const { data: me } = useQuery(meQuery)
  usePageTitle("امتحاناتي")
  if (!me) return null
  return (
    <div className="flex max-w-160 flex-col gap-5">
      <h1 className="text-title">امتحاناتي</h1>
      {exams.length === 0 && (
        <p className="text-body text-ink-secondary">
          لا توجد امتحانات لصفّك بعد.
        </p>
      )}
      {GROUPS.map(({ name, has }) => {
        const own = exams.filter(has)
        if (own.length === 0) return null
        return (
          <section key={name} aria-label={name} className="flex flex-col gap-2">
            <h2 className="text-section">{name}</h2>
            <ul className="flex flex-col gap-3">
              {own.map((exam) => (
                <li key={exam.id}>
                  <ExamRow exam={exam} />
                </li>
              ))}
            </ul>
          </section>
        )
      })}
    </div>
  )
}

function ExamRow({ exam }: { exam: Exam }) {
  const { attempt } = exam
  return (
    <Link
      to="/exams/$examId"
      params={{ examId: exam.id }}
      data-exam={exam.id}
      className={cn(
        "flex min-h-15 items-center justify-between gap-3 rounded-task px-3.5 py-2.5",
        subjectColours(exam.subject),
      )}
    >
      <span className="min-w-0">
        <span className="block text-subject">{exam.title}</span>
        <span className="block text-meta">
          {exam.subject} · {questions(exam.question_count)}
          {attempt?.submitted_at && ` · ${dayAndTime(attempt.submitted_at)}`}
        </span>
      </span>
      <span className="flex-none text-meta font-bold">
        {attempt?.state === "submitted" ? (
          <>
            {attempt.score} من&nbsp;{exam.total_marks}
          </>
        ) : (
          attempt && "أكمله"
        )}
      </span>
    </Link>
  )
}
