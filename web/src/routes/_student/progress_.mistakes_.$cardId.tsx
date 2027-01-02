import {
  useQuery,
  useQueryClient,
  useSuspenseQuery,
} from "@tanstack/react-query"
import { createFileRoute, Link, useRouter } from "@tanstack/react-router"
import { useId, useState } from "react"

import { Icon } from "@/components/app/icon"
import { Card, Page, PageTop } from "@/components/app/page"
import { Watermark } from "@/components/book/watermark"
import { ExamFigure, ExamText } from "@/components/exam/question"
import { Back, ProgressRefused } from "@/components/progress/refused"
import { Restore } from "@/components/progress/restore"
import {
  type OpenMistake,
  putMistakeNote,
  type ReviewedQuestion,
} from "@/lib/api"
import { shortDay } from "@/lib/dates"
import { LETTERS } from "@/lib/exam"
import { spoken, subjectStyle } from "@/lib/library"
import { mistakeQuery, timesText, unitTitle } from "@/lib/progress"
import { meQuery } from "@/lib/student"
import { useOperation } from "@/lib/use-operation"
import { useOperationId } from "@/lib/use-operation-id"
import { usePageTitle } from "@/lib/use-page-title"
import { apiErrorMessage } from "@/lib/validation"

/** One card of «دفتر أخطائي»: the question as it was, and the ways back. */
export const Route = createFileRoute("/_student/progress_/mistakes_/$cardId")({
  loader: ({ context: { queryClient }, params }) =>
    queryClient.fetchQuery(mistakeQuery(params.cardId)),
  errorComponent: ({ error }) => (
    <ProgressRefused
      error={error}
      title="دفتر أخطائي"
      back={<Back to="/progress/mistakes" label="دفتر أخطائي" />}
    />
  ),
  component: MistakePage,
})

function MistakePage() {
  const { cardId } = Route.useParams()
  const { data: card } = useSuspenseQuery(mistakeQuery(cardId))
  const { data: me } = useQuery(meQuery)
  const router = useRouter()
  const [last] = card.occurrences
  const name = spoken(card.cause ?? card.idea ?? last.exam_title)
  const colour = subjectStyle(card.subject)
  usePageTitle(`${name}، دفتر أخطائي`)
  return (
    <Page style={colour as React.CSSProperties}>
      <PageTop
        back={
          <button
            type="button"
            aria-label="ارجع إلى دفتر أخطائي"
            // To the notebook as it was filtered, when the student came from it.
            onClick={() =>
              router.history.canGoBack()
                ? router.history.back()
                : router.navigate({ to: "/progress/mistakes" })
            }
            className="app-square"
          >
            <Icon name="back" size={24} />
          </button>
        }
        title={name}
        lead={card.state === "reviewed" ? "راجعتها" : "للمراجعة"}
        facts={[
          timesText(card.occurrences.length),
          [
            card.subject,
            spoken(card.lesson ? unitTitle(card.lesson) : card.scope),
          ]
            .filter(Boolean)
            .join("، "),
          shortDay(last.submitted_at),
        ]}
      >
        {card.lesson ? (
          <Link
            to="/book/$bookId/$page"
            params={{
              bookId: card.lesson.book_id,
              page: String(card.lesson.first_page),
            }}
            className="app-key app-key-main"
          >
            افتح الدرس في الكتاب
          </Link>
        ) : (
          <Link
            to="/result/$attemptId"
            params={{ attemptId: last.attempt_id }}
            className="app-key app-key-main"
          >
            افتح نتيجة الامتحان
          </Link>
        )}
      </PageTop>
      <Times card={card} />
      <Card>
        <article className="pl-page">
          <div className="pl-page-head">
            <span>
              {card.subject}، {last.exam_title}
            </span>
            <span className="whitespace-nowrap">
              السؤال {last.question_number}
            </span>
          </div>
          <div className="relative">
            <Asked question={card.question} />
            {me?.watermark_code && <Watermark code={me.watermark_code} />}
          </div>
        </article>
        {card.review_status === "unreviewed" && (
          <p role="note" className="app-t14 app-soft mt-2">
            لم يراجع معلّم هذا المحتوى بعد.
          </p>
        )}
        <div className="relative">
          <Compared question={card.question} />
          {me?.watermark_code && <Watermark code={me.watermark_code} />}
        </div>
      </Card>
      <Standing card={card} />
      <div className="pl-ends">
        <Card aria-labelledby="how" className="relative">
          <h2 id="how">كيف تحلّها</h2>
          <ol className="pl-steps">
            {card.question.solution.map((step) => (
              <li key={step}>
                <ExamText text={step} />
              </li>
            ))}
          </ol>
          {me?.watermark_code && <Watermark code={me.watermark_code} />}
        </Card>
        <Note key={card.id} card={card} />
      </div>
    </Page>
  )
}

/** Each time the mistake happened, in a row over the question. */
function Times({ card: { occurrences } }: { card: OpenMistake }) {
  return (
    <section aria-labelledby="times">
      <h2 id="times" className="app-strong mb-2">
        {occurrences.length > 1 ? "كل مرة على حدة" : "محاولتك"}
      </h2>
      <ul className="pl-times">
        {occurrences.map((one) => (
          <li key={`${one.attempt_id} ${one.question_id}`}>
            <Link
              to="/result/$attemptId"
              params={{ attemptId: one.attempt_id }}
              aria-label={`افتح نتيجة الامتحان، ${shortDay(one.submitted_at)}`}
              className="pl-time"
            >
              <b>{shortDay(one.submitted_at)}</b>
              <span>
                {one.exam_title}، السؤال {one.question_number}
              </span>
            </Link>
          </li>
        ))}
      </ul>
    </section>
  )
}

/** What moves the card, and the practice that is not built yet. */
function Standing({ card }: { card: OpenMistake }) {
  const id = useId()
  return (
    <div data-standing={card.state} className="pg-slim">
      <button
        type="button"
        aria-disabled="true"
        aria-describedby={id}
        className="app-key"
      >
        تدرّب عليها
      </button>
      <p id={id} data-not-ready>
        سؤال جديد على الفكرة نفسها. غير جاهز بعد.
      </p>
      {card.state === "reviewed" ? (
        <>
          <p>
            حللت سؤالًا جديدًا وحدك
            {card.reviewed_at && `، ${shortDay(card.reviewed_at)}`}.
          </p>
          <Restore card={card} />
        </>
      ) : (
        <p>
          {card.idea
            ? "تنتقل إلى «راجعتها» عندما تحلّ وحدك سؤالًا جديدًا على الفكرة نفسها. قراءة الحل وحدها لا تنقلها."
            : "لم تُحدَّد فكرة هذا السؤال بعد، فتبقى بطاقته هنا."}
        </p>
      )}
    </div>
  )
}

/** The question as it was on the paper, with every option it had. */
function Asked({ question }: { question: ReviewedQuestion }) {
  return (
    <div className="pl-question">
      <ExamText text={question.text} className="text-[20px]/7" />
      <ExamFigure figure={question.figure} />
      <ol className="pl-options">
        {question.options.map(({ id, text }, index) => {
          const state =
            id === question.answer
              ? "correct"
              : id === question.option_id
                ? "wrong"
                : "idle"
          return (
            <li key={id} data-state={state}>
              <b className="app-strong">{LETTERS[index]}</b>
              <ExamText text={text} />
              {state !== "idle" && (
                <span className="app-t14 app-strong whitespace-nowrap">
                  {state === "wrong" ? "اختيارك" : "الإجابة الصحيحة"}
                </span>
              )}
            </li>
          )
        })}
      </ol>
    </div>
  )
}

/** An option alone proves no line of a solution, so the answers are compared. */
function Compared({ question }: { question: ReviewedQuestion }) {
  const text = (option: string | null) =>
    question.options.find(({ id }) => id === option)?.text ?? ""
  return (
    <>
      <dl className="pl-compare">
        <div>
          <dt>جوابك</dt>
          <dd>
            <ExamText text={text(question.option_id)} />
          </dd>
        </div>
        <div>
          <dt>الجواب الصحيح</dt>
          <dd>
            <ExamText text={text(question.answer)} />
          </dd>
        </div>
      </dl>
      {question.why_wrong && (
        <div className="pl-why mt-4">
          <h2 className="app-strong">لماذا إجابتك خاطئة؟</h2>
          <ExamText text={question.why_wrong} />
        </div>
      )}
    </>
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
    <Card>
      <h2>
        <label htmlFor={id}>ملاحظتك</label>
      </h2>
      <textarea
        id={id}
        value={text}
        rows={2}
        maxLength={NOTE_MAX}
        placeholder="اكتبها بكلماتك"
        onChange={(event) => {
          setText(event.target.value)
          setSaved(false)
        }}
        className="pl-note"
      />
      {changed && (
        <button
          type="button"
          aria-disabled={busy}
          aria-busy={busy}
          onClick={run}
          className="app-key"
        >
          احفظ الملاحظة
        </button>
      )}
      <p role="status" className="app-soft">
        {saved && !changed && "حُفظت ملاحظتك."}
      </p>
      {error !== undefined && (
        <p role="alert" className="app-no">
          {apiErrorMessage(error)}
        </p>
      )}
    </Card>
  )
}
