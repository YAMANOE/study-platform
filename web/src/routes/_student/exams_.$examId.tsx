import { useMutation, useSuspenseQuery } from "@tanstack/react-query"
import { createFileRoute, Link } from "@tanstack/react-router"
import { useEffect, useState } from "react"

import { Icon } from "@/components/app/icon"
import { Card, Page, PageTop } from "@/components/app/page"
import { Facts } from "@/components/exam/choices"
import { Sign } from "@/components/exam/icon"
import { Lessons } from "@/components/exam/lessons"
import { useTell } from "@/components/exam/not-ready"
import { ExamError } from "@/components/exam/refused"
import {
  clockAt,
  dayOf,
  marks,
  minutes,
  questions,
  timeWords,
  typeOf,
} from "@/components/exam/words"
import { LockNote } from "@/components/locked"
import { StudyNote } from "@/components/study-device"
import "@/styles/exams.css"
import { type ApiError, type Exam, startAttempt } from "@/lib/api"
import { examQuery } from "@/lib/exam"
import { stopOf, studyStop } from "@/lib/notices"
import { lockOf } from "@/lib/plan"
import { useOperationId } from "@/lib/use-operation-id"
import { usePageTitle } from "@/lib/use-page-title"
import { apiErrorMessage } from "@/lib/validation"

/** What to know before starting (D131). Opening this page starts nothing. */
export const Route = createFileRoute("/_student/exams_/$examId")({
  loader: ({ context: { queryClient }, params }) =>
    queryClient.fetchQuery(examQuery(params.examId)),
  errorComponent: ExamError,
  component: ExamPage,
})

/** The rules, in the words of the approved board (D130, D132, D133, D160). */
const rulesOf = (exam: Exam): [string, string][] => [
  ["بلا مساعدة", "المساعد والتلميح والشرح والحلول مغلقة حتى تسلّم."],
  [
    "على هذا الجهاز",
    "إذا تعطّل، تكمل من جهاز آخر بكلمة المرور. المحاولة نفسها، دون وقت إضافي.",
  ],
  [
    "إذا انقطع الإنترنت",
    exam.counted_by_school
      ? "تُحجب الورقة ويستمر الوقت، لأنه امتحان مدرسي محسوب."
      : `تُحجب الورقة ويقف الوقت، حتى ${minutes(exam.outage_allowance_seconds / 60)} للامتحان كله. بعدها يستمر.`,
  ],
  ["إجاباتك", "كل اختيار يُحفظ وحده، وتغيّره كما تريد حتى تسلّم."],
  ["آخر الوقت", "يُسلَّم الامتحان وحده بآخر إجاباتك المحفوظة."],
]

function ExamPage() {
  const { examId } = Route.useParams()
  const { data: exam } = useSuspenseQuery({
    ...examQuery(examId),
    refetchInterval: ({ state }) =>
      state.data?.attempt?.running ? 30_000 : false,
  })
  const { tell, line } = useTell()
  usePageTitle(exam.title)
  const elsewhere = exam.attempt?.running?.other_device
  return (
    <Page>
      {exam.attempt ? <Attempted exam={exam} /> : <Start exam={exam} />}
      {elsewhere && (
        <Card className="xm-elsewhere">
          <h2>الامتحان ما زال على الجهاز الأول</h2>
          <p>
            فتح هذه الصفحة لا يوقفه. إذا كان ذلك الجهاز معك ويعمل، فأكمل عليه.
          </p>
          <p>
            إذا تعطّل، أكمل من هنا: ترجع إلى الأسئلة نفسها وإجاباتك المحفوظة.
          </p>
        </Card>
      )}
      <Card aria-labelledby="covers">
        <h2 id="covers">ماذا يشمل</h2>
        {exam.lessons.length > 0 ? (
          <Lessons refs={exam.lessons} subject={exam.subject} />
        ) : (
          <p className="mt-2">{exam.scope}</p>
        )}
      </Card>
      <Card aria-labelledby="rules">
        <h2 id="rules">أثناء الامتحان</h2>
        <Facts wide rows={rulesOf(exam)} />
        <p className="app-soft mt-2">لك محاولة واحدة.</p>
        {exam.review_status === "unreviewed" && (
          <p role="note" className="app-t14 app-soft mt-2">
            لم يراجع معلّم هذا المحتوى بعد.
          </p>
        )}
      </Card>
      <div className="pg-slim">
        <button
          type="button"
          className="app-act"
          onClick={() => tell("ورقة التظليل غير جاهزة بعد.")}
        >
          <Sign name="grid" />
          ورقة تظليل فارغة للتدرّب
        </button>
        <p>للطباعة والتدرّب فقط، ولا تُصحّح.</p>
      </div>
      {line}
    </Page>
  )
}

const topOf = ({ title }: Exam) => ({
  title,
  back: (
    <Link to="/exams" aria-label="ارجع إلى امتحاناتي" className="app-square">
      <Icon name="back" size={24} />
    </Link>
  ),
})
const about = (exam: Exam) => `${exam.subject}، ${typeOf(exam)}`

/** The time now, to the half minute. */
function useNow() {
  const [now, setNow] = useState(Date.now)
  useEffect(() => {
    const timer = setInterval(() => setNow(Date.now()), 30_000)
    return () => clearInterval(timer)
  }, [])
  return now
}

function Start({ exam }: { exam: Exam }) {
  const navigate = Route.useNavigate()
  const operationId = useOperationId()
  const now = useNow()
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
  const ends = new Date(now + exam.duration_minutes * 60_000)
  return (
    <>
      <PageTop
        {...topOf(exam)}
        lead={minutes(exam.duration_minutes)}
        facts={[
          "لم يبدأ بعد، والوقت لا يُحسب",
          about(exam),
          `${questions(exam.question_count)}، ${marks(exam.total_marks)}`,
          <span key="status" role="status">
            {start.isPending
              ? "الوقت يبدأ حين تظهر الأسئلة."
              : `إذا بدأت الآن ينتهي عند ${clockAt(ends)}.`}
          </span>,
        ]}
      >
        <button
          type="button"
          aria-disabled={start.isPending}
          className="app-key app-key-main"
          onClick={() => !start.isPending && start.mutate()}
        >
          {start.isPending ? "نجهّز الورقة" : "ابدأ الامتحان"}
        </button>
      </PageTop>
      {start.isError && (
        <div className="pg-notes">
          {lock && <LockNote lock={lock} />}
          {stopped && stop && <StudyNote stop={stop} />}
          {!lock && !stopped && (
            <p role="alert" className="app-no">
              {apiErrorMessage(start.error)}
            </p>
          )}
        </div>
      )}
    </>
  )
}

function Attempted({ exam }: { exam: Exam }) {
  const { attempt } = exam
  if (!attempt) return null
  const { running } = attempt
  const main = "app-key app-key-main"
  if (!running)
    return (
      <PageTop
        {...topOf(exam)}
        lead={`${attempt.score} من ${exam.total_marks}`}
        facts={[
          `سلّمته ${dayOf(attempt.submitted_at ?? "")}`,
          about(exam),
          "علامتك لا تتغيّر بالمراجعة",
        ]}
      >
        <Link
          to="/result/$attemptId"
          params={{ attemptId: attempt.id }}
          className={main}
        >
          راجع النتيجة
        </Link>
      </PageTop>
    )
  return (
    <PageTop
      {...topOf(exam)}
      lead={timeWords(running.remaining_ms)}
      facts={[
        running.other_device
          ? `مفتوح على جهاز آخر منذ ${clockAt(attempt.started_at)}`
          : "امتحان جارٍ، والوقت محسوب",
        about(exam),
        running.stopped_by_fault
          ? "الوقت واقف الآن"
          : `ينتهي عند ${clockAt(running.ends_at)}`,
        running.other_device && "نطلب كلمة المرور أولًا.",
      ]}
    >
      <Link
        to="/exam/$attemptId"
        params={{ attemptId: attempt.id }}
        className={main}
      >
        {running.other_device ? "أكمل من هذا الجهاز" : "أكمل الامتحان"}
      </Link>
    </PageTop>
  )
}
