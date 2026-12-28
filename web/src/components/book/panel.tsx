import { useEffect, useRef, useState } from "react"

import { PageRegion, PrintedRegion } from "@/components/book/page-image"
import { RichText } from "@/components/rich-text"
import { Button } from "@/components/ui/button"
import type { BookElement, Box } from "@/lib/api"
import {
  elementKey,
  type Placed,
  partName,
  type Reading,
  type Spot,
} from "@/lib/library"
import { cn } from "@/lib/utils"

type PanelProps = {
  spot: Spot
  reading: Reading
  /** Whether the pages beside this one are still on their way. */
  waiting: boolean
  onOpen: (id: string) => void
}

/** What opens under a spot, in its place on the page. */
export function Panel({
  id,
  subject,
  onClose,
  ...props
}: PanelProps & { id: string; subject: string; onClose: () => void }) {
  const { spot, reading } = props
  const heading = useRef<HTMLHeadingElement>(null)
  // The keyboard and the screen reader follow the student into the panel.
  useEffect(() => heading.current?.focus({ preventScroll: true }), [])
  const element = reading.get(spot.id)?.element

  return (
    // biome-ignore lint/a11y/noStaticElementInteractions: Escape closes it from anywhere inside; the close button does the same.
    <div
      id={id}
      data-panel={spot.kind}
      onKeyDown={(event) => event.key === "Escape" && onClose()}
      className="overflow-hidden rounded-button border-2 border-brand bg-surface"
    >
      <div className="flex items-center gap-3 bg-brand-tint py-1.5 ps-4 pe-1.5">
        <h2
          ref={heading}
          tabIndex={-1}
          className="min-w-0 flex-1 text-section outline-none"
        >
          {spot.kind === "part" && element ? (
            <RichText text={partName(element)} fallback={spot.name} />
          ) : (
            <span className={cn("rounded-chip px-2.5 py-1", subject)}>
              {spot.name}
            </span>
          )}
        </h2>
        <button
          type="button"
          aria-label="إغلاق"
          onClick={onClose}
          className="grid size-11 flex-none place-items-center rounded-full text-brand-link active:text-brand-pressed"
        >
          <Chevron className="rotate-180" />
        </button>
      </div>
      <div className="flex flex-col gap-4 p-3.5 lg:p-5">
        {spot.kind === "part" ? (
          <PartPanel {...props} />
        ) : spot.kind === "example" ? (
          <ExamplePanel {...props} />
        ) : (
          <PracticePanel {...props} />
        )}
      </div>
    </div>
  )
}

function ExamplePanel(props: PanelProps) {
  const { spot, reading, waiting, onOpen } = props
  const [view, setView] = useState<"steps" | "video" | "sheet">("steps")
  const steps = reading.steps(spot.id)
  const questions = reading.questions(spot.id)

  if (questions.length > 0) {
    return (
      <>
        <Statement {...props} />
        <ul className="flex flex-col">
          {questions.map(({ element, page }) => (
            <li key={element.id} className="border-t border-border">
              <button
                type="button"
                onClick={() => onOpen(element.id)}
                className="flex min-h-14 w-full items-center gap-3 rounded-chip py-1.5 text-start"
              >
                <span className="flex-none text-section text-brand-link">
                  السؤال {element.number}
                </span>
                <span className="min-w-0 flex-1 text-body">
                  <Printed placed={{ element, page }} />
                </span>
                {page !== reading.page && (
                  <span className="flex-none text-meta text-ink-secondary">
                    صفحة&nbsp;{page.printed_page_number ?? page.page}
                  </span>
                )}
                <Chevron className="flex-none text-brand-link" />
              </button>
            </li>
          ))}
        </ul>
      </>
    )
  }

  return (
    <>
      <Statement {...props} />
      <Choice
        title="الشرح التفاعلي"
        about="الحل خطوة خطوة على السبورة"
        icon="M4 5h16v10H4zM12 15v2M9 20l3-3 3 3M8 9h5M8 12h8"
        open={view === "steps"}
        onClick={() => setView("steps")}
      />
      {/* Hidden and not removed: the student comes back to the same step. */}
      <div hidden={view !== "steps"}>
        {waiting ? (
          <p role="status" className="text-body">
            جارٍ التحميل…
          </p>
        ) : steps.length > 0 ? (
          <Steps
            steps={steps}
            result={reading.result(spot.id)}
            onSolveAlone={() => setView("sheet")}
          />
        ) : (
          <p className="text-body">لم يُجهَّز شرح هذا المثال بعد.</p>
        )}
      </div>
      {view === "sheet" && <Sheet title="حلّ لحالك" />}
      <Choice
        title="فيديو الشرح"
        about="مدرّس المادة بصوته وسبورته"
        icon="M8 5.500v13l10.500-6.500z"
        open={view === "video"}
        onClick={() => setView("video")}
      />
      {view === "video" && (
        <p className="grid min-h-40 place-items-center rounded-task bg-brand-tint p-4 text-center text-body">
          هذا مكان الفيديو، ولم يُسجّل بعد.
        </p>
      )}
    </>
  )
}

/** The book's own steps, one more with every «متابعة». */
function Steps({
  steps,
  result,
  onSolveAlone,
}: {
  steps: Placed[]
  result?: Placed
  onSolveAlone: () => void
}) {
  const [shown, setShown] = useState(1)
  const last = useRef<HTMLLIElement>(null)
  const ended = shown >= steps.length

  useEffect(() => {
    // Only as far as needed, and clear of the tab bar at the bottom.
    if (shown > 1) last.current?.scrollIntoView({ block: "nearest" })
  }, [shown])

  return (
    <div className="flex flex-col gap-4">
      <ol
        aria-live="polite"
        className="flex flex-col divide-y divide-brand-line overflow-hidden rounded-task border border-brand-line bg-squares"
      >
        {steps.slice(0, shown).map(({ element, page }, index) => (
          <li
            key={element.id}
            ref={index === shown - 1 ? last : undefined}
            data-step
            className="flex scroll-mb-44 flex-col gap-1 px-3.5 py-3"
          >
            {element.reason && !element.unresolved && (
              <RichText
                text={element.reason}
                // The step's own region, further down, shows the reason too.
                fallback={<PrintedRegion page={page} box={element.bbox} />}
                className="text-body text-ink-secondary"
              />
            )}
            <div className="text-question text-brand-link">
              <Printed placed={{ element, page }} />
            </div>
          </li>
        ))}
        {ended && result?.element.result && (
          <li
            data-result
            className="flex flex-col gap-1 bg-correct-tint px-3.5 py-3"
          >
            <span className="text-section text-correct">الناتج</span>
            <RichText
              text={result.element.result}
              fallback={
                <PrintedRegion page={result.page} box={result.element.bbox} />
              }
              className="text-question"
            />
          </li>
        )}
      </ol>
      {ended ? (
        <Button onClick={onSolveAlone}>حلّ لحالك</Button>
      ) : (
        <Button onClick={() => setShown(shown + 1)}>متابعة</Button>
      )}
    </div>
  )
}

function PracticePanel(props: PanelProps) {
  const element = props.reading.get(props.spot.id)?.element
  const [writing, setWriting] = useState(false)
  if (!element) return null
  const { solution, hints } = element

  return (
    <>
      <Statement {...props} />
      {solution ? (
        <HiddenSolution solution={solution} placed={props} />
      ) : (
        <p className="text-body text-ink-secondary">
          لم يُجهَّز حلّ هذا السؤال بعد.
        </p>
      )}
      {hints && hints.length > 0 && <Hints hints={hints} placed={props} />}
      {writing ? (
        <Sheet title="ورقة الحل" />
      ) : (
        <Button onClick={() => setWriting(true)}>ورقة الحل</Button>
      )}
    </>
  )
}

/** «مغبّش»: the solution is there, and clear only when the student asks. */
function HiddenSolution({
  solution,
  placed,
}: {
  solution: NonNullable<BookElement["solution"]>
  placed: PanelProps
}) {
  const [shown, setShown] = useState(false)
  const box = useRef<HTMLDivElement>(null)
  const fallback = <OriginalOf {...placed} />

  return (
    <div className="relative rounded-task border border-border">
      <div
        ref={box}
        tabIndex={-1}
        data-solution
        inert={!shown}
        aria-hidden={!shown}
        className={cn(
          "flex min-h-36 flex-col gap-2 overflow-hidden rounded-task p-3.5 outline-none",
          !shown && "select-none blur-solution",
        )}
      >
        {solution.answer && (
          <>
            <h3 className="text-section">جواب دليل المعلّم</h3>
            <RichText
              text={solution.answer}
              fallback={fallback}
              className="text-question"
            />
          </>
        )}
        <h3 className="text-section">
          {solution.answer ? "شرح المنصة" : "حلّ المنصة"}
        </h3>
        {solution.steps.map((step, index) => (
          <div key={index} className="flex flex-col">
            {step.reason && (
              <RichText
                text={step.reason}
                fallback={fallback}
                className="text-body text-ink-secondary"
              />
            )}
            <RichText
              text={step.text}
              fallback={fallback}
              className="text-question"
            />
          </div>
        ))}
        {!solution.answer && (
          <p className="text-meta text-ink-secondary">
            ما في جواب موثّق من دليل المعلّم لهذا السؤال.
          </p>
        )}
      </div>
      {!shown && (
        <div className="absolute inset-0 grid place-items-center">
          <button
            type="button"
            onClick={() => {
              setShown(true)
              requestAnimationFrame(() => box.current?.focus())
            }}
            className="min-h-12 rounded-button border border-brand bg-surface px-5 text-section text-brand-link active:text-brand-pressed"
          >
            إظهار الحل
          </button>
        </div>
      )}
    </div>
  )
}

/** Two at most (D96), each one only when asked for. */
function Hints({ hints, placed }: { hints: string[]; placed: PanelProps }) {
  const [shown, setShown] = useState(0)
  const all = hints.slice(0, 2)
  const titles = ["التلميح", "التلميح الثاني والأخير"]
  return (
    <div className="flex flex-col rounded-task bg-brand-tint px-3.5 py-1">
      <div aria-live="polite">
        {all.slice(0, shown).map((hint, index) => (
          <div key={index} data-hint className="py-2">
            <h3 className="text-section text-brand-link">{titles[index]}</h3>
            <RichText
              text={hint}
              fallback={<OriginalOf {...placed} />}
              className="text-body"
            />
          </div>
        ))}
      </div>
      {shown < all.length && (
        <Button variant="quiet" onClick={() => setShown(shown + 1)}>
          {titles[shown]}
        </Button>
      )}
    </div>
  )
}

/** The figure enlarged, so its small parts can be told apart and tapped. */
function PartPanel({ spot, reading, onOpen }: PanelProps) {
  const placed = reading.get(spot.id)
  const figure = reading.get(placed?.element.parent_id ?? "")
  if (!placed || !figure) return null
  const { element, page } = placed
  const [x0, y0, x1, y1] = figure.element.bbox
  const share = (part: Box) => ({
    left: `${(100 * (part[0] - x0)) / (x1 - x0)}%`,
    top: `${(100 * (part[1] - y0)) / (y1 - y0)}%`,
    width: `${(100 * (part[2] - part[0])) / (x1 - x0)}%`,
    height: `${(100 * (part[3] - part[1])) / (y1 - y0)}%`,
  })
  const others = reading.childrenOf(figure.element.id, "figure_part")

  return (
    <>
      <PageRegion
        page={page}
        box={figure.element.bbox}
        alt="الرسمة من صفحة الكتاب"
        className="w-full max-w-120 self-center rounded-chip"
      >
        <span
          aria-hidden="true"
          className="absolute rounded-chip border-2 border-brand bg-brand/12"
          style={share(element.bbox)}
        />
      </PageRegion>
      <div>
        <h3 className="text-section text-brand-link">شو هاي؟</h3>
        {element.unresolved ? (
          <Unsettled />
        ) : (
          <RichText
            text={partName(element)}
            fallback={<PrintedRegion page={page} box={element.bbox} />}
            className="text-question"
          />
        )}
        {element.meaning ? (
          <RichText
            text={element.meaning}
            fallback={<PrintedRegion page={page} box={element.bbox} />}
            className="text-body"
          />
        ) : (
          <p className="text-body text-ink-secondary">
            لم يُجهَّز شرح هذا الجزء بعد.
          </p>
        )}
      </div>
      {others.length > 1 && (
        <ul aria-label="أجزاء الرسمة" className="flex flex-wrap gap-2">
          {others.map(({ element: part }) => (
            <li key={part.id}>
              <button
                type="button"
                data-part={elementKey(part.id)}
                aria-current={part.id === spot.id || undefined}
                onClick={() => onOpen(part.id)}
                className="min-h-11 min-w-11 rounded-task bg-brand-tint px-3.5 text-body text-brand-link aria-current:bg-brand aria-current:text-on-brand"
              >
                <RichText text={partName(part)} fallback="جزء من الرسمة" />
              </button>
            </li>
          ))}
        </ul>
      )}
    </>
  )
}

/** The question whole: the text it shares, its own words, and its figures. */
function Statement({ spot, reading }: PanelProps) {
  const statement = reading.statement(spot.id)
  const options = reading.childrenOf(spot.id, "option")
  if (statement.length === 0) return null
  return (
    <div data-statement className="flex flex-col gap-2 text-question">
      {statement.map((placed) => (
        <Printed key={placed.element.id} placed={placed} />
      ))}
      {options.length > 0 && (
        <ul data-options className="flex flex-col gap-2">
          {options.map(({ element, page }) => (
            <li key={element.id} className="flex items-center gap-3">
              <span className="grid size-8 flex-none place-items-center rounded-chip bg-brand-tint text-section text-brand-link">
                {element.label}
              </span>
              <div className="min-w-0">
                <Printed placed={{ element, page }} />
              </div>
            </li>
          ))}
        </ul>
      )}
      {reading.figures(spot.id).map(({ element, page }) => (
        <PrintedRegion key={element.id} page={page} box={element.bbox} />
      ))}
    </div>
  )
}

/** An element's text, or its picture when the text is not to be relied on. */
function Printed({ placed: { element, page } }: { placed: Placed }) {
  const picture = <PrintedRegion page={page} box={element.bbox} />
  if (element.unresolved) {
    return (
      <div className="flex flex-col gap-1">
        {picture}
        <Unsettled />
      </div>
    )
  }
  return <RichText text={element.text ?? ""} fallback={picture} />
}

function Unsettled() {
  return (
    <p data-unsettled className="text-meta text-ink-secondary">
      لم تتأكّد قراءة هذا الجزء بعد. اعتمد على صورته من الكتاب.
    </p>
  )
}

function OriginalOf({ spot, reading }: PanelProps) {
  const placed = reading.get(spot.id)
  return placed ? (
    <PrintedRegion page={placed.page} box={placed.element.bbox} />
  ) : null
}

/** Squared paper. Writing on it and marking it come later (D104, D105). */
function Sheet({ title }: { title: string }) {
  return (
    <section className="flex flex-col gap-2">
      <h3 className="text-section">{title}</h3>
      <div
        data-sheet
        className="h-66 rounded-task border border-brand-line bg-surface bg-squares"
      />
      <p className="text-meta text-ink-secondary">
        الكتابة على الورقة وتصحيحها غير جاهزين بعد. حلّ الآن على دفترك.
      </p>
    </section>
  )
}

function Choice({
  title,
  about,
  icon,
  open,
  onClick,
}: {
  title: string
  about: string
  icon: string
  open: boolean
  onClick: () => void
}) {
  return (
    <button
      type="button"
      aria-expanded={open}
      onClick={onClick}
      className="flex min-h-14 items-center gap-3 rounded-chip text-start"
    >
      <span className="grid size-10 flex-none place-items-center rounded-chip bg-brand-tint text-brand-link">
        <svg
          aria-hidden="true"
          width="24"
          height="24"
          viewBox="0 0 24 24"
          fill="none"
          stroke="currentColor"
          strokeWidth="1.8"
          strokeLinecap="round"
          strokeLinejoin="round"
        >
          <path d={icon} />
        </svg>
      </span>
      <span className="min-w-0 flex-1">
        <span className="block text-section">{title}</span>
        <span className="block text-meta text-ink-secondary">{about}</span>
      </span>
      <Chevron
        className={cn("flex-none text-brand-link", open && "rotate-180")}
      />
    </button>
  )
}

function Chevron({ className }: { className?: string }) {
  return (
    <svg
      aria-hidden="true"
      width="24"
      height="24"
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="2"
      strokeLinecap="round"
      strokeLinejoin="round"
      className={className}
    >
      <path d="M7 10l5 5 5-5" />
    </svg>
  )
}
