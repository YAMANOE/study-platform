import { useRef, useState } from "react"

import { Icon } from "@/components/app/icon"
import { Over } from "@/components/app/over"
import { Card } from "@/components/app/page"
import { Columns, LeadCard } from "@/components/exam/columns"
import { Sign } from "@/components/exam/icon"
import { countsOf, EndsAt, nameOf, TimeLeft } from "@/components/exam/paper"
import { ExamText } from "@/components/exam/question"
import { questions as questionsOf } from "@/components/exam/words"
import type { ExamQuestion } from "@/lib/api"
import { type ExamKeeper, LETTERS } from "@/lib/exam"
import { cn } from "@/lib/utils"

/** Before «سلّم»: what is blank and what is marked, and the way back (D132). */
export function HandingIn({
  keeper,
  over,
  open: goTo,
  back,
}: {
  keeper: ExamKeeper
  over: React.ReactNode
  open: (index: number) => void
  back: () => void
}) {
  const [asked, setAsked] = useState(false)
  // Handed in and not yet answered: there is nothing to go back to and change.
  const open = (index: number) => !keeper.submitting && goTo(index)
  const hand = useRef<HTMLButtonElement>(null)
  const { all, answered, blank, marked } = countsOf(keeper)
  const paper = (keeper.attempt?.questions ?? []).map((question, index) => ({
    question,
    index,
    ...keeper.under(question.id),
  }))
  const close = () => {
    setAsked(false)
    hand.current?.focus({ preventScroll: true })
  }
  const list = (name: string, of: typeof paper) =>
    of.length > 0 && (
      <Card>
        <h2>{name}</h2>
        <ul className="mt-1">
          {of.map(({ question, index }) => (
            <li key={question.id}>
              <Row {...{ question, index }} onOpen={() => open(index)} />
            </li>
          ))}
        </ul>
      </Card>
    )

  return (
    <>
      <Columns
        label="التسليم"
        lead={
          <LeadCard
            state={`أجبت عن ${answered} من ${all}`}
            title={blank ? `${questionsOf(blank)} بلا إجابة` : "أجبت عن كلها"}
            about={
              marked
                ? `معلّمة للمراجعة: ${questionsOf(marked)}`
                : "لا أسئلة معلّمة للمراجعة"
            }
            more={
              <>
                <TimeLeft keeper={keeper} />، <EndsAt keeper={keeper} />
              </>
            }
            note={
              <span role="status">
                {keeper.submitting &&
                  (keeper.unsaved > 0
                    ? "نحفظ آخر اختياراتك أولًا…"
                    : "نتحقّق من وصول التسليم…")}
              </span>
            }
          >
            <button
              ref={hand}
              type="button"
              className="app-key app-key-main"
              aria-haspopup="dialog"
              aria-disabled={keeper.submitting}
              onClick={() => !keeper.submitting && setAsked(true)}
            >
              سلّم الامتحان
            </button>
            <button
              type="button"
              className="app-key"
              aria-disabled={keeper.submitting}
              onClick={() => !keeper.submitting && back()}
            >
              ارجع للأسئلة
            </button>
          </LeadCard>
        }
      >
        {over}
        {list(
          "بلا إجابة",
          paper.filter(({ option }) => !option),
        )}
        {list(
          "علّمتها للمراجعة",
          paper.filter(({ marked }) => marked),
        )}
        <Card>
          <h2>ورقة إجاباتك</h2>
          <p className="app-soft">اضغط رقم السؤال لترجع إليه.</p>
          <div className="xm-bubbles">
            {paper.map(({ question, index, option, marked }) => {
              const letter =
                LETTERS[question.options.findIndex(({ id }) => id === option)]
              return (
                <button
                  key={question.id}
                  type="button"
                  aria-label={nameOf(
                    index,
                    letter ? `اختيارك ${letter}` : "فارغ",
                    marked,
                  )}
                  className={cn("xm-bubble", letter && "xm-bubble-on")}
                  onClick={() => open(index)}
                >
                  <span className="app-t14">{index + 1}</span>
                  <i>{letter}</i>
                  {marked && <Sign name="mark" size={12} className="xm-flag" />}
                </button>
              )
            })}
          </div>
        </Card>
      </Columns>
      {asked && (
        <Confirm
          blank={blank}
          onNo={close}
          onYes={() => {
            close()
            keeper.submit()
          }}
        />
      )}
    </>
  )
}

function Row({
  question,
  index,
  onOpen,
}: {
  question: ExamQuestion
  index: number
  onOpen: () => void
}) {
  return (
    <button type="button" className="xm-back-row" onClick={onOpen}>
      <b className="xm-number">
        <span className="sr-only">ارجع إلى السؤال </span>
        {index + 1}
      </b>
      <ExamText text={question.text} className="min-w-0" />
      <Icon name="next" className="app-soft" />
    </button>
  )
}

/** One clear yes. The first key in reach is «ليس بعد». */
function Confirm({
  blank,
  onYes,
  onNo,
}: {
  blank: number
  onYes: () => void
  onNo: () => void
}) {
  return (
    <Over
      label="sure"
      about="sure-why"
      role="alertdialog"
      className="fr-set xm-sure"
      onClose={onNo}
    >
      {(close) => (
        <>
          <h2 id="sure">
            {blank
              ? `تسلّم الآن و${questionsOf(blank)} بلا إجابة؟`
              : "تسلّم الامتحان الآن؟"}
          </h2>
          <p id="sure-why" className="app-soft">
            لا يمكنك تغيير إجاباتك بعد التسليم.
          </p>
          <div className="app-keys">
            <button
              type="button"
              className="app-key app-key-main"
              onClick={onYes}
            >
              سلّم الآن
            </button>
            <button
              type="button"
              data-close
              className="app-key"
              onClick={close}
            >
              ليس بعد
            </button>
          </div>
        </>
      )}
    </Over>
  )
}
