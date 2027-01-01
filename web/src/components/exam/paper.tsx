import { useQuery, useQueryClient } from "@tanstack/react-query"
import { Link } from "@tanstack/react-router"
import { useEffect, useRef, useState, useSyncExternalStore } from "react"

import { Icon } from "@/components/app/icon"
import { Card } from "@/components/app/page"
import { useSmall } from "@/components/app/small"
import { Choices, Facts } from "@/components/exam/choices"
import { CodeMark } from "@/components/exam/code-mark"
import { Alone, Columns, LeadCard } from "@/components/exam/columns"
import { Draft } from "@/components/exam/draft"
import { HandingIn } from "@/components/exam/handing-in"
import { Sign } from "@/components/exam/icon"
import { MoveHere } from "@/components/exam/move-here"
import { useTell } from "@/components/exam/not-ready"
import { ExamFigure, ExamText } from "@/components/exam/question"
import { Refused } from "@/components/exam/refused"
import {
  clockAt,
  marks,
  minutes,
  questions as questionsOf,
  replies,
  timeWords,
  typeOf,
} from "@/components/exam/words"
import { Locked } from "@/components/locked"
import "@/styles/exams.css"
import type { ExamQuestion, Receipt } from "@/lib/api"
import { type ExamKeeper, examsQuery, type Phase, timeLeft } from "@/lib/exam"
import { subjectStyle } from "@/lib/library"
import { setLook, useDark } from "@/lib/look"
import { meQuery } from "@/lib/student"
import { usePageTitle } from "@/lib/use-page-title"
import { cn } from "@/lib/utils"

const HANDED_IN = "سُلّم الامتحان"
/** From here on the paper says what happens at the end. */
const NEAR_MS = 5 * 60_000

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
  const elsewhere = useElsewhere(keeper)
  const title = keeper.title || elsewhere?.title || ""
  usePageTitle(title || "الامتحان")
  if (phase.is === "open") return <Paper {...{ keeper, watermark }} />
  const subject = keeper.subject || elsewhere?.subject || ""
  return (
    <Frame keeper={keeper} subject={subject} title={title}>
      <Title>{title || "الامتحان"}</Title>
      <Instead phase={phase} keeper={keeper} />
    </Frame>
  )
}

/** The frame of a running exam: no tabs and no assistant. */
function Frame({
  keeper,
  subject,
  title,
  children,
}: {
  keeper: ExamKeeper
  subject: string
  title: string
  children: React.ReactNode
}) {
  const { data: me } = useQuery({ ...meQuery, enabled: false })
  const small = useSmall()
  const dark = useDark()
  return (
    <div className="app-root xm-root" data-phase={keeper.phase.is}>
      <header className="app-top">
        <p className="xm-name">
          {subject && (
            <>
              <i
                aria-hidden="true"
                className="app-dot"
                style={{ background: subjectStyle(subject)["--subject-edge"] }}
              />
              <b>
                {subject}، {title}
              </b>
            </>
          )}
        </p>
        <div className="xm-who">
          {small
            ? keeper.phase.is === "open" && (
                <p>
                  <TimeLeft keeper={keeper} />
                </p>
              )
            : me && (
                <p>
                  <span aria-hidden="true" className="app-initial">
                    {[...me.name][0]}
                  </span>
                  <bdi>{me.name}</bdi>
                </p>
              )}
          <button
            type="button"
            aria-label="بدّل المظهر"
            title="بدّل المظهر"
            onClick={() => setLook(dark ? "light" : "dark")}
            className="app-square"
          >
            <Icon name={dark ? "sun" : "moon"} size={20} />
          </button>
        </div>
      </header>
      {children}
    </div>
  )
}

function Title({
  children,
  tools,
  titleRef,
}: {
  children: React.ReactNode
  tools?: React.ReactNode
  titleRef?: React.Ref<HTMLHeadingElement>
}) {
  return (
    <div className="app-title xm-title">
      <h1 ref={titleRef} tabIndex={-1}>
        {children}
      </h1>
      {tools}
    </div>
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
      return (
        <Alone>
          <Locked lock={phase.lock} title="هذا الامتحان مقفل" />
        </Alone>
      )
    case "refused":
      return (
        <Alone>
          <Refused error={phase.error} level={2} />
        </Alone>
      )
    default:
      return (
        <Alone>
          <p role="status">نجهّز الورقة</p>
        </Alone>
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

/** In minutes on the screen; to the second for whoever reads the page. */
export function TimeLeft({ keeper }: { keeper: ExamKeeper }) {
  useTick()
  const { left } = keeper
  if (!left) return null
  return (
    <time data-time-left={timeLeft(left.time)} role="timer">
      {timeWords(left.time)}
    </time>
  )
}

/** «ينتهي عند 17:01», or that the clock stands still. */
export function EndsAt({ keeper }: { keeper: ExamKeeper }) {
  useTick()
  const { endsAt } = keeper
  return endsAt ? `ينتهي عند ${clockAt(endsAt)}` : "الوقت واقف الآن"
}

// --- the paper --------------------------------------------------------------

export function countsOf(keeper: ExamKeeper) {
  const all = (keeper.attempt?.questions ?? []).map(({ id }) =>
    keeper.under(id),
  )
  const answered = all.filter(({ option }) => option).length
  return {
    all: all.length,
    answered,
    blank: all.length - answered,
    marked: all.filter(({ marked }) => marked).length,
  }
}

function Paper({
  keeper,
  watermark,
}: {
  keeper: ExamKeeper
  watermark?: string | null
}) {
  const [handingIn, setHandingIn] = useState(false)
  const [listed, setListed] = useState(false)
  const small = useSmall()
  const paper = keeper.attempt?.questions ?? []
  const question = paper[keeper.current]
  const title = useRef<HTMLHeadingElement>(null)
  const list = useRef<HTMLButtonElement>(null)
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
    setListed(false)
    setHandingIn(false)
  }
  const review = () => {
    setListed(false)
    setHandingIn(true)
  }
  const { all, answered } = countsOf(keeper)
  const last = keeper.current === all - 1
  const numbers = <Numbers keeper={keeper} open={open} />
  const over = <Over keeper={keeper} />
  const turns = (
    <>
      <button
        type="button"
        className="app-key app-key-main"
        onClick={() => (last ? review() : open(keeper.current + 1))}
      >
        {last ? "راجع وسلّم" : "السؤال التالي"}
      </button>
      <button
        type="button"
        aria-label="السؤال السابق"
        aria-disabled={keeper.current === 0}
        className="app-key"
        onClick={() => keeper.current > 0 && open(keeper.current - 1)}
      >
        <Sign name="before" />
        السؤال السابق
      </button>
    </>
  )

  if (handingIn)
    return (
      <Frame keeper={keeper} subject={keeper.subject} title={keeper.title}>
        <Title titleRef={title}>قبل التسليم</Title>
        <HandingIn
          keeper={keeper}
          over={over}
          open={open}
          back={() => setHandingIn(false)}
        />
      </Frame>
    )
  return (
    <Frame keeper={keeper} subject={keeper.subject} title={keeper.title}>
      <Title
        titleRef={title}
        tools={
          small ? (
            <button
              ref={list}
              type="button"
              className="app-key"
              aria-expanded={listed}
              onClick={() => setListed(true)}
            >
              <Sign name="grid" />
              الأسئلة
            </button>
          ) : (
            <button type="button" className="app-key" onClick={review}>
              راجع وسلّم
            </button>
          )
        }
      >
        السؤال {keeper.current + 1} من&nbsp;{all}
      </Title>
      <Columns
        label="الوقت والأسئلة"
        data-paper
        lead={
          small ? (
            <div className="xm-turns">{turns}</div>
          ) : (
            <>
              <LeadCard
                state={typeOf({
                  kind: keeper.kind,
                  counted_by_school: keeper.countedBySchool,
                })}
                title={<TimeLeft keeper={keeper} />}
                about={<EndsAt keeper={keeper} />}
                more={`أجبت عن ${answered} من ${all}`}
              >
                {turns}
              </LeadCard>
              <Card>
                <h2>كل الأسئلة</h2>
                {numbers}
              </Card>
            </>
          )
        }
      >
        {over}
        <NearTheEnd keeper={keeper} open={open} />
        <Card>
          <QuestionView key={question.id} keeper={keeper} question={question} />
        </Card>
        <Draft
          key={`${question.id} draft`}
          keeper={keeper}
          question={question.id}
          open={!small}
        />
        {watermark && <CodeMark code={watermark} />}
      </Columns>
      {small && listed && (
        <List
          onClose={() => {
            setListed(false)
            list.current?.focus({ preventScroll: true })
          }}
        >
          {numbers}
          <button type="button" className="app-key mt-4" onClick={review}>
            راجع وسلّم
          </button>
        </List>
      )}
    </Frame>
  )
}

/** A phone: the numbers come over the paper when they are asked for. */
function List({
  onClose,
  children,
}: {
  onClose: () => void
  children: React.ReactNode
}) {
  const close = useRef<HTMLButtonElement>(null)
  useEffect(() => close.current?.focus({ preventScroll: true }), [])
  return (
    // biome-ignore lint/a11y/noStaticElementInteractions: Escape does what the button inside does.
    <div
      className="xm-list"
      onKeyDown={(event) => event.key === "Escape" && onClose()}
    >
      <div className="flex items-center justify-between">
        <h2 className="app-strong">كل الأسئلة</h2>
        <button
          ref={close}
          type="button"
          aria-label="أغلق الأسئلة"
          className="app-square -me-3"
          onClick={onClose}
        >
          <Sign name="no" size={24} />
        </button>
      </div>
      {children}
    </div>
  )
}

/** What stands over the question. Always there, so that it is heard to come. */
function Over({ keeper }: { keeper: ExamKeeper }) {
  return (
    <>
      <div role="status">
        {keeper.fault && (
          <p data-fault className="xm-over">
            عندنا عطل في المنصة، فالوقت متوقّف الآن. لا ينقص من وقتك شيء، ويعود
            العدّ عندما ينتهي العطل.
          </p>
        )}
      </div>
      {keeper.submitMissed && (
        <p role="alert" className="xm-over">
          لم يصل التسليم، وبقي وقت. إجاباتك المحفوظة كما هي، وتستطيع التسليم مرة
          ثانية.
        </p>
      )}
    </>
  )
}

type Open = (index: number) => void

/** The last five minutes: said once, without a colour that frightens. */
function NearTheEnd({ keeper, open }: { keeper: ExamKeeper; open: Open }) {
  useTick()
  const { left, endsAt } = keeper
  const near = !!left && left.time <= NEAR_MS && !!endsAt
  const { blank } = countsOf(keeper)
  const first = (keeper.attempt?.questions ?? []).findIndex(
    ({ id }) => !keeper.under(id).option,
  )
  return (
    <>
      <span role="status" className="sr-only">
        {near && "باقي 5 دقائق."}
      </span>
      {near && (
        <div data-near className="xm-over xm-over-key">
          <p>
            عند {clockAt(endsAt)} يُسلَّم الامتحان وحده بآخر ما حُفظ.{" "}
            {blank
              ? `بقي ${questionsOf(blank)} بلا إجابة.`
              : "أجبت عن كل الأسئلة."}
          </p>
          {blank > 0 && !(blank === 1 && first === keeper.current) && (
            <button
              type="button"
              className="app-quiet"
              onClick={() => open(first)}
            >
              أول سؤال فارغ
            </button>
          )}
        </div>
      )}
    </>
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
    <article data-question={question.id}>
      <div className="xm-question-head">
        <p className="app-soft">{marks(question.marks)}</p>
        <button
          type="button"
          aria-pressed={marked}
          className="app-act xm-mark"
          onClick={() => keeper.mark(question.id)}
        >
          <Sign name="mark" />
          {marked ? "معلّم للمراجعة" : "علّم للمراجعة"}
        </button>
      </div>
      <ExamText text={question.text} className="xm-question" />
      <ExamFigure figure={question.figure} className="xm-figure" />
      <p className="app-t14 app-soft xm-how">
        ضع دائرة حول رمز الإجابة الصحيحة.
      </p>
      <Choices
        options={question.options}
        look={(id) => ({ circled: option === id })}
        onChoose={(id) => keeper.choose(question.id, id)}
      />
      <p role="status" data-saving={saving} className="xm-saved">
        {saving === "saved" && "حُفظ اختيارك"}
        {saving === "saving" && "جارٍ الحفظ، لم يُحفظ بعد"}
      </p>
    </article>
  )
}

export const nameOf = (index: number, answer: string, marked: boolean) =>
  [`السؤال ${index + 1}`, answer, marked && "معلّم للمراجعة"]
    .filter(Boolean)
    .join("، ")

/** Every number of the paper (D132): answered and marked, both at once. */
function Numbers({ keeper, open }: { keeper: ExamKeeper; open: Open }) {
  const { answered, blank, marked } = countsOf(keeper)
  return (
    <>
      <fieldset aria-label="أرقام الأسئلة" className="xm-cells">
        {keeper.attempt?.questions.map(({ id }, index) => {
          const { option, marked } = keeper.under(id)
          return (
            <button
              key={id}
              type="button"
              aria-current={index === keeper.current ? "step" : undefined}
              aria-label={nameOf(index, option ? "مُجاب" : "فارغ", marked)}
              className={cn("xm-cell", option && "xm-cell-on")}
              onClick={() => open(index)}
            >
              {index + 1}
              {marked && <Sign name="mark" size={12} className="xm-flag" />}
            </button>
          )
        })}
      </fieldset>
      <p className="app-t14 app-soft xm-legend">
        <span data-count="answered">{answered} مُجابة</span>
        <span data-count="blank">{blank} فارغة</span>
        <span data-count="marked">{marked} للمراجعة</span>
      </p>
    </>
  )
}

// --- the receipt ------------------------------------------------------------

const number = ({ receipt_id }: Receipt) =>
  receipt_id.slice(0, 8).toUpperCase().replace(/^.{4}/, "$&-")

/** The one receipt (D130). The result opens from here (D134). */
function HandedIn({
  keeper,
  receipt,
}: {
  keeper: ExamKeeper
  receipt: Receipt
}) {
  const timeUp = receipt.submitted_by === "time"
  const at = clockAt(receipt.submitted_at)
  const count = `${receipt.answered} من ${receipt.question_count}`
  return (
    <Columns
      label="التسليم"
      data-receipt={receipt.receipt_id}
      data-by={receipt.submitted_by}
      lead={
        <div role="status">
          <LeadCard
            state={timeUp ? `انتهى الوقت عند ${at}` : `وصل التسليم عند ${at}`}
            title={HANDED_IN}
            about={`وصلت إجاباتك: ${count}`}
            more="النتيجة جاهزة"
          >
            <Link
              to="/result/$attemptId"
              params={{ attemptId: keeper.id }}
              className="app-key app-key-main"
            >
              افتح النتيجة
            </Link>
          </LeadCard>
        </div>
      }
    >
      <Card>
        <h2>إيصال التسليم</h2>
        <p className="app-soft">
          {timeUp
            ? "سُلّمت آخر إجاباتك المحفوظة وحدها عند انتهاء الوقت."
            : "وصلت إجاباتك، ولا تتغيّر بعد الآن."}
        </p>
        {keeper.tooLate && (
          <p data-too-late className="xm-over mt-4">
            وصل آخر اختيار لك بعد التسليم، فلم يُحتسب.
          </p>
        )}
        <dl className="xm-receipt">
          <div>
            <dt>الامتحان</dt>
            <dd>
              {keeper.subject}، {keeper.title}
            </dd>
          </div>
          <div>
            <dt>وقت التسليم</dt>
            <dd>{timeUp ? `${at}، عند انتهاء الوقت` : at}</dd>
          </div>
          <div>
            <dt>إجابات وصلت</dt>
            <dd>{count}</dd>
          </div>
          <div>
            <dt>رقم الإيصال</dt>
            <dd>
              <bdi dir="ltr">{number(receipt)}</bdi>
            </dd>
          </div>
        </dl>
      </Card>
    </Columns>
  )
}

// --- when the paper is hidden -----------------------------------------------

/** D122, D130: nothing of the paper while the connection is lost. */
function Lost({ keeper }: { keeper: ExamKeeper }) {
  useTick()
  const { tell, line } = useTell()
  const [trying, setTrying] = useState(false)
  const { left, submitting } = keeper
  const over = left?.time === 0
  const stopped = !!left && (left.allowance > 0 || keeper.fault) && !over
  const waiting = keeper.waiting.at(-1)
  const again = async () => {
    if (trying) return
    setTrying(true)
    if (!(await keeper.tryNow())) tell("لا اتصال بعد.")
    setTrying(false)
  }
  const end = left && <EndsAt keeper={keeper} />
  const why = !left
    ? undefined
    : keeper.fault
      ? "عطل في المنصة"
      : keeper.countedBySchool
        ? "امتحان مدرسي محسوب"
        : left.allowance > 0
          ? `بقي من مهلة الانقطاع ${minutes(Math.ceil(left.allowance / 60_000))}`
          : "انتهت مهلة الانقطاع"
  return (
    <>
      <Columns
        label="الاتصال"
        data-lost={over ? "over" : stopped ? "stopped" : "running"}
        data-allowance={left && timeLeft(left.allowance)}
        lead={
          <LeadCard
            {...(submitting
              ? {
                  state: "انقطع الاتصال لحظة التسليم",
                  title: "نتحقّق من وصوله",
                  about: "لا يُسلَّم الامتحان مرتين.",
                  more: <TimeLeft keeper={keeper} />,
                }
              : {
                  state: "انقطع الاتصال",
                  title: over
                    ? "انتهى الوقت"
                    : !left
                      ? "ننتظر عودته"
                      : stopped
                        ? "الوقت واقف"
                        : "الوقت مستمر",
                  about: over ? (
                    <span data-time-left="00:00">
                      يُسلَّم الامتحان وحده بما وصل
                    </span>
                  ) : (
                    <>
                      <TimeLeft keeper={keeper} />
                      {left && !stopped && <>، {end}</>}
                    </>
                  ),
                  more: why,
                })}
            note="نحاول وحدنا أيضًا. لا تغلق الصفحة."
          >
            <button
              type="button"
              className="app-key app-key-main"
              aria-disabled={trying}
              onClick={again}
            >
              {submitting ? "تحقّق الآن" : "جرّب الاتصال الآن"}
            </button>
          </LeadCard>
        }
      >
        <Card>
          {submitting ? (
            <>
              <h2 role="alert">ماذا يحدث الآن</h2>
              <Facts
                rows={[
                  ["إذا وصل التسليم", "يظهر لك إيصال واحد، ثم النتيجة."],
                  [
                    "إذا لم يصل وبقي وقت",
                    "ترجع إلى امتحانك كما تركته، وتسلّم مرة ثانية.",
                  ],
                  ["إذا انتهى الوقت", "يُسلَّم وحده بآخر إجاباتك المحفوظة."],
                ]}
              />
            </>
          ) : (
            <>
              <h2 role="alert">حجبنا الورقة حتى يعود الاتصال</h2>
              <p className="app-soft">
                ترجع وحدك إلى السؤال نفسه وبالخيارات نفسها.
              </p>
              <Facts
                rows={[
                  ...(left
                    ? [
                        [
                          replies(keeper.confirmedCount),
                          "وصلت قبل الانقطاع، ولا تضيع.",
                        ] as [string, string],
                      ]
                    : []),
                  ...(waiting
                    ? [
                        [
                          `آخر اختيار لك، في السؤال ${waiting}`,
                          "محفوظ على هذا الجهاز. يُرسل وحده حين يعود الاتصال.",
                        ] as [string, string],
                      ]
                    : []),
                  ...(left && !over
                    ? [
                        [
                          stopped ? "الوقت واقف الآن" : "الوقت مستمر الآن",
                          keeper.fault
                            ? "لا ينقص من وقتك شيء حتى ينتهي العطل."
                            : keeper.countedBySchool
                              ? "هذا امتحان مدرسي محسوب، فلا مهلة للانقطاع."
                              : stopped
                                ? "حتى 5 دقائق للامتحان كله، ولا تتجدّد. بعدها يستمر."
                                : "انتهت الدقائق الخمس المخصّصة للانقطاع.",
                        ] as [string, string],
                      ]
                    : []),
                  [
                    "إذا انتهى الوقت قبل أن يعود الاتصال",
                    "يُسلَّم الامتحان وحده بالإجابات التي وصلت.",
                  ],
                ]}
              />
            </>
          )}
        </Card>
      </Columns>
      {line}
    </>
  )
}

/** What the list knows of the exam, while this device may not read the paper. */
function useElsewhere(keeper: ExamKeeper) {
  const { data } = useQuery({
    ...examsQuery,
    enabled: keeper.phase.is === "elsewhere",
    staleTime: 0,
    refetchInterval: 30_000,
  })
  return data?.find(({ attempt }) => attempt?.id === keeper.id)
}

function Elsewhere({
  keeper,
  phase: { answered },
}: {
  keeper: ExamKeeper
  phase: Extract<Phase, { is: "elsewhere" }>
}) {
  const queryClient = useQueryClient()
  const running = useElsewhere(keeper)?.attempt?.running
  return (
    <Columns
      label="جهاز آخر"
      data-elsewhere
      lead={
        <>
          <LeadCard
            state="امتحانك مفتوح على جهاز آخر"
            title="أكمل من هنا"
            about={running ? timeWords(running.remaining_ms) : "\u00a0"}
            more={
              running?.stopped_by_fault
                ? "والوقت واقف الآن"
                : "والوقت محسوب الآن"
            }
          />
          <Card>
            <MoveHere
              confirm={(password) => keeper.moveHere(password)}
              onDone={() => queryClient.invalidateQueries(examsQuery)}
            />
          </Card>
        </>
      }
    >
      <Card>
        <h2>إذا تعطّل جهازك أو تركته</h2>
        <Facts
          rows={[
            [
              "المحاولة نفسها",
              answered > 0
                ? `الأسئلة نفسها، و${replies(answered)} ${ENDING(answered)}. ما لم يُحفظ على الجهاز الأول لا ينتقل.`
                : "الأسئلة نفسها، ولا إجابات محفوظة حتى الآن. ما لم يُحفظ على الجهاز الأول لا ينتقل.",
            ],
            ["الجهاز الأول يتوقف", "لا يقبل إجابات بعد أن تكمل من هنا."],
            [
              "لا يُضاف وقت",
              running && !running.stopped_by_fault
                ? `ينتهي الامتحان عند ${clockAt(running.ends_at)} كما كان.`
                : "ينتهي الامتحان في وقته كما كان.",
            ],
          ]}
        />
        <Link to="/exams" className="app-quiet">
          ارجع إلى امتحاناتي
        </Link>
      </Card>
    </Columns>
  )
}
const ENDING = (count: number) => (count === 2 ? "محفوظتان" : "محفوظة")
