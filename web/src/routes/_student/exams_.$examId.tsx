import { useMutation, useSuspenseQuery } from "@tanstack/react-query"
import { createFileRoute, Link } from "@tanstack/react-router"
import { useEffect, useState } from "react"

import { AppSheet, Lead, TitleRow } from "@/components/app/frame"
import { Icon } from "@/components/app/icon"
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
import { subjectStyle } from "@/lib/library"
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
    <>
      <TitleRow
        back={
          <Link
            to="/exams"
            aria-label="ارجع إلى امتحاناتي"
            className="app-square"
          >
            <Icon name="back" size={24} />
          </Link>
        }
      >
        {exam.title}
      </TitleRow>
      <AppSheet className="xm-page xm-start">
        <section aria-label="التالي" className="app-panel">
          <div className="xm-first">
            {exam.attempt ? <Attempted exam={exam} /> : <Start exam={exam} />}
          </div>
          <div className="app-part xm-last">
            <button
              type="button"
              className="app-act"
              onClick={() => tell("ورقة التظليل غير جاهزة بعد.")}
            >
              <Sign name="grid" />
              ورقة تظليل فارغة للتدرّب
            </button>
            <p className="app-soft">للطباعة والتدرّب فقط، ولا تُصحّح.</p>
          </div>
        </section>
        <div className="app-canvas">
          {elsewhere && (
            <section className="xm-elsewhere">
              <h2 className="xm-t20">الامتحان ما زال على الجهاز الأول</h2>
              <p>
                فتح هذه الصفحة لا يوقفه. إذا كان ذلك الجهاز معك ويعمل، فأكمل
                عليه.
              </p>
              <p>
                إذا تعطّل، أكمل من هنا: ترجع إلى الأسئلة نفسها وإجاباتك المحفوظة.
              </p>
            </section>
          )}
          <section aria-labelledby="covers">
            <h2 id="covers" className="xm-t20">
              ماذا يشمل
            </h2>
            {exam.lessons.length > 0 ? (
              <Lessons refs={exam.lessons} subject={exam.subject} />
            ) : (
              <p className="mt-2">{exam.scope}</p>
            )}
          </section>
          <section aria-labelledby="rules" className="app-part">
            <h2 id="rules" className="xm-t20">
              أثناء الامتحان
            </h2>
            <Facts wide rows={rulesOf(exam)} />
            <p className="app-soft mt-3">لك محاولة واحدة.</p>
            {exam.review_status === "unreviewed" && (
              <p role="note" className="app-t14 app-soft mt-3">
                لم يراجع معلّم هذا المحتوى بعد.
              </p>
            )}
          </section>
        </div>
      </AppSheet>
      {line}
    </>
  )
}

const about = (exam: Exam) => ({
  about: `${exam.subject}، ${typeOf(exam)}`,
  colour: subjectStyle(exam.subject)["--subject-edge"],
})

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
      <Lead
        state="لم يبدأ بعد، والوقت لا يُحسب"
        title={minutes(exam.duration_minutes)}
        {...about(exam)}
        more={`${questions(exam.question_count)}، ${marks(exam.total_marks)}`}
      />
      <button
        type="button"
        aria-disabled={start.isPending}
        className="app-key app-key-main"
        onClick={() => !start.isPending && start.mutate()}
      >
        {start.isPending ? "نجهّز الورقة" : "ابدأ الامتحان"}
      </button>
      <p role="status" className="app-soft mt-3">
        {start.isPending
          ? "الوقت يبدأ حين تظهر الأسئلة."
          : `إذا بدأت الآن ينتهي عند ${clockAt(ends)}.`}
      </p>
      <div className="xm-notes">
        {lock && <LockNote lock={lock} />}
        {stopped && stop && <StudyNote stop={stop} />}
        {start.isError && !lock && !stopped && (
          <p role="alert" className="app-no">
            {apiErrorMessage(start.error)}
          </p>
        )}
      </div>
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
      <>
        <Lead
          state={`سلّمته ${dayOf(attempt.submitted_at ?? "")}`}
          title={`${attempt.score} من ${exam.total_marks}`}
          {...about(exam)}
          more="علامتك لا تتغيّر بالمراجعة"
        />
        <Link
          to="/result/$attemptId"
          params={{ attemptId: attempt.id }}
          className={main}
        >
          راجع النتيجة
        </Link>
      </>
    )
  return (
    <>
      <Lead
        state={
          running.other_device
            ? `مفتوح على جهاز آخر منذ ${clockAt(attempt.started_at)}`
            : "امتحان جارٍ، والوقت محسوب"
        }
        title={timeWords(running.remaining_ms)}
        {...about(exam)}
        more={
          running.stopped_by_fault
            ? "الوقت واقف الآن"
            : `ينتهي عند ${clockAt(running.ends_at)}`
        }
      />
      <Link
        to="/exam/$attemptId"
        params={{ attemptId: attempt.id }}
        className={main}
      >
        {running.other_device ? "أكمل من هذا الجهاز" : "أكمل الامتحان"}
      </Link>
      {running.other_device && (
        <p className="app-soft mt-3">نطلب كلمة المرور أولًا.</p>
      )}
    </>
  )
}
