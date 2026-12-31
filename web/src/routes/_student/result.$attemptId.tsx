import { useQuery, useSuspenseQuery } from "@tanstack/react-query"
import { createFileRoute, Link } from "@tanstack/react-router"
import { useRef, useState } from "react"

import { AppSheet, Lead, TitleRow } from "@/components/app/frame"
import { Icon } from "@/components/app/icon"
import { useSmall } from "@/components/app/small"
import { type ChoiceLook, Choices } from "@/components/exam/choices"
import { CodeMark } from "@/components/exam/code-mark"
import { Sign } from "@/components/exam/icon"
import { Lessons, tallyOf } from "@/components/exam/lessons"
import { useTell } from "@/components/exam/not-ready"
import { ExamFigure, ExamText } from "@/components/exam/question"
import { ExamError } from "@/components/exam/refused"
import { clockAt, dayOf, minutes } from "@/components/exam/words"
import "@/styles/exams.css"
import type { ReviewedQuestion } from "@/lib/api"
import { LETTERS, resultQuery, timeLeft } from "@/lib/exam"
import { subjectStyle } from "@/lib/library"
import { meQuery } from "@/lib/student"
import { usePageTitle } from "@/lib/use-page-title"
import { cn } from "@/lib/utils"

/** The result and the review of answers, open from the submission on (D134). */
export const Route = createFileRoute("/_student/result/$attemptId")({
  loader: ({ context: { queryClient }, params }) =>
    queryClient.ensureQueryData(resultQuery(params.attemptId)),
  errorComponent: ExamError,
  component: ResultPage,
})

type Outcome = ReviewedQuestion["outcome"]

const OUTCOMES: Record<Outcome, string> = {
  correct: "صحيحة",
  wrong: "غير صحيحة",
  blank: "فارغة",
}
const SIGNS = { correct: "yes", wrong: "no", blank: "dash" } as const

const AFTER = [
  ["time", "الشريط الزمني للمحاولة", "الشريط الزمني غير جاهز بعد."],
  ["again", "امتحان ثانٍ مكافئ", "الامتحان الثاني المكافئ غير جاهز بعد."],
  ["tip", "نصيحة على هذه المحاولة", "النصيحة غير جاهزة بعد."],
] as const

function ResultPage() {
  const { attemptId } = Route.useParams()
  const { data: result } = useSuspenseQuery(resultQuery(attemptId))
  const { data: me } = useQuery(meQuery)
  const { tell, line } = useTell()
  const small = useSmall()
  const paper = useRef<HTMLDivElement>(null)
  const { questions, receipt } = result
  const toReview = questions.flatMap(({ outcome }, index) =>
    outcome === "correct" ? [] : [index],
  )
  const [at, setAt] = useState(toReview[0] ?? 0)
  usePageTitle(`نتيجة ${result.title}`)

  const go = (index: number) => {
    setAt(index)
    if (small)
      requestAnimationFrame(() =>
        paper.current?.scrollIntoView({
          block: "start",
          behavior: matchMedia("(prefers-reduced-motion: reduce)").matches
            ? "auto"
            : "smooth",
        }),
      )
  }
  const next = toReview.find((index) => index > at)
  const spent = Math.round(
    (Date.parse(receipt.submitted_at) - Date.parse(result.started_at)) / 60_000,
  )
  const lessons = tallyOf(questions)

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
        {result.title}
      </TitleRow>
      <AppSheet className="xm-page">
        <section aria-label="النتيجة" className="app-panel">
          <div className="xm-first">
            <Lead
              state={`سُلّم ${dayOf(receipt.submitted_at)} عند ${clockAt(receipt.submitted_at)} ${spent < 1 ? "بعد أقل من دقيقة" : `بعد ${minutes(spent)}`}`}
              title={
                <span data-score>
                  {result.score} من&nbsp;{result.total_marks}
                </span>
              }
              about={
                <>
                  <bdi dir="ltr" data-percentage>
                    {result.percentage}%
                  </bdi>
                  ، {result.subject}
                </>
              }
              colour={subjectStyle(result.subject)["--subject-edge"]}
              more={
                <span data-tally>
                  {result.correct} صحيحة، {result.wrong} غير صحيحة،{" "}
                  {result.blank} فارغة
                </span>
              }
            />
            {next === undefined ? (
              <Link to="/exams" className="app-key app-key-main">
                ارجع إلى امتحاناتي
              </Link>
            ) : (
              <button
                type="button"
                className="app-key app-key-main"
                onClick={() => go(next)}
              >
                راجع السؤال {next + 1}
              </button>
            )}
          </div>
          <div className="app-part">
            <h2 className="app-strong mb-3">الأسئلة</h2>
            <fieldset aria-label="أرقام الأسئلة" className="xm-cells">
              {questions.map(({ id, outcome }, index) => (
                <button
                  key={id}
                  type="button"
                  data-outcome={outcome}
                  aria-current={index === at ? "true" : undefined}
                  aria-label={`السؤال ${index + 1}، ${OUTCOMES[outcome]}`}
                  className={cn(
                    "xm-cell",
                    outcome !== "correct" && "xm-cell-on",
                  )}
                  onClick={() => go(index)}
                >
                  {index + 1}
                  <Sign
                    name={SIGNS[outcome]}
                    size={12}
                    className="xm-outcome"
                  />
                </button>
              ))}
            </fieldset>
            <p className="app-t14 app-soft xm-legend">
              {(["correct", "wrong", "blank"] as const).map((outcome) => (
                <span key={outcome}>
                  <Sign name={SIGNS[outcome]} size={12} />
                  {OUTCOMES[outcome]}
                </span>
              ))}
            </p>
          </div>
          <div className="app-part xm-last xm-after">
            {AFTER.map(([sign, name, said]) => (
              <button
                key={name}
                type="button"
                className="app-act"
                onClick={() => tell(said)}
              >
                <Sign name={sign} />
                {name}
                {sign === "tip" ? (
                  <bdi className="xm-plus">Plus</bdi>
                ) : (
                  <Icon name="next" className="xm-end" />
                )}
              </button>
            ))}
          </div>
        </section>
        <div className="app-canvas">
          <div ref={paper} className="xm-given-back">
            <Review
              key={questions[at].id}
              question={questions[at]}
              number={at + 1}
              tell={tell}
            />
            {me?.watermark_code && <CodeMark code={me.watermark_code} />}
          </div>
          {result.review_status === "unreviewed" && (
            <p role="note" className="app-t14 app-soft">
              لم يراجع معلّم هذا المحتوى بعد.
            </p>
          )}
          {lessons.refs.length > 0 && (
            <section aria-labelledby="lessons" className="app-part">
              <h2 id="lessons" className="xm-t20">
                حسب الدرس
              </h2>
              <p className="app-soft">في هذا الامتحان وحده.</p>
              <Lessons
                refs={lessons.refs}
                subject={result.subject}
                tally={lessons.tally}
              />
            </section>
          )}
        </div>
      </AppSheet>
      {line}
    </>
  )
}

/**
 * The question as it was handed in. A blank one can be tried first, or its
 * solution shown at once (D134). Neither touches the mark.
 */
function Review({
  question,
  number,
  tell,
}: {
  question: ReviewedQuestion
  number: number
  tell: (text: string) => void
}) {
  const { outcome, option_id: chosen, answer, options, marks } = question
  const [open, setOpen] = useState(false)
  const [tried, setTried] = useState<string>()
  const blank = outcome === "blank"
  const shown = !blank || open
  const letter = (id: string) =>
    LETTERS[options.findIndex((one) => one.id === id)]
  const look = (id: string): ChoiceLook => {
    const mine = id === chosen
    const right = shown && id === answer
    const now = id === tried
    return {
      circled: mine || now,
      right,
      tag:
        mine && right
          ? "إجابتك، وهي الصحيحة"
          : right
            ? "الإجابة الصحيحة"
            : mine
              ? "إجابتك"
              : now
                ? "تجربتك الآن"
                : undefined,
    }
  }
  const minutesHere = Math.round(question.spent_seconds / 60)
  return (
    <article data-review={question.id} data-outcome={outcome}>
      <div className="xm-question-head">
        <h2 className="xm-t20">السؤال {number}</h2>
        <p className={cn("app-strong", outcome === "correct" && "xm-yes")}>
          {OUTCOMES[outcome]}، {outcome === "correct" ? marks : 0} من&nbsp;
          {marks}
        </p>
      </div>
      <ExamText text={question.text} className="xm-question" />
      <ExamFigure figure={question.figure} className="xm-figure" />
      <Choices
        options={options}
        look={look}
        onChoose={shown ? undefined : setTried}
      />
      {blank && (
        <p role="status" data-tried className="app-strong mt-3">
          {tried
            ? tried === answer
              ? "إجابتك الآن صحيحة. علامة الامتحان كما هي."
              : "إجابتك الآن غير صحيحة. علامة الامتحان كما هي."
            : open
              ? "تركته في الامتحان."
              : "تركته في الامتحان. جرّبه الآن، أو أظهر حلّه مباشرة."}
        </p>
      )}
      <p
        data-spent={timeLeft(question.spent_seconds * 1000)}
        className="app-t14 app-soft mt-3"
      >
        الوقت على هذا السؤال:{" "}
        {minutesHere ? minutes(minutesHere) : "أقل من دقيقة"}.
        {question.changes.length > 1 && (
          <span data-changes>
            {" "}
            غيّرت اختيارك:{" "}
            {question.changes.map((one) => letter(one.option_id)).join("، ثم ")}
            .
          </span>
        )}
      </p>
      {question.why_wrong && chosen && (
        <div className="mt-4">
          <h3 className="app-strong">لماذا ليس الخيار {letter(chosen)}؟</h3>
          <ExamText text={question.why_wrong} />
        </div>
      )}
      <div className="xm-solve">
        <button
          type="button"
          aria-expanded={open}
          className="app-key"
          onClick={() => {
            // A blank one can be tried again once its solution is put away.
            if (open) setTried(undefined)
            setOpen(!open)
          }}
        >
          {open ? "أخفِ الحل" : "أظهر الحل"}
        </button>
        <button
          type="button"
          className="app-act"
          onClick={() => tell("فيديو حلّ هذا السؤال غير جاهز بعد.")}
        >
          <Sign name="video" />
          شرح الحل بالفيديو
        </button>
      </div>
      {open && (
        <div data-solution className="mt-4">
          <h3 className="app-strong">الحل</h3>
          <ol className="xm-steps">
            {question.solution.map((step, index) => (
              <li key={index}>
                <ExamText text={step} />
              </li>
            ))}
          </ol>
        </div>
      )}
      {outcome === "wrong" && (
        <div className="xm-notebook">
          <div>
            <h3 className="app-strong">إلى دفتر أخطائي</h3>
            <p className="app-soft">تُحفظ إجابتك كما هي، وسببها غير معروف.</p>
          </div>
          <Link to="/progress/mistakes" className="app-quiet">
            افتح الدفتر
          </Link>
        </div>
      )}
    </article>
  )
}
