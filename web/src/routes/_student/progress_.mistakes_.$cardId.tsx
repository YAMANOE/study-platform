import {
  useQuery,
  useQueryClient,
  useSuspenseQuery,
} from "@tanstack/react-query"
import { createFileRoute, Link, useRouter } from "@tanstack/react-router"
import { useId, useState } from "react"

import { Arrow } from "@/components/book/arrow"
import { Watermark } from "@/components/book/watermark"
import {
  ExamFigure,
  ExamText,
  OptionButton,
  UnreviewedNote,
} from "@/components/exam/question"
import { ProgressRefused } from "@/components/progress/refused"
import { StepBlock } from "@/components/step-block"
import { Button } from "@/components/ui/button"
import {
  type OpenMistake,
  putMistakeNote,
  type ReviewedQuestion,
  restoreMistake,
} from "@/lib/api"
import { LETTERS } from "@/lib/exam"
import { mistakeQuery } from "@/lib/progress"
import { meQuery } from "@/lib/student"
import { useOperation } from "@/lib/use-operation"
import { useOperationId } from "@/lib/use-operation-id"
import { usePageTitle } from "@/lib/use-page-title"
import { dayAndTime } from "@/lib/utils"
import { apiErrorMessage } from "@/lib/validation"

/** One card of «دفتر أخطائي»: the question as it was, and the ways back. */
export const Route = createFileRoute("/_student/progress_/mistakes_/$cardId")({
  loader: ({ context: { queryClient }, params }) =>
    queryClient.fetchQuery(mistakeQuery(params.cardId)),
  errorComponent: ({ error }) => (
    <ProgressRefused error={error} title="دفتر أخطائي" />
  ),
  component: MistakePage,
})

function MistakePage() {
  const { cardId } = Route.useParams()
  const { data: card } = useSuspenseQuery(mistakeQuery(cardId))
  const { data: me } = useQuery(meQuery)
  const router = useRouter()
  const [last] = card.occurrences
  usePageTitle(`السؤال ${last.question_number} · دفتر أخطائي`)
  return (
    <div className="flex w-full max-w-160 flex-col gap-5 lg:mx-auto">
      <div>
        <div className="flex items-center gap-1">
          <button
            type="button"
            aria-label="رجوع"
            // To the notebook as it was filtered, when the student came from it.
            onClick={() =>
              router.history.canGoBack()
                ? router.history.back()
                : router.navigate({ to: "/progress/mistakes" })
            }
            className="-ms-2.5 grid size-11 flex-none place-items-center rounded-chip"
          >
            <Arrow d="M4 12h16M14 6l6 6-6 6" />
          </button>
          <h1 className="text-title">السؤال {last.question_number}</h1>
        </div>
        <p className="text-section">
          {card.subject} · {last.exam_title}
        </p>
        <p className="text-meta text-ink-secondary">
          {dayAndTime(last.submitted_at)}
        </p>
        {card.idea && (
          <ExamText text={`الفكرة: ${card.idea}`} className="text-body" />
        )}
      </div>
      <Standing card={card} />
      {card.review_status === "unreviewed" && <UnreviewedNote />}
      <div className="relative flex flex-col gap-5">
        <Question question={card.question} />
        {me?.watermark_code && <Watermark code={me.watermark_code} />}
      </div>
      <Note key={card.id} card={card} />
      <div>
        {card.lesson && (
          <Button asChild variant="quiet">
            <Link
              to="/book/$bookId/$page"
              params={{
                bookId: card.lesson.book_id,
                page: String(card.lesson.first_page),
              }}
            >
              افتح الدرس في الكتاب
            </Link>
          </Button>
        )}
        <Button asChild variant="quiet">
          <Link to="/result/$attemptId" params={{ attemptId: last.attempt_id }}>
            افتح نتيجة الامتحان
          </Link>
        </Button>
      </div>
    </div>
  )
}

function Question({ question }: { question: ReviewedQuestion }) {
  return (
    <>
      <div className="flex flex-col gap-3">
        <ExamText text={question.text} className="text-question" />
        <ExamFigure figure={question.figure} />
      </div>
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
                : id === question.option_id
                  ? "wrong"
                  : "idle"
            }
          />
        ))}
      </div>
      {question.why_wrong && (
        <div className="rounded-task bg-wrong-tint px-3.5 py-2.5">
          <h2 className="text-meta font-bold text-wrong">
            لماذا إجابتك خاطئة؟
          </h2>
          <ExamText text={question.why_wrong} className="text-body" />
        </div>
      )}
      <div className="flex flex-col gap-2">
        <h2 className="text-section">طريقة الحل</h2>
        <div className="flex flex-col gap-4">
          {question.solution.map((step) => (
            <StepBlock key={step} fallback={null}>
              <ExamText text={step} className="text-body" />
            </StepBlock>
          ))}
        </div>
      </div>
    </>
  )
}

/** Where the card stands, and the way back from «راجعتها». */
function Standing({ card }: { card: OpenMistake }) {
  const queryClient = useQueryClient()
  const operationId = useOperationId()
  const { run, busy, error } = useOperation(async () => {
    await restoreMistake(card.id, operationId(card.reviewed_at))
    await queryClient.invalidateQueries({ queryKey: ["progress"] })
  })
  if (card.state === "active")
    return (
      <p
        data-standing="active"
        className="rounded-task bg-brand-tint px-3.5 py-2.5 text-body"
      >
        {card.idea
          ? "للمراجعة. تنتقل إلى «راجعتها» عندما تحلّ لحالك سؤالًا جديدًا على الفكرة نفسها. قراءة الحل وحدها لا تنقلها."
          : "للمراجعة. لم تُحدَّد فكرة هذا السؤال بعد، فتبقى بطاقته هنا."}
      </p>
    )
  return (
    <div
      data-standing="reviewed"
      className="rounded-task bg-correct-tint px-3.5 py-2.5"
    >
      <p className="text-body">
        راجعتها: حللت لحالك سؤالًا جديدًا على الفكرة نفسها
        {card.reviewed_at && `، ${dayAndTime(card.reviewed_at)}`}.
      </p>
      <Button variant="quiet" aria-disabled={busy} onClick={run}>
        أعدها للمراجعة
      </Button>
      {error !== undefined && (
        <p role="alert" className="text-meta text-wrong">
          {apiErrorMessage(error)}
        </p>
      )}
    </div>
  )
}

/** The bound of the API (docs/api-progress.md). */
const NOTE_MAX = 1000

function Note({ card }: { card: OpenMistake }) {
  const id = useId()
  const queryClient = useQueryClient()
  const operationId = useOperationId()
  const [text, setText] = useState(card.note ?? "")
  const [saved, setSaved] = useState(false)
  const { run, busy, error } = useOperation(async () => {
    const { note } = await putMistakeNote(card.id, text, operationId(text))
    queryClient.setQueryData(
      mistakeQuery(card.id).queryKey,
      (old) => old && { ...old, note },
    )
    setSaved(true)
  })
  const changed = text.trim() !== (card.note ?? "")
  return (
    <div className="flex flex-col gap-2">
      <label htmlFor={id} className="text-section">
        ملاحظتي
      </label>
      <textarea
        id={id}
        value={text}
        rows={3}
        maxLength={NOTE_MAX}
        onChange={(event) => {
          setText(event.target.value)
          setSaved(false)
        }}
        className="rounded-task border border-control bg-surface px-3.5 py-2.5 text-body"
      />
      <Button
        className="lg:min-w-60 lg:self-start"
        aria-disabled={busy || !changed}
        onClick={() => changed && run()}
      >
        احفظ الملاحظة
      </Button>
      <p role="status" className="text-meta text-ink-secondary">
        {saved && !changed && "حُفظت ملاحظتك."}
      </p>
      {error !== undefined && (
        <p role="alert" className="text-meta text-wrong">
          {apiErrorMessage(error)}
        </p>
      )}
    </div>
  )
}
