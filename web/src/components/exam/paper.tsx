import { useQueryClient } from "@tanstack/react-query"
import { Link } from "@tanstack/react-router"
import { useEffect, useRef, useState, useSyncExternalStore } from "react"

import { Watermark } from "@/components/book/watermark"
import {
  ExamFigure,
  ExamText,
  Flag,
  OptionButton,
  questions as questionsOf,
} from "@/components/exam/question"
import { Refused } from "@/components/exam/refused"
import { Locked } from "@/components/locked"
import { PasswordCheck } from "@/components/password-check"
import { Sheet, Sky } from "@/components/screen"
import { Button } from "@/components/ui/button"
import type { ExamQuestion, Receipt } from "@/lib/api"
import { type ExamKeeper, LETTERS, type Phase, timeLeft } from "@/lib/exam"
import { studyStop } from "@/lib/notices"
import { resumeWork } from "@/lib/practice"
import { devicesQuery, sessionsQuery, studyQuery } from "@/lib/student"
import { usePageTitle } from "@/lib/use-page-title"
import { cn, dayAndTime } from "@/lib/utils"

/**
 * An exam under way. It fills the screen and has no way to a book, a hint or
 * the assistant (D20, D132): what is shown is the paper, or why it is hidden.
 */
export function ExamScreen({
  keeper,
  watermark,
}: {
  keeper: ExamKeeper
  watermark?: string | null
}) {
  useSyncExternalStore(keeper.watch, keeper.snapshot)
  const { phase } = keeper
  usePageTitle(keeper.title || "الامتحان")
  if (phase.is === "open") return <Paper {...{ keeper, watermark }} />
  return (
    <Sky className="lg:items-center lg:p-6">
      <div className="flex min-h-14 w-full max-w-160 items-center justify-between gap-3 px-5 py-3 max-lg:max-w-none">
        <p className="min-w-0 text-section">{keeper.title}</p>
        {phase.is === "lost" && <TimeLeft keeper={keeper} />}
      </div>
      <Sheet className="w-full pb-9 lg:max-w-160 lg:flex-none">
        <Instead phase={phase} keeper={keeper} />
      </Sheet>
    </Sky>
  )
}

function Instead({ phase, keeper }: { phase: Phase; keeper: ExamKeeper }) {
  switch (phase.is) {
    case "lost":
      return <Lost keeper={keeper} />
    case "submitted":
      return <HandedIn keeper={keeper} receipt={phase.receipt} />
    case "elsewhere":
      return <Elsewhere keeper={keeper} phase={phase} />
    case "locked":
      return <Locked lock={phase.lock} title="هذا الامتحان مقفل" />
    case "refused":
      return <Refused error={phase.error} />
    default:
      return (
        <>
          <h1 className="text-title">نجهّز الورقة</h1>
          <p role="status" className="text-body">
            جارٍ التحميل…
          </p>
        </>
      )
  }
}

// --- the time ---------------------------------------------------------------

/** Renders again while the clock moves. */
function useTick() {
  const [, tick] = useState(0)
  useEffect(() => {
    const timer = setInterval(() => tick((value) => value + 1), 250)
    return () => clearInterval(timer)
  }, [])
}

function TimeLeft({ keeper }: { keeper: ExamKeeper }) {
  useTick()
  const left = keeper.left
  if (!left) return null
  return (
    <p className="flex flex-none items-center gap-2">
      <span className="text-meta">الوقت المتبقي</span>
      <time dir="ltr" data-time-left className="text-title tabular-nums">
        {timeLeft(left.time)}
      </time>
    </p>
  )
}

// --- the paper --------------------------------------------------------------

function Paper({
  keeper,
  watermark,
}: {
  keeper: ExamKeeper
  watermark?: string | null
}) {
  const [handingIn, setHandingIn] = useState(false)
  const paper = keeper.attempt?.questions ?? []
  const question = paper[keeper.current]
  const title = useRef<HTMLHeadingElement>(null)
  const shown = `${handingIn}/${keeper.current}`
  const before = useRef(shown)
  // Another question or another view: read from its beginning.
  useEffect(() => {
    if (before.current === shown) return
    before.current = shown
    window.scrollTo(0, 0)
    title.current?.focus({ preventScroll: true })
  }, [shown])
  if (!question) return null

  const open = (index: number) => {
    keeper.go(index)
    setHandingIn(false)
  }
  return (
    <Sky className="lg:h-dvh">
      <header className="flex flex-col px-5 pt-3.5 lg:px-9">
        <div className="flex items-center justify-between gap-3">
          <p className="min-w-0 truncate text-section">{keeper.title}</p>
          {!handingIn && (
            <Button
              variant="quiet"
              className="flex-none self-center"
              onClick={() => setHandingIn(true)}
            >
              تسليم الامتحان
            </Button>
          )}
        </div>
        <div className="flex flex-wrap items-center justify-between gap-x-3">
          <h1 ref={title} tabIndex={-1} className="text-title outline-none">
            {handingIn
              ? "تسليم الامتحان"
              : `السؤال ${keeper.current + 1} من\u00a0${paper.length}`}
          </h1>
          <TimeLeft keeper={keeper} />
        </div>
      </header>
      {keeper.submitMissed && (
        <p
          role="alert"
          className="mx-5 mt-2 rounded-task bg-warning-tint px-3.5 py-2.5 text-body text-warning lg:mx-9"
        >
          لم يصل التسليم، وبقي وقت. إجاباتك المحفوظة كما هي، وتستطيع التسليم مرة
          ثانية.
        </p>
      )}
      {/* Always there, so that a screen reader hears it come. */}
      <div role="status" className="px-5 not-empty:pt-2 lg:px-9">
        {keeper.fault && <Fault />}
      </div>
      {handingIn ? (
        <Summary keeper={keeper} open={open} back={() => setHandingIn(false)} />
      ) : (
        <div className="flex min-h-0 flex-1 flex-col lg:flex-row lg:gap-6 lg:px-6 lg:pt-3">
          <section
            aria-label="أرقام الأسئلة"
            className="lg:order-2 lg:w-75 lg:flex-none lg:overflow-y-auto lg:px-3 lg:pb-6"
          >
            <Strip keeper={keeper} open={open} />
            <Counts keeper={keeper} />
          </section>
          <Sheet className="relative px-5 lg:overflow-y-auto lg:rounded-b-none lg:p-9">
            <QuestionView
              key={question.id}
              keeper={keeper}
              question={question}
            />
            <footer className="mt-auto flex items-center gap-5 pt-6 pb-6 lg:flex-row-reverse lg:justify-between">
              {keeper.current < paper.length - 1 ? (
                <Button
                  className="flex-1 lg:max-w-60"
                  onClick={() => open(keeper.current + 1)}
                >
                  السؤال التالي
                </Button>
              ) : (
                <Button
                  className="flex-1 lg:max-w-60"
                  onClick={() => setHandingIn(true)}
                >
                  تسليم الامتحان
                </Button>
              )}
              {keeper.current > 0 && (
                <Button
                  variant="quiet"
                  className="self-center"
                  onClick={() => open(keeper.current - 1)}
                >
                  السؤال السابق
                </Button>
              )}
            </footer>
            {watermark && <Watermark code={watermark} />}
          </Sheet>
        </div>
      )}
    </Sky>
  )
}

/** For as long as the fault is open (D130). */
function Fault() {
  return (
    <p
      data-fault
      className="rounded-task bg-info-tint px-3.5 py-2.5 text-body text-info"
    >
      عندنا عطل في المنصة، فالوقت متوقّف الآن. لا ينقص من وقتك شيء، ويعود العدّ
      عندما ينتهي العطل.
    </p>
  )
}

function QuestionView({
  keeper,
  question,
}: {
  keeper: ExamKeeper
  question: ExamQuestion
}) {
  const { option, saving, marked } = keeper.under(question.id)
  return (
    <div data-question={question.id} className="flex flex-col gap-5">
      <div className="flex items-center justify-between gap-3">
        <p className="text-meta text-ink-secondary">
          ضع دائرة حول رمز الإجابة الصحيحة
        </p>
        <Button
          variant="quiet"
          aria-pressed={marked}
          className="flex-none gap-2 self-center"
          onClick={() => keeper.mark(question.id)}
        >
          <Flag className={marked ? "text-warning" : undefined} />
          {marked ? "معلّم للمراجعة" : "علّم للمراجعة"}
        </Button>
      </div>
      <div id="question" className="flex flex-col gap-3">
        <ExamText text={question.text} className="text-question" />
        <ExamFigure figure={question.figure} />
      </div>
      <fieldset aria-labelledby="question" className="flex flex-col gap-4">
        {question.options.map(({ id, text }, index) => (
          <OptionButton
            key={id}
            letter={LETTERS[index]}
            text={text}
            state={option === id ? "selected" : "idle"}
            aria-pressed={option === id}
            onClick={() => keeper.choose(question.id, id)}
          />
        ))}
      </fieldset>
      <p
        role="status"
        data-saving={saving}
        className="flex min-h-6 items-center gap-1.5 text-meta text-ink-secondary"
      >
        {saving === "saved" && (
          <>
            <svg
              aria-hidden="true"
              width="20"
              height="20"
              viewBox="0 0 24 24"
              fill="none"
              stroke="currentColor"
              strokeWidth="2"
              strokeLinecap="round"
              strokeLinejoin="round"
            >
              <path d="M5 12.500l4.500 4.500L19 7.500" />
            </svg>
            حُفظ اختيارك
          </>
        )}
        {saving === "saving" && "جارٍ حفظ اختيارك… لم يُحفظ بعد."}
      </p>
    </div>
  )
}

type Numbers = { keeper: ExamKeeper; open: (index: number) => void }

/** The number panel (D132): the letter chosen, and the mark, both at once. */
function Strip({ keeper, open }: Numbers) {
  const here = useRef<HTMLButtonElement>(null)
  const { current } = keeper
  // biome-ignore lint/correctness/useExhaustiveDependencies: the button moves with the question.
  useEffect(() => {
    here.current?.scrollIntoView({ block: "nearest", inline: "center" })
  }, [current])
  return (
    <div className="flex overflow-x-auto px-2.5 pt-2 pb-1.5 lg:grid lg:grid-cols-5 lg:gap-y-3 lg:px-0">
      {keeper.attempt?.questions.map(({ id, options }, index) => {
        const { option, marked } = keeper.under(id)
        const letter = LETTERS[options.findIndex((one) => one.id === option)]
        const now = index === current
        return (
          <button
            key={id}
            ref={now ? here : undefined}
            type="button"
            aria-current={now ? "step" : undefined}
            aria-label={nameOf(index, !!option, marked)}
            onClick={() => open(index)}
            className={cn(
              "flex min-h-15 w-[14.28%] min-w-12 flex-none flex-col items-center gap-1 rounded-task pt-1 pb-2 lg:w-auto",
              now && "bg-surface font-bold text-brand-link",
            )}
          >
            <span className="text-meta">{index + 1}</span>
            <Circle answered={!!option} marked={marked}>
              {letter}
            </Circle>
          </button>
        )
      })}
    </div>
  )
}

const nameOf = (index: number, answered: boolean, marked: boolean) =>
  [`السؤال ${index + 1}`, answered ? "مُجاب" : "فارغ", marked && "معلّم للمراجعة"]
    .filter(Boolean)
    .join("، ")

function Circle({
  answered,
  marked,
  children,
}: {
  answered: boolean
  marked: boolean
  children?: React.ReactNode
}) {
  return (
    <span
      className={cn(
        "relative grid size-8.5 place-items-center rounded-full text-section font-bold",
        answered ? "bg-brand text-on-brand" : "border-2 border-control",
      )}
    >
      {children}
      {marked && (
        <span className="absolute -end-2.5 -top-2 grid size-5.5 place-items-center rounded-full bg-warning-tint text-warning">
          <Flag className="size-3.5" />
        </span>
      )}
    </span>
  )
}

function countsOf(keeper: ExamKeeper) {
  const all = (keeper.attempt?.questions ?? []).map(({ id }) =>
    keeper.under(id),
  )
  const answered = all.filter(({ option }) => option).length
  return {
    answered,
    blank: all.length - answered,
    marked: all.filter(({ marked }) => marked).length,
  }
}

function Counts({ keeper }: { keeper: ExamKeeper }) {
  const { answered, blank, marked } = countsOf(keeper)
  const item = "flex items-center gap-1.5"
  return (
    <p className="flex items-center justify-between px-5 pb-3.5 text-meta lg:mt-3 lg:border-t lg:border-brand-line lg:px-0 lg:pt-3">
      <span data-count="answered" className={item}>
        <span aria-hidden="true" className="size-3.5 rounded-full bg-brand" />
        {answered} مُجابة
      </span>
      <span data-count="blank" className={item}>
        <span
          aria-hidden="true"
          className="size-3.5 rounded-full border-2 border-control"
        />
        {blank} فارغة
      </span>
      <span data-count="marked" className={item}>
        <Flag className="size-4 text-warning" />
        {marked} للمراجعة
      </span>
    </p>
  )
}

// --- submitting -------------------------------------------------------------

/** Before «تسليم»: what is blank and what is marked, and the way back (D132). */
function Summary({ keeper, open, back }: Numbers & { back: () => void }) {
  const { answered, blank, marked } = countsOf(keeper)
  const row =
    "flex min-h-13 items-center gap-3.5 border-b border-border text-question last:border-0"
  return (
    <div className="flex flex-1 flex-col pt-4 lg:items-center lg:px-6 lg:pb-6">
      <Sheet className="w-full px-5 pb-6 lg:max-w-160 lg:flex-none">
        <div>
          <p data-count="blank" className={row}>
            <span
              aria-hidden="true"
              className="size-5 flex-none rounded-full border-2 border-control"
            />
            {blank === 0 ? "لا أسئلة فارغة" : `فارغة: ${questionsOf(blank)}`}
          </p>
          <p data-count="marked" className={row}>
            <Flag className="size-5 text-warning" />
            {marked === 0
              ? "لا أسئلة معلّمة للمراجعة"
              : `معلّمة للمراجعة: ${questionsOf(marked)}`}
          </p>
          <p data-count="answered" className={row}>
            <span
              aria-hidden="true"
              className="size-5 flex-none rounded-full bg-brand"
            />
            {answered === 0
              ? "لم تُجب عن أي سؤال"
              : `مُجابة: ${questionsOf(answered)}`}
          </p>
        </div>
        <p className="pt-5 pb-3 text-meta text-ink-secondary">
          اضغط رقم السؤال لترجع إليه
        </p>
        <div className="grid grid-cols-7 gap-y-3 lg:grid-cols-10">
          {keeper.attempt?.questions.map(({ id }, index) => {
            const { option, marked } = keeper.under(id)
            return (
              <button
                key={id}
                type="button"
                aria-label={nameOf(index, !!option, marked)}
                onClick={() => open(index)}
                className="grid min-h-11 min-w-11 place-items-center rounded-chip"
              >
                <Circle answered={!!option} marked={marked}>
                  {index + 1}
                </Circle>
              </button>
            )
          })}
        </div>
        <div className="mt-auto flex flex-col gap-3 pt-9">
          <p className="text-center text-body">
            لا يمكنك تغيير إجاباتك بعد التسليم.
          </p>
          <p role="status" className="text-center text-meta">
            {keeper.submitting &&
              (keeper.unsaved > 0
                ? "نحفظ آخر اختياراتك أولًا…"
                : "نتحقّق من وصول التسليم…")}
          </p>
          <Button
            aria-disabled={keeper.submitting}
            onClick={() => keeper.submit()}
          >
            أكّد التسليم
          </Button>
          {!keeper.submitting && (
            <Button variant="quiet" className="self-center" onClick={back}>
              ارجع للأسئلة
            </Button>
          )}
        </div>
      </Sheet>
    </div>
  )
}

const number = ({ receipt_id }: Receipt) => receipt_id.slice(0, 8).toUpperCase()

/** The one receipt (D130). The result opens from here (D134). */
function HandedIn({
  keeper,
  receipt,
}: {
  keeper: ExamKeeper
  receipt: Receipt
}) {
  const timeUp = receipt.submitted_by === "time"
  return (
    <div data-receipt={receipt.receipt_id} className="flex flex-col gap-3">
      <h1 className="text-title">
        {timeUp ? "انتهى وقت الامتحان" : "سُلّم امتحانك"}
      </h1>
      <p role="status" className="text-body">
        {timeUp
          ? "سُلّمت آخر إجاباتك المحفوظة تلقائيًا عند انتهاء الوقت. أي اختيار لم يظهر تحته «حُفظ اختيارك» لم يُحتسب."
          : "وصلت إجاباتك، وهذا إيصال التسليم."}
      </p>
      {keeper.tooLate && (
        <p
          data-too-late
          className="rounded-task bg-warning-tint px-3.5 py-2.5 text-body text-warning"
        >
          وصل آخر اختيار لك بعد التسليم، فلم يُحتسب.
        </p>
      )}
      <dl className="grid grid-cols-[auto_1fr] gap-x-5 gap-y-1.5 rounded-task bg-brand-tint px-3.5 py-3 text-body">
        <dt>رقم الإيصال</dt>
        <dd>
          <bdi dir="ltr">{number(receipt)}</bdi>
        </dd>
        <dt>وقت التسليم</dt>
        <dd>{dayAndTime(receipt.submitted_at)}</dd>
        <dt>إجابات مسلّمة</dt>
        <dd>
          {receipt.answered} من&nbsp;{receipt.question_count}
        </dd>
      </dl>
      <Button
        asChild
        className="mt-3 grid place-items-center lg:min-w-60 lg:self-start"
      >
        <Link to="/result/$attemptId" params={{ attemptId: keeper.id }}>
          افتح النتيجة
        </Link>
      </Button>
    </div>
  )
}

// --- when the paper is hidden -----------------------------------------------

/** D122, D130: nothing of the paper while the connection is lost. */
function Lost({ keeper }: { keeper: ExamKeeper }) {
  useTick()
  const { left } = keeper
  const over = left?.time === 0
  const stopped = !!left && left.allowance > 0 && !over
  return (
    <div
      data-lost={over ? "over" : stopped ? "stopped" : "running"}
      className="flex flex-col gap-3"
    >
      <h1 className="text-title">
        {keeper.submitting ? "نتحقّق من وصول التسليم" : "انقطع الاتصال"}
      </h1>
      <p role="alert" className="text-body">
        {keeper.submitting
          ? "انقطع الاتصال لحظة التسليم. عند عودته نعرض لك الإيصال إذا وصل التسليم، أو ترجع إلى امتحانك إذا بقي وقت."
          : "حجبنا الورقة حتى يعود الاتصال. إجاباتك المحفوظة في أمان، وترجع إلى المحاولة نفسها."}
      </p>
      {left && keeper.fault && <Fault />}
      {left && !keeper.fault && (
        <p
          className={cn(
            "rounded-task px-3.5 py-2.5 text-body",
            stopped ? "bg-info-tint text-info" : "bg-warning-tint text-warning",
          )}
        >
          {over ? (
            "انتهى وقت الامتحان. تُسلَّم آخر إجاباتك المحفوظة تلقائيًا، وترى حالة التسليم عند عودة الاتصال."
          ) : stopped ? (
            <>
              الوقت متوقّف الآن. بقي من مهلة الانقطاع{" "}
              <time dir="ltr" data-allowance className="font-bold tabular-nums">
                {timeLeft(left.allowance)}
              </time>
              ، وهي للامتحان كله ولا تتجدّد.
            </>
          ) : keeper.countedBySchool ? (
            "هذا امتحان مدرسي محسوب، فالوقت مستمر أثناء الانقطاع."
          ) : (
            "انتهت مهلة الانقطاع، فالوقت مستمر الآن."
          )}
        </p>
      )}
      <p className="text-meta text-ink-secondary">
        نحاول الاتصال تلقائيًا. لا تغلق الصفحة.
      </p>
    </div>
  )
}

function Elsewhere({
  keeper,
  phase: { answered, savedAt },
}: {
  keeper: ExamKeeper
  phase: Extract<Phase, { is: "elsewhere" }>
}) {
  const queryClient = useQueryClient()
  const [noPlace, setNoPlace] = useState(false)
  return (
    <div data-elsewhere className="flex flex-col gap-3">
      <h1 className="text-title">امتحانك مفتوح على جهاز آخر</h1>
      <p className="text-body">
        تستطيع أن تكمله من هذا الجهاز: المحاولة نفسها والوقت المتبقي نفسه. لا
        يُضاف وقت للانتقال، ولا يقبل الجهاز الآخر إجابات بعده.
      </p>
      <p className="rounded-task bg-info-tint px-3.5 py-2.5 text-body text-info">
        {savedAt
          ? `المحفوظ حتى الآن: ${answered === 1 ? "إجابة واحدة" : `${answered} من الإجابات`}، آخرها ${dayAndTime(savedAt)}. ما لم يُحفظ على الجهاز الآخر لا ينتقل.`
          : "لا إجابات محفوظة حتى الآن. ما لم يُحفظ على الجهاز الآخر لا ينتقل."}
      </p>
      <PasswordCheck
        autoFocus={false}
        hint="اكتبها للتحقّق أنك صاحب الحساب."
        label="أكمل الامتحان من هذا الجهاز"
        busyLabel="جارٍ النقل…"
        confirm={(password) => keeper.moveHere(password)}
        onDone={() => {
          // Study came here with the exam.
          studyStop.set(undefined)
          resumeWork()
          for (const { queryKey } of [studyQuery, devicesQuery, sessionsQuery])
            queryClient.invalidateQueries({ queryKey })
        }}
        onRefused={({ code }) => setNoPlace(code === "device_not_registered")}
      />
      {noPlace && (
        <Button asChild variant="quiet">
          <Link to="/devices">افتح أجهزتي</Link>
        </Button>
      )}
      <Button asChild variant="quiet">
        <Link to="/exams">ارجع إلى امتحاناتي</Link>
      </Button>
    </div>
  )
}
