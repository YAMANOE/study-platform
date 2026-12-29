import { useQuery, useSuspenseQuery } from "@tanstack/react-query"
import { createFileRoute, Link } from "@tanstack/react-router"
import { useState } from "react"

import { Arrow } from "@/components/book/arrow"
import { Watermark } from "@/components/book/watermark"
import {
  ExamFigure,
  ExamText,
  OptionButton,
  UnreviewedNote,
  Verdict,
} from "@/components/exam/question"
import { ExamError } from "@/components/exam/refused"
import { StepBlock } from "@/components/step-block"
import { Button } from "@/components/ui/button"
import type { ReviewedQuestion } from "@/lib/api"
import { LETTERS, resultQuery, timeLeft } from "@/lib/exam"
import { meQuery } from "@/lib/student"
import { usePageTitle } from "@/lib/use-page-title"
import { dayAndTime } from "@/lib/utils"

/** The result and the review of answers, open from the submission on (D134). */
export const Route = createFileRoute("/_student/result/$attemptId")({
  loader: ({ context: { queryClient }, params }) =>
    queryClient.ensureQueryData(resultQuery(params.attemptId)),
  errorComponent: ExamError,
  component: ResultPage,
})

type Outcome = ReviewedQuestion["outcome"]

/** The four of D126, in its words. */
const FILTERS: { name: string; of?: Outcome }[] = [
  { name: "الكل" },
  { name: "الصحيحة", of: "correct" },
  { name: "أخطائي", of: "wrong" },
  { name: "لم أُجب", of: "blank" },
]

const OUTCOMES: Record<Outcome, string> = {
  correct: "إجابة صحيحة",
  wrong: "إجابة خاطئة",
  blank: "لم تُجب",
}

function ResultPage() {
  const { attemptId } = Route.useParams()
  const { data: result } = useSuspenseQuery(resultQuery(attemptId))
  const { data: me } = useQuery(meQuery)
  const [filter, setFilter] = useState<Outcome>()
  const { receipt } = result
  usePageTitle(`نتيجة ${result.title}`)
  const count = (of?: Outcome) =>
    result.questions.filter(({ outcome }) => !of || outcome === of).length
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
          <h1 className="text-title">النتيجة</h1>
        </div>
        <p className="text-section">{result.title}</p>
        <p className="text-meta text-ink-secondary">
          {receipt.submitted_by === "time"
            ? "سُلّم تلقائيًا عند انتهاء الوقت"
            : "سلّمته"}{" "}
          · {dayAndTime(receipt.submitted_at)}
        </p>
      </div>
      {result.review_status === "unreviewed" && <UnreviewedNote />}
      <div className="flex flex-col gap-3 rounded-current-task bg-brand-tint px-5 py-4">
        <p className="flex flex-wrap items-baseline justify-between gap-x-5">
          <span data-score className="text-current-task">
            {result.score} من&nbsp;{result.total_marks}
          </span>
          <span data-percentage className="text-title">
            <bdi dir="ltr">{result.percentage}%</bdi>
          </span>
        </p>
        <div
          aria-hidden="true"
          className="h-1.5 overflow-hidden rounded-full bg-surface"
        >
          <div
            className="h-full rounded-full bg-progress"
            style={{ width: `${result.percentage}%` }}
          />
        </div>
        <p data-tally className="text-body">
          صحيحة: {result.correct} · خاطئة: {result.wrong} · دون إجابة:&nbsp;
          {result.blank}
        </p>
      </div>
      <section aria-labelledby="review" className="flex flex-col gap-3">
        <h2 id="review" className="text-section">
          مراجعة الإجابات
        </h2>
        <fieldset aria-label="أي الأسئلة" className="flex flex-wrap gap-2">
          {FILTERS.map(({ name, of }) => (
            <button
              key={name}
              type="button"
              aria-pressed={filter === of}
              onClick={() => setFilter(of)}
              className="min-h-11 rounded-chip bg-brand-tint px-3.5 text-meta text-brand-link aria-pressed:bg-brand aria-pressed:font-bold aria-pressed:text-on-brand"
            >
              {name} ({count(of)})
            </button>
          ))}
        </fieldset>
        {count(filter) === 0 && (
          <p className="text-body text-ink-secondary">لا أسئلة هنا.</p>
        )}
        <ul className="flex flex-col gap-3">
          {result.questions.map((question, index) =>
            filter && question.outcome !== filter ? null : (
              <li key={question.id}>
                <Review
                  question={question}
                  number={index + 1}
                  watermark={me?.watermark_code}
                />
              </li>
            ),
          )}
        </ul>
        <p className="text-meta text-ink-secondary">
          مراجعة الإجابات أو تجربة سؤال تركته لا تغيّر علامتك.
        </p>
      </section>
    </div>
  )
}

function Review({
  question,
  number,
  watermark,
}: {
  question: ReviewedQuestion
  number: number
  watermark?: string | null
}) {
  const { outcome, spent_seconds } = question
  const [open, setOpen] = useState(false)
  return (
    <details
      onToggle={(event) => setOpen(event.currentTarget.open)}
      data-review={question.id}
      data-outcome={outcome}
      className="group rounded-task border border-border"
    >
      <summary className="flex min-h-13 cursor-pointer list-none items-center gap-3 px-3.5 py-2.5 [&::-webkit-details-marker]:hidden">
        <span className="text-section">السؤال {number}</span>
        <span className="flex items-center gap-1.5 text-meta">
          {outcome !== "blank" && <Verdict right={outcome === "correct"} />}
          {OUTCOMES[outcome]}
        </span>
        <span className="ms-auto text-meta text-ink-secondary">
          <span className="sr-only">الوقت على السؤال </span>
          <time dir="ltr" data-spent>
            {timeLeft(spent_seconds * 1000)}
          </time>
        </span>
        <span className="flex-none text-brand-link group-open:rotate-180">
          <Arrow d="M7 10l5 5 5-5" />
        </span>
      </summary>
      {/* Not before it is open: hidden maths has no width to measure. */}
      {open && (
        <div className="relative flex flex-col gap-5 border-t border-border px-3.5 py-4">
          <div className="flex flex-col gap-3">
            <ExamText text={question.text} className="text-question" />
            <ExamFigure figure={question.figure} />
          </div>
          {outcome === "blank" ? (
            <LeftBlank question={question} />
          ) : (
            <Answered question={question} chosen={question.option_id} />
          )}
          {watermark && <Watermark code={watermark} />}
        </div>
      )}
    </details>
  )
}

/** The answers side by side, why the chosen one is wrong, and the way (D125). */
function Answered({
  question,
  chosen,
}: {
  question: ReviewedQuestion
  chosen: string | null
}) {
  const letter = (id: string) =>
    LETTERS[question.options.findIndex((one) => one.id === id)]
  return (
    <>
      <div className="flex flex-col gap-4">
        {question.options.map(({ id, text }, index) => (
          <OptionButton
            key={id}
            letter={LETTERS[index]}
            text={text}
            aria-disabled
            tabIndex={-1}
            state={
              id === question.answer
                ? "correct"
                : id === chosen
                  ? "wrong"
                  : "idle"
            }
          />
        ))}
      </div>
      {question.why_wrong && chosen === question.option_id && (
        <div className="rounded-task bg-wrong-tint px-3.5 py-2.5">
          <h3 className="text-meta font-bold text-wrong">
            لماذا إجابتك خاطئة؟
          </h3>
          <ExamText text={question.why_wrong} className="text-body" />
        </div>
      )}
      <div className="flex flex-col gap-2">
        <h3 className="text-section">طريقة الحل</h3>
        <div className="flex flex-col gap-4">
          {question.solution.map((step) => (
            <StepBlock key={step} fallback={null}>
              <ExamText text={step} className="text-body" />
            </StepBlock>
          ))}
        </div>
      </div>
      {question.changes.length > 1 && (
        <p data-changes className="text-meta text-ink-secondary">
          اختياراتك بالترتيب:{" "}
          {question.changes.map((one) => letter(one.option_id)).join("، ثم ")}
        </p>
      )}
    </>
  )
}

/** D134: first a try, or the solution at once. Neither touches the mark. */
function LeftBlank({ question }: { question: ReviewedQuestion }) {
  const [tried, setTried] = useState<string | null>()
  if (tried !== undefined)
    return (
      <>
        {tried && (
          <p role="status" className="text-body">
            {tried === question.answer
              ? "إجابتك الآن صحيحة. علامة الامتحان كما هي."
              : "إجابتك الآن غير صحيحة. علامة الامتحان كما هي."}
          </p>
        )}
        <Answered question={question} chosen={tried} />
      </>
    )
  return (
    <>
      <p className="text-body">
        تركت هذا السؤال في الامتحان. جرّبه الآن، أو أظهر حلّه مباشرة.
      </p>
      <fieldset aria-label="جرّب السؤال" className="flex flex-col gap-4">
        {question.options.map(({ id, text }, index) => (
          <OptionButton
            key={id}
            letter={LETTERS[index]}
            text={text}
            state="idle"
            onClick={() => setTried(id)}
          />
        ))}
      </fieldset>
      <Button variant="quiet" onClick={() => setTried(null)}>
        إظهار الحل
      </Button>
    </>
  )
}
