import { useMutation, useSuspenseQuery } from "@tanstack/react-query"
import { createFileRoute, Link } from "@tanstack/react-router"

import { FormError } from "@/components/auth-screen"
import { Arrow } from "@/components/book/arrow"
import { minutes, UnreviewedNote } from "@/components/exam/question"
import { ExamError } from "@/components/exam/refused"
import { LockNote } from "@/components/locked"
import { StudyNote } from "@/components/study-device"
import { Button } from "@/components/ui/button"
import { type ApiError, type Exam, startAttempt } from "@/lib/api"
import { examQuery } from "@/lib/exam"
import { subjectColours } from "@/lib/library"
import { stopOf, studyStop } from "@/lib/notices"
import { lockOf } from "@/lib/plan"
import { useOperationId } from "@/lib/use-operation-id"
import { usePageTitle } from "@/lib/use-page-title"
import { cn } from "@/lib/utils"
import { apiErrorMessage } from "@/lib/validation"

/** What to know before starting (D131). Opening this page starts nothing. */
export const Route = createFileRoute("/_student/exams_/$examId")({
  loader: ({ context: { queryClient }, params }) =>
    queryClient.fetchQuery(examQuery(params.examId)),
  errorComponent: ExamError,
  component: ExamPage,
})

const KINDS = { lesson: "امتحان الدرس", unit: "امتحان الوحدة" }

/** The rules, in the order the student meets them (D130, D132, D133, D160). */
const rulesOf = (exam: Exam) => [
  "يبدأ الوقت لحظة تُفتح الورقة، ويستمر إذا خرجت من الصفحة.",
  "آخر اختيار محفوظ تحت السؤال هو إجابتك. تستطيع تغييره حتى التسليم.",
  exam.counted_by_school
    ? "هذا امتحان مدرسي محسوب: إذا انقطع الإنترنت تُحجب الورقة ويستمر الوقت."
    : `إذا انقطع الإنترنت تُحجب الورقة ويتوقّف الوقت، حتى ${minutes(exam.outage_allowance_seconds / 60)} للامتحان كله. بعدها يستمر الوقت وإن بقيت دون اتصال.`,
  "عند انتهاء الوقت تُسلَّم آخر إجاباتك المحفوظة تلقائيًا، حتى لو كنت دون اتصال.",
  "لك محاولة واحدة، على جهاز واحد في الوقت نفسه. إذا انتقلت إلى جهاز آخر نطلب كلمة المرور، وتكمل المحاولة نفسها دون وقت إضافي.",
  "لا مساعدة ولا تلميحات ولا حلول حتى التسليم. النتيجة ومراجعة الإجابات تظهر بعده مباشرة.",
]

function ExamPage() {
  const { examId } = Route.useParams()
  const { data: exam } = useSuspenseQuery(examQuery(examId))
  const { attempt } = exam
  usePageTitle(exam.title)
  return (
    <div className="flex w-full max-w-160 flex-col gap-5 lg:mx-auto">
      <div>
        <div className="flex items-center gap-1">
          <Link
            to="/exams"
            aria-label="رجوع"
            className="-ms-2.5 grid size-11 flex-none place-items-center rounded-chip"
          >
            <Arrow d="M4 12h16M14 6l6 6-6 6" />
          </Link>
          <h1 className="text-title">{exam.title}</h1>
        </div>
        <p className="mt-1.5 flex flex-wrap items-center gap-2 text-meta text-ink-secondary">
          <span
            className={cn(
              "rounded-chip px-2.5 py-0.5 font-bold",
              subjectColours(exam.subject),
            )}
          >
            {exam.subject}
          </span>
          {KINDS[exam.kind]} · {exam.scope}
        </p>
      </div>
      {exam.review_status === "unreviewed" && <UnreviewedNote />}
      <dl className="grid grid-cols-3 gap-2 text-center">
        {[
          ["الأسئلة", exam.question_count],
          ["المدة", minutes(exam.duration_minutes)],
          ["العلامة", exam.total_marks],
        ].map(([name, value]) => (
          <div
            key={name}
            className="flex flex-col-reverse rounded-task bg-brand-tint px-2 py-2.5"
          >
            <dt className="text-meta">{name}</dt>
            <dd className="text-section">{value}</dd>
          </div>
        ))}
      </dl>
      {attempt ? <Attempted exam={exam} /> : <Start exam={exam} />}
    </div>
  )
}

function Start({ exam }: { exam: Exam }) {
  const navigate = Route.useNavigate()
  const operationId = useOperationId()
  const open = (attemptId: string) =>
    navigate({ to: "/exam/$attemptId", params: { attemptId } })
  const start = useMutation({
    // Pressed again after a lost answer, it is the same start.
    mutationFn: () => startAttempt(exam.id, operationId(exam.id)),
    onSuccess: ({ id }) => open(id),
    onError: (error) => {
      // Started on another device meanwhile: there is only the one.
      const { attempt_id } = ((error as ApiError).body ?? {}) as {
        attempt_id?: string
      }
      if (attempt_id) open(attempt_id)
    },
  })
  const lock = lockOf(start.error)
  // Gone as soon as study moves here, and the button works then.
  const stop = studyStop.use()
  const stopped = !!stopOf(start.error)
  return (
    <>
      <section aria-labelledby="rules" className="flex flex-col gap-2">
        <h2 id="rules" className="text-section">
          قبل أن تبدأ
        </h2>
        <ol className="flex flex-col gap-3">
          {rulesOf(exam).map((rule, index) => (
            <li key={rule} className="flex gap-3 text-body">
              <span
                aria-hidden="true"
                className="grid size-7 flex-none place-items-center rounded-chip bg-brand-tint text-meta font-bold text-brand-link"
              >
                {index + 1}
              </span>
              {rule}
            </li>
          ))}
        </ol>
      </section>
      {lock && <LockNote lock={lock} />}
      {stopped && stop && <StudyNote stop={stop} />}
      <FormError>
        {start.isError && !lock && !stopped
          ? apiErrorMessage(start.error)
          : undefined}
      </FormError>
      <Button
        aria-disabled={start.isPending}
        className="lg:min-w-60 lg:self-start"
        onClick={() => !start.isPending && start.mutate()}
      >
        {start.isPending ? "نجهّز الورقة…" : "ابدأ الامتحان"}
      </Button>
    </>
  )
}

function Attempted({ exam: { attempt, total_marks } }: { exam: Exam }) {
  if (!attempt) return null
  const running = attempt.state === "in_progress"
  const to = running ? "/exam/$attemptId" : "/result/$attemptId"
  return (
    <>
      <p className="text-body">
        {running ? (
          "بدأت هذا الامتحان، والوقت محسوب. ترجع إلى المحاولة نفسها."
        ) : (
          <>
            سلّمت هذا الامتحان. علامتك {attempt.score} من&nbsp;{total_marks}.
          </>
        )}
      </p>
      <Button
        asChild
        className="grid place-items-center lg:min-w-60 lg:self-start"
      >
        <Link to={to} params={{ attemptId: attempt.id }}>
          {running ? "أكمل الامتحان" : "افتح النتيجة"}
        </Link>
      </Button>
    </>
  )
}
