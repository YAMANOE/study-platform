import {
  lazy,
  Suspense,
  useCallback,
  useEffect,
  useLayoutEffect,
  useRef,
  useState,
} from "react"

import { Icon } from "@/components/app/icon"
import { AssistantMark } from "@/components/app/mark"
import { LookKey } from "@/components/book/full-screen"
import { Sign } from "@/components/exam/icon"
import { useTell } from "@/components/exam/not-ready"
import { LockNote } from "@/components/locked"
import { RichText } from "@/components/rich-text"
import { ApiError, type Correction } from "@/lib/api"
import { setLook, useDark } from "@/lib/look"
import { examIn, stopOf } from "@/lib/notices"
import { type Lock, lockOf } from "@/lib/plan"
import { cn } from "@/lib/utils"
import { apiErrorMessage } from "@/lib/validation"
import type { SheetDraft, SheetStroke, SolutionSheetProps } from "."
import {
  boxAround,
  COLOURS,
  COLUMN,
  type Colour,
  MAX_LINES,
  MAX_POINTS,
  MAX_STROKES,
  type Tones,
  type Width,
} from "./ink"
import { SheetName } from "./name"
import { Question } from "./question"
import {
  faceOf,
  LineMark,
  ModelSolution,
  numbersOf,
  ResultWords,
} from "./result"
import { Surface, type ToolName } from "./surface"

// The maths field is 220 kB: it comes only when the student asks to type.
const LineEditor = lazy(() => import("./line-editor"))

const DEBOUNCE_MS = 600
const UNDO_STEPS = 200
/** Where the first line of an empty board stands, and his first under a print. */
const FIRST = { empty: 40, under: 20 }

const PENS: Record<Colour, string> = {
  blue: "قلم أزرق",
  green: "قلم أخضر",
  violet: "قلم بنفسجي",
  rose: "قلم زهري",
}
const WIDTHS: [Width, string][] = [
  ["thin", "خط رفيع"],
  ["bold", "خط عريض"],
]

type Work = Pick<SheetDraft, "strokes" | "typed">

/** Words and not only a formula: set smaller, and read from the right. */
const ARABIC = /\p{Script=Arabic}/u

/** What stands over the board. Without one of them he writes. */
type Face =
  | "busy"
  | "result"
  | "edit"
  | "compare"
  | "hints"
  | "previous"
  | "clear"
  | "unready"
  | "failed"

/** A sheet belongs to one activity: another activity starts another sheet. */
export function SolutionSheet(props: SolutionSheetProps) {
  return <Sheet key={props.activityId} {...props} />
}

function Sheet({
  kind,
  place,
  backName,
  onClose,
  question,
  picture,
  drawings,
  prefill,
  stopped,
  onVideo,
  draft,
  onChange,
  saveState,
  notes,
  hints,
  previous = [],
  onPrevious,
  onCorrect,
  compare,
  watermark,
  assistant,
}: SolutionSheetProps) {
  const [work, setWork] = useState<Work>(() => ({
    strokes: draft?.strokes ?? [],
    typed: draft?.typed ?? [],
  }))
  const [past, setPast] = useState<Work[]>([])
  const [future, setFuture] = useState<Work[]>([])
  const [tool, setTool] = useState<ToolName>("pen")
  const [colour, setColour] = useState<Colour>("blue")
  const [width, setWidth] = useState<Width>("thin")
  const [writing, setWriting] = useState(false)
  const [picked, setPicked] = useState<SheetStroke[]>([])
  const [percent, setPercent] = useState(100)
  const [menu, setMenu] = useState<"pen" | "more">()
  const [face, setFace] = useState<Face>()
  const [result, setResult] = useState<Correction>()
  const [rest, setRest] = useState(false)
  const [problem, setProblem] = useState<{ text?: string; lock?: Lock }>({})
  const [folded, setFolded] = useState(() => window.innerHeight < 520)
  /** The typed line that is open: its place, or the end for a new one. */
  const [editing, setEditing] = useState<number>()
  const { tell, line } = useTell()
  const dark = useDark()

  const blocked = useStopped(saveState)
  const revision = draft?.revision ?? 0
  const { changed, unsent, flush } = useDebounced(onChange, saveState)

  const points = work.strokes.reduce((sum, one) => sum + one.points.length, 0)
  const full = work.strokes.length >= MAX_STROKES || points >= MAX_POINTS
  const empty = work.strokes.length === 0 && work.typed.length === 0
  /** The board is looked at, and moved, and not written on. */
  const looking = face === "busy" || face === "compare"

  const show = (next: Work) => {
    // What was corrected is no longer what is there. While he mends a line the
    // marks stay beside the others (D107).
    if (face !== "edit" && face !== "hints") {
      setResult(undefined)
      setFace(undefined)
    }
    setWork(next)
    changed({ revision, ...next })
  }
  const change = (next: Work) => {
    setPast((steps) => [...steps.slice(1 - UNDO_STEPS), work])
    setFuture([])
    show(next)
  }
  const undo = () => {
    const before = past.at(-1)
    if (!before || blocked || looking) return
    setPast(past.slice(0, -1))
    setFuture([...future, work])
    show(before)
  }
  const redo = () => {
    const after = future.at(-1)
    if (!after || blocked || looking) return
    setFuture(future.slice(0, -1))
    setPast([...past, work])
    show(after)
  }
  const setLine = (index: number, typed?: string) => {
    const lines = [...work.typed]
    lines.splice(index, 1, ...(typed === undefined ? [] : [typed]))
    change({ ...work, typed: lines })
  }

  // The board
  const pad = useRef<HTMLDivElement>(null)
  const ink = useRef<HTMLCanvasElement>(null)
  const over = useRef<HTMLCanvasElement>(null)
  const print = useRef<HTMLDivElement>(null)
  const surface = useRef<Surface>(undefined)
  const [size, setSize] = useState({ width: 0, height: 0 })
  const top = size.height
  const tones = useTones(pad)
  const state = {
    strokes: work.strokes,
    tool,
    colour,
    width,
    closed: blocked || full || looking,
    points,
    top,
    tones,
  }
  const now = useRef(state)
  now.current = state
  const told = useRef({ change, tell })
  told.current = { change, tell }
  const latest = useRef(work)
  latest.current = work
  /** What stands typeset, in pixels at 100 %, with its margin. */
  const printed = size.height ? 64 + size.width + 16 : 0
  const whole = (room?: number) =>
    surface.current?.whole(printed, room) ?? { x: 0, y: 0, z: 1 }
  const wholeNow = useRef(whole)
  wholeNow.current = whole

  // biome-ignore lint/correctness/useExhaustiveDependencies: made once; what changes goes through `set`.
  useLayoutEffect(() => {
    if (!pad.current || !ink.current || !over.current) return
    let rubbed = 0
    const made = new Surface(
      pad.current,
      ink.current,
      over.current,
      now.current,
      {
        onWriting: setWriting,
        onChange: (strokes) =>
          told.current.change({ ...latest.current, strokes }),
        onPick: setPicked,
        onCamera: ({ z }) => setPercent(Math.round(z * 100)),
        onPrintRubbed: () => {
          if (Date.now() - rubbed < 4000) return
          rubbed = Date.now()
          told.current.tell("كتابة الشرح لا تُمسح. اكتب تحتها.")
        },
      },
    )
    surface.current = made
    return () => made.destroy()
  }, [])
  useLayoutEffect(() => surface.current?.set(state))

  // What the explanation wrote, and his typed lines, stand over the ink.
  useLayoutEffect(() => {
    const node = print.current
    if (!node) return
    const measure = () => {
      const { offsetWidth: width, offsetHeight: height } = node
      setSize((known) =>
        known.width === width && known.height === height
          ? known
          : { width, height },
      )
    }
    measure()
    const observer = new ResizeObserver(measure)
    observer.observe(node)
    return () => observer.disconnect()
  }, [])
  // The sheet opens with all of it in sight, and again for a turned screen.
  // biome-ignore lint/correctness/useExhaustiveDependencies: for a new size of the print or the screen alone.
  useLayoutEffect(() => {
    if (past.length === 0) surface.current?.look(whole())
  }, [size])
  useEffect(() => {
    const node = pad.current
    if (!node) return
    let before = node.clientWidth
    const observer = new ResizeObserver(() => {
      if (node.clientWidth === before) return
      before = node.clientWidth
      surface.current?.look(wholeNow.current())
    })
    observer.observe(node)
    return () => observer.disconnect()
  }, [])

  const choose = (next: ToolName) => {
    setTool(next)
    setMenu(undefined)
  }
  const pen = (next: Colour) => {
    setColour(next)
    setTool("pen")
  }

  // The maths field
  const more = useRef<HTMLButtonElement>(null)
  const takeEarlyKeys = useEarlyKeys(editing)
  const closeEditor = () => {
    setEditing(undefined)
    more.current?.focus()
  }

  // «صحّح حلّي»
  const asking = useRef<AbortController>(undefined)
  useEffect(() => () => asking.current?.abort(), [])
  const correct = async () => {
    if (empty) return tell("اكتب أول سطر من حلّك.")
    if (!work.typed.length && work.strokes.every((one) => one.draft))
      return tell("كل ما على الورقة مسوّدة، فلا شيء نصحّحه.")
    surface.current?.pick([])
    setMenu(undefined)
    if (!onCorrect) return setFace("unready")
    flush()
    const controller = new AbortController()
    asking.current = controller
    setFace("busy")
    try {
      const came = await onCorrect(controller.signal)
      if (controller.signal.aborted) return
      setResult(came)
      setRest(false)
      setFace("result")
      const phone = window.innerWidth <= 700
      const room = (pad.current?.clientHeight ?? 0) - (phone ? 330 : 96)
      surface.current?.glide(whole(Math.max(room, 200)))
    } catch (error) {
      if (controller.signal.aborted) return
      const ready =
        !(error instanceof ApiError) || error.code !== "correction_unavailable"
      setProblem({
        lock: lockOf(error),
        text:
          examIn(error)?.message ??
          stopOf(error)?.message ??
          apiErrorMessage(error),
      })
      setFace(ready ? "failed" : "unready")
    }
  }
  const cancel = () => {
    asking.current?.abort()
    setFace(undefined)
  }
  const look = async () => {
    if (!compare?.solution) return compare?.onPress?.()
    const closed = await compare.ask?.()
    if (closed) {
      setProblem({ text: closed })
      setFace("failed")
      return
    }
    setFace("compare")
  }
  const goBack = () => setFace(result ? "result" : undefined)

  const wrong = result ? numbersOf(result, "first_wrong")[0] : undefined
  const marks = face === "result" || face === "edit" ? result?.lines : undefined
  const marked = result?.lines.find(({ number }) => number === wrong)
  const compareKey = compare && (
    <div className="ml-foot">
      <button type="button" className="app-quiet" onClick={look}>
        {compare.name}
      </button>
      {compare.solution && <small>يكشف الحل كاملًا</small>}
    </div>
  )
  const hintKey = hints && (
    <button type="button" className="app-key" onClick={() => setFace("hints")}>
      تلميح
    </button>
  )

  const shortcuts = (event: KeyboardEvent) => {
    // Inside the maths field these keys are the field's own.
    if ((event.target as Element).closest?.(".ex-editor")) return
    if (event.key === "Escape" && (menu || (face && face !== "edit"))) {
      event.preventDefault()
      event.stopPropagation()
      if (menu) setMenu(undefined)
      else if (face === "busy") cancel()
      else if (face === "compare") goBack()
      else setFace(undefined)
      return
    }
    if (!(event.ctrlKey || event.metaKey)) return
    // The Arabic keyboard has another letter on the same key.
    if (event.code === "KeyZ" && !event.shiftKey) undo()
    else if (event.code === "KeyY" || event.code === "KeyZ") redo()
    else return
    event.preventDefault()
  }
  // Of the whole screen: after a stroke no key on it has the keyboard.
  const pressed = useRef(shortcuts)
  pressed.current = shortcuts
  useEffect(() => {
    const listen = (event: KeyboardEvent) => pressed.current(event)
    document.addEventListener("keydown", listen, true)
    return () => document.removeEventListener("keydown", listen, true)
  }, [])
  useEffect(() => {
    if (!menu) return
    const outside = (event: Event) => {
      if (!(event.target as Element).closest?.("[data-menu], [aria-haspopup]"))
        setMenu(undefined)
    }
    document.addEventListener("pointerdown", outside, true)
    return () => document.removeEventListener("pointerdown", outside, true)
  }, [menu])

  const around = boxAround(picked)
  const aside = picked.length > 0 && picked.every((one) => one.draft)
  const inviting =
    work.strokes.length === 0 && !writing && !looking && !blocked && !editing

  const penKeys = COLOURS.map((one) => (
    <button
      key={one}
      type="button"
      aria-label={PENS[one]}
      title={PENS[one]}
      aria-pressed={tool === "pen" && colour === one}
      className="ml-pen"
      style={{ "--pen": `var(--ink-${one})` } as object}
      onClick={() => pen(one)}
    >
      <svg aria-hidden="true" width="16" height="48" viewBox="0 0 16 48">
        <path d="M8 0L12.500 12H3.500z" />
        <path d="M3.500 12H12.500L15 20H1z" className="ml-wood" />
        <path d="M1 20H15V48H1z" />
      </svg>
      <i className="ml-colour" />
    </button>
  ))
  const widthKeys = WIDTHS.map(([one, name]) => (
    <button
      key={one}
      type="button"
      aria-label={name}
      title={name}
      aria-pressed={width === one}
      className="ml-key"
      onClick={() => {
        setWidth(one)
        setTool("pen")
      }}
    >
      <i className={`ml-line ml-line-${one}`} />
    </button>
  ))
  const row = (
    name: string,
    sign: React.ReactNode,
    press: () => void,
    more?: React.ComponentProps<"button">,
  ) => (
    <button
      type="button"
      {...more}
      className={cn("ml-item", more?.className)}
      onClick={() => {
        setMenu(undefined)
        press()
      }}
    >
      {sign}
      {name}
    </button>
  )

  return (
    <div
      data-solution-sheet
      data-face={face ?? "write"}
      data-written={!empty || undefined}
      className="ml-page"
    >
      <header className="ml-top">
        <SheetName {...{ kind, place, backName, onClose }}>
          <SaveNote state={unsent ? "saving" : saveState} stopped={blocked} />
          <span className="ml-wide">
            <LookKey className="ml-key" />
          </span>
          {face !== "result" && face !== "compare" && face !== "busy" && (
            <button
              type="button"
              className="app-key app-key-main"
              onClick={correct}
            >
              صحّح حلّي
            </button>
          )}
        </SheetName>
        <section aria-label="السؤال" data-question className="ml-asked">
          <div className={cn("ml-asked-in", folded && "ml-folded")}>
            {picture ?? <Question text={question} folded={folded} />}
            {!folded && drawings}
          </div>
          <button
            type="button"
            aria-label={folded ? "افتح السؤال" : "اطوِ السؤال"}
            aria-expanded={!folded}
            className="ml-key ml-fold"
            onClick={() => setFolded(!folded)}
          >
            <Icon name="up" size={20} />
          </button>
        </section>
      </header>

      <div
        ref={pad}
        data-pad
        data-tool={looking ? "look" : tool}
        className="ml-pad"
      >
        {/* No dots behind what is typeset. His ink may still go over it. */}
        <div aria-hidden="true" className="ml-world">
          <div
            className="ml-clear"
            style={{ width: size.width + 16, height: size.height }}
          />
        </div>
        <canvas ref={ink} data-canvas="ink" />
        <canvas
          ref={over}
          role="img"
          aria-label="لوح الحل. اكتب عليه بالقلم أو الفأرة أو الإصبع"
          data-canvas="live"
          data-ink
        />
        <div className="ml-world ml-over">
          <div ref={print} className="ml-print">
            {prefill.length > 0 && (
              <section data-prefill aria-label="ما كتبه الشرح">
                <ol>
                  {prefill.map(({ id, text, reason }, index) => (
                    <li key={id}>
                      <div className="ml-why">
                        <b>{index + 1}</b>
                        {reason && (
                          <div data-reason>
                            <RichText text={reason} fallback={reason} />
                          </div>
                        )}
                      </div>
                      <RichText
                        text={text}
                        fallback={text}
                        className={cn(
                          "ml-said",
                          ARABIC.test(text) && "ml-words",
                        )}
                      />
                    </li>
                  ))}
                </ol>
              </section>
            )}
            {stopped && (
              <div data-stopped className="ml-stopped">
                <b>هنا توقّف الشرح</b>
                <span>
                  الخطوة {stopped.step} من {stopped.of}
                </span>
                {onVideo && (
                  <button type="button" className="app-quiet" onClick={onVideo}>
                    <Sign name="play" />
                    ارجع إلى الشرح
                  </button>
                )}
              </div>
            )}
            {work.typed.length > 0 && (
              <ol aria-label="سطورك المكتوبة بالكيبورد" className="ml-typed">
                {work.typed.map((typed, index) => {
                  const mark = marks?.find((one) => one.typed === index)
                  return (
                    <li key={index}>
                      <RichText
                        text={typed}
                        fallback={<bdi dir="ltr">{typed}</bdi>}
                        className={cn(
                          "ml-said",
                          ARABIC.test(typed) && "ml-words",
                        )}
                      />
                      {mark ? (
                        <span className="ml-beside">
                          <LineMark
                            verdict={mark.verdict}
                            {...{ wrong, rest }}
                            before={face === "edit"}
                          />
                        </span>
                      ) : (
                        <span className="ml-typed-keys">
                          <button
                            type="button"
                            aria-label={`تعديل السطر ${index + 1}`}
                            disabled={blocked || looking}
                            className="ml-key"
                            onClick={() => setEditing(index)}
                          >
                            <Icon name="pen" />
                          </button>
                          <button
                            type="button"
                            aria-label={`حذف السطر ${index + 1}`}
                            disabled={blocked || looking}
                            className="ml-key"
                            onClick={() => {
                              setLine(index)
                              closeEditor()
                            }}
                          >
                            <Icon name="close" />
                          </button>
                        </span>
                      )}
                    </li>
                  )
                })}
              </ol>
            )}
          </div>
          <p
            data-first
            aria-hidden={!inviting}
            className={cn("ml-first", !inviting && "ml-gone")}
            style={{ top: top ? top + FIRST.under : FIRST.empty }}
          >
            <i aria-hidden="true" />
            <span>
              {stopped ? "كمّل من هنا" : "اكتب حلّك هنا بالطريقة التي تريدها"}
            </span>
          </p>
          {marks?.map(
            ({ number, box, verdict }) =>
              box && (
                <span
                  key={number}
                  data-line={number}
                  className="ml-at ml-beside"
                  style={{
                    left: box[2] * COLUMN + 14,
                    top: top + ((box[1] + box[3]) / 2) * COLUMN,
                  }}
                >
                  <LineMark
                    {...{ verdict, wrong, rest }}
                    before={face === "edit"}
                  />
                </span>
              ),
          )}
          {around && (
            <div
              data-picked={picked.length}
              className="ml-at ml-picked"
              style={{
                left: around[0] * COLUMN,
                top: top + around[1] * COLUMN,
              }}
            >
              <button
                type="button"
                onClick={() => {
                  change({
                    ...work,
                    strokes: work.strokes.map((one) => {
                      if (!picked.includes(one)) return one
                      const { draft: _, ...kept } = one
                      return aside ? kept : { ...kept, draft: true }
                    }),
                  })
                  tell(aside ? "رجعت للحل." : "مسوّدة: لا تدخل في التصحيح.")
                }}
              >
                {aside ? "رجّعها للحل" : "مسوّدة"}
              </button>
              <button
                type="button"
                onClick={() =>
                  change({
                    ...work,
                    strokes: work.strokes.filter(
                      (one) => !picked.includes(one),
                    ),
                  })
                }
              >
                امسح
              </button>
            </div>
          )}
        </div>
        {watermark}

        <section aria-label="ملاحظات الورقة" className="ml-notes">
          {notes}
          {blocked && (
            <p role="alert" className="ml-note">
              الحفظ متوقف، فوقّفنا الكتابة. كل اللي كتبته باقي على الورقة، وبتكمّل
              أول ما يرجع الحفظ.
            </p>
          )}
          {full && !blocked && (
            <p role="alert" className="ml-note">
              امتلأت الورقة وما بتوسع كتابة أكثر. كل اللي كتبته باقي.
            </p>
          )}
          {work.typed.length >= MAX_LINES && !blocked && (
            <p role="alert" data-lines-full className="ml-note">
              وصلت لأكثر عدد سطور بالكيبورد، {MAX_LINES} سطر. احذف سطرًا إذا بدك
              تضيف غيره، أو كمّل بالقلم.
            </p>
          )}
        </section>

        {face === "result" && result && (
          <Card name="التصحيح">
            <ResultWords result={result} rest={rest} />
            <div className="ml-keys">
              {faceOf(result) === "wrong" || faceOf(result) === "unread" ? (
                <>
                  <button
                    type="button"
                    className="app-key app-key-main"
                    onClick={() => {
                      setFace("edit")
                      setTool("rubber")
                      tell("الممحاة معك. امسح ما تريد تغييره.")
                    }}
                  >
                    {faceOf(result) === "wrong"
                      ? "عدّل السطر"
                      : "أعد كتابة السطر"}
                  </button>
                  {faceOf(result) === "wrong" && !rest ? (
                    <button
                      type="button"
                      className="app-key"
                      onClick={() => setRest(true)}
                    >
                      راجع الباقي
                    </button>
                  ) : (
                    hintKey
                  )}
                </>
              ) : (
                <>
                  <button
                    type="button"
                    className="app-key app-key-main"
                    onClick={
                      faceOf(result) === "right"
                        ? onClose
                        : () => {
                            setFace(undefined)
                            setTool("pen")
                          }
                    }
                  >
                    {faceOf(result) === "right" ? backName : "كمّل الحل"}
                  </button>
                  {faceOf(result) === "part" && hintKey}
                </>
              )}
            </div>
            {compareKey}
            <p className="ml-ai">
              صحّحه الذكاء الاصطناعي وقد يخطئ.{" "}
              <button
                type="button"
                className="app-quiet"
                onClick={() => tell("إرسال حلّك لمن يراجعه غير جاهز بعد.")}
              >
                أظن حلّي صحيح
              </button>
            </p>
          </Card>
        )}
        {face === "unready" && (
          <Card name="التصحيح" onClose={() => setFace(undefined)}>
            <h3>التصحيح غير جاهز بعد</h3>
            <p role="status">
              ورقتك محفوظة، ولم تُحسب محاولة.
              {compare && " تقدر تقارن حلّك بنفسك."}
            </p>
            {compareKey}
          </Card>
        )}
        {face === "failed" && (
          <Card name="التصحيح" onClose={() => setFace(undefined)}>
            {problem.lock ? (
              <LockNote lock={problem.lock} />
            ) : (
              <p role="alert">{problem.text}</p>
            )}
            {compareKey}
          </Card>
        )}
        {face === "hints" && (
          <Card name="التلميحات" onClose={goBack}>
            {hints}
          </Card>
        )}
        {face === "previous" && (
          <Card
            name="أوراقك السابقة لهذا السؤال"
            onClose={() => setFace(undefined)}
          >
            <h3>أوراقك السابقة لهذا السؤال</h3>
            <p className="ml-why">
              اختر ورقة لتفتحها. الورقة المفتوحة الآن تبقى محفوظة مع أوراقك.
            </p>
            <ul aria-label="أوراقك السابقة" className="ml-old">
              {previous.map(({ id, name }) => (
                <li key={id}>
                  <button
                    type="button"
                    className="app-menu-line"
                    onClick={() => onPrevious?.(id)}
                  >
                    ورقة {name}
                  </button>
                </li>
              ))}
            </ul>
          </Card>
        )}
        {face === "clear" && (
          <Card name="امسح اللوح" onClose={() => setFace(undefined)}>
            <h3>نمسح كل ما كتبته؟</h3>
            <p>
              {prefill.length > 0 && "كتابة الشرح تبقى. "}تقدر ترجّعه بزر «تراجع»
              قبل أن تخرج.
            </p>
            <div className="ml-keys">
              <button
                type="button"
                className="app-key app-key-main"
                onClick={() => {
                  setFace(undefined)
                  change({ strokes: [], typed: [] })
                }}
              >
                امسح الكل
              </button>
              <button
                type="button"
                className="app-key"
                onClick={() => setFace(undefined)}
              >
                ألغِ
              </button>
            </div>
          </Card>
        )}
        {face === "compare" && compare?.solution && (
          <section aria-label="الحل" data-solution className="ml-solution">
            <ModelSolution
              solution={compare.solution}
              marked={marked?.model_step ?? undefined}
            />
          </section>
        )}

        {face === "busy" && (
          <div role="status" className="ml-pill">
            <i aria-hidden="true" className="ml-bar">
              <b />
            </i>
            نراجع خطواتك
            <button type="button" className="app-quiet" onClick={cancel}>
              ألغِ
            </button>
          </div>
        )}
        {face === "compare" && (
          <div className="ml-pill">
            <button type="button" className="app-key" onClick={goBack}>
              ارجع إلى ورقتك
            </button>
          </div>
        )}
        {!looking && (
          <div role="toolbar" aria-label="أدوات الكتابة" className="ml-tray">
            <div className="ml-pens ml-wide">{penKeys}</div>
            <div className="ml-group ml-wide">{widthKeys}</div>
            <i className="ml-apart ml-wide" />
            <button
              type="button"
              aria-label="القلم واللون"
              aria-haspopup="true"
              aria-expanded={menu === "pen"}
              data-on={tool === "pen" || undefined}
              className="ml-key ml-narrow"
              onClick={() => {
                // The first press takes the pen, and the next opens its colours.
                if (tool !== "pen") return choose("pen")
                setMenu(menu === "pen" ? undefined : "pen")
              }}
            >
              <Icon name="pen" size={20} />
              <i className="ml-dot" style={{ background: tones[colour] }} />
            </button>
            <button
              type="button"
              aria-label="ممحاة"
              title="ممحاة"
              aria-pressed={tool === "rubber"}
              className="ml-key"
              onClick={() => choose("rubber")}
            >
              <Shape name="rubber" />
            </button>
            <button
              type="button"
              aria-label="تحديد"
              title="تحديد"
              aria-pressed={tool === "lasso"}
              className="ml-key ml-wide"
              onClick={() => choose("lasso")}
            >
              <Shape name="lasso" />
            </button>
            <button
              type="button"
              aria-label="تراجع"
              title="تراجع"
              disabled={blocked || past.length === 0}
              className="ml-key"
              onClick={undo}
            >
              <Shape name="undo" />
            </button>
            <button
              type="button"
              aria-label="أعد"
              title="أعد"
              disabled={blocked || future.length === 0}
              className="ml-key ml-wide"
              onClick={redo}
            >
              <Shape name="redo" />
            </button>
            <button
              ref={more}
              type="button"
              aria-label="المزيد"
              title="المزيد"
              aria-haspopup="true"
              aria-expanded={menu === "more"}
              className="ml-key"
              onClick={() => setMenu(menu === "more" ? undefined : "more")}
            >
              <Shape name="more" />
            </button>
            {menu === "pen" && (
              <div data-menu="pen" className="ml-menu ml-menu-pen">
                <div className="ml-group">{penKeys}</div>
                <div className="ml-group">{widthKeys}</div>
              </div>
            )}
            {menu === "more" && (
              <div data-menu="more" className="ml-menu">
                {hints &&
                  row("تلميح", <Sign name="tip" />, () => setFace("hints"))}
                {previous.length > 0 &&
                  row("أوراقك السابقة", <Sign name="sheets" />, () =>
                    setFace("previous"),
                  )}
                {onVideo &&
                  !stopped &&
                  row("فيديو الشرح", <Sign name="play" />, onVideo)}
                {row("تحديد", <Shape name="lasso" />, () => choose("lasso"), {
                  className: "ml-narrow",
                  "aria-pressed": tool === "lasso",
                })}
                {row("أعد ما تراجعت عنه", <Shape name="redo" />, redo, {
                  className: "ml-narrow",
                  disabled: blocked || future.length === 0,
                })}
                {row(
                  dark ? "الوضع الفاتح" : "الوضع الداكن",
                  <Icon name={dark ? "sun" : "moon"} size={20} />,
                  () => setLook(dark ? "light" : "dark"),
                  { className: "ml-narrow" },
                )}
                {row(
                  "إدخال رياضي",
                  <Sign name="keys" />,
                  () => setEditing(work.typed.length),
                  { disabled: blocked || work.typed.length >= MAX_LINES },
                )}
                {row("صوّر حلّك من الدفتر", <Shape name="camera" />, () =>
                  tell("تصوير الحل غير جاهز بعد."),
                )}
                {row(
                  "امسح اللوح",
                  <Icon name="remove" />,
                  () => setFace("clear"),
                  { disabled: blocked || empty },
                )}
              </div>
            )}
          </div>
        )}
        {/* biome-ignore lint/a11y/useSemanticElements: keys, not a form. */}
        <div role="group" aria-label="حجم اللوح" className="ml-zoom">
          <button
            type="button"
            aria-label="قرّب"
            className="ml-key"
            onClick={() => surface.current?.zoom(1.25)}
          >
            <Icon name="plus" size={20} />
          </button>
          <button
            type="button"
            aria-label={`كل كتابتك، الحجم الآن ${percent}%`}
            title="كل كتابتك"
            className="ml-percent"
            onClick={() =>
              surface.current?.glide(
                whole((pad.current?.clientHeight ?? 0) - 96),
              )
            }
          >
            <bdi dir="ltr">{percent}%</bdi>
          </button>
          <button
            type="button"
            aria-label="بعّد"
            className="ml-key"
            onClick={() => surface.current?.zoom(0.8)}
          >
            <Icon name="minus" size={20} />
          </button>
        </div>
        {assistant && (
          <button
            type="button"
            data-assistant
            aria-label="اسأل مساعدك"
            title="اسأل مساعدك"
            className="ml-ask"
            onClick={() => tell("مساعدك غير جاهز بعد.")}
          >
            <AssistantMark size={56} />
          </button>
        )}
      </div>
      {line}

      {editing !== undefined && (
        <div className="ex-editor">
          <Suspense fallback={<p role="status">جارٍ التحميل…</p>}>
            <LineEditor
              key={editing}
              line={work.typed[editing] ?? ""}
              blocked={blocked}
              takeEarlyKeys={takeEarlyKeys}
              onDone={(typed) => {
                if (typed !== (work.typed[editing] ?? ""))
                  setLine(editing, typed)
                closeEditor()
              }}
              onCancel={closeEditor}
            />
          </Suspense>
        </div>
      )}
    </div>
  )
}

/** One quiet card over the board. */
function Card({
  name,
  onClose,
  children,
}: {
  name: string
  onClose?: () => void
  children: React.ReactNode
}) {
  const card = useRef<HTMLElement>(null)
  useEffect(() => card.current?.focus({ preventScroll: true }), [])
  return (
    <section
      ref={card}
      tabIndex={-1}
      aria-label={name}
      data-card
      className="ml-card"
    >
      {children}
      {onClose && (
        <button
          type="button"
          aria-label="أغلق"
          className="ml-key ml-close"
          onClick={onClose}
        >
          <Icon name="close" size={20} />
        </button>
      )}
    </section>
  )
}

/** The lines of the board J97 that the app's other icons do not have. */
const SHAPES = {
  rubber: "M9 19l-5-5L13.500 4.500l6 6L11 19zM8.500 9.500l6 6M9 19h11",
  lasso:
    "M12 4c5 0 8.500 2.500 8.500 6S17 16 12 16c-1.500 0-3-.2-4.300-.7M7.700 15.300C5 14.300 3.500 12.300 3.500 10 3.500 6.500 7 4 12 4M7.700 15.300c-2 .7-2 3.200 0 3.200s2.300 2 .3 2.500",
  undo: "M8 5L4 9l4 4M4 9h9a6 6 0 0 1 0 12H8",
  redo: "M16 5l4 4-4 4M20 9h-9a6 6 0 0 0 0 12h5",
  more: "M5.500 12h.01M12 12h.01M18.500 12h.01",
  camera:
    "M4 8h4l1.500-2.500h5L16 8h4v11H4zM12 10.500a3 3 0 1 0 0 6a3 3 0 1 0 0-6",
}

function Shape({ name }: { name: keyof typeof SHAPES }) {
  return (
    <svg
      aria-hidden="true"
      data-shape={name}
      width="20"
      height="20"
      viewBox="0 0 24 24"
      className="ml-shape"
    >
      <path d={SHAPES[name]} />
    </svg>
  )
}

/** The ink of this paper. A stroke keeps the name, and the tone follows the mode. */
function useTones(pad: React.RefObject<HTMLElement | null>): Tones {
  const [tones, setTones] = useState<Tones>({
    blue: "#0f57b8",
    green: "#1d6b45",
    violet: "#6116df",
    rose: "#b71f7b",
  })
  useLayoutEffect(() => {
    const read = () => {
      if (!pad.current) return
      const style = getComputedStyle(pad.current)
      setTones(
        Object.fromEntries(
          COLOURS.map((one) => [
            one,
            style.getPropertyValue(`--ink-${one}`).trim(),
          ]),
        ) as Tones,
      )
    }
    read()
    const observer = new MutationObserver(read)
    observer.observe(document.documentElement, {
      attributeFilter: ["data-theme"],
    })
    return () => observer.disconnect()
  }, [pad])
  return tones
}

/**
 * The maths field comes a moment after it is asked for. The keys pressed until
 * it takes the focus would go to the button behind it and be lost, so they are
 * held here for the field to take when it is ready.
 */
function useEarlyKeys(editing: number | undefined) {
  const keys = useRef<string[]>(undefined)
  // Before the browser hands over the next key, so none slips between.
  useLayoutEffect(() => {
    if (editing === undefined) return
    keys.current = []
    const hold = (event: KeyboardEvent) => {
      const { key, ctrlKey, metaKey, altKey } = event
      if (!keys.current || ctrlKey || metaKey || altKey) return
      if ([...key].length > 1 && !["Backspace", "Enter"].includes(key)) return
      event.preventDefault()
      event.stopPropagation()
      keys.current.push(key)
    }
    document.addEventListener("keydown", hold, true)
    return () => {
      keys.current = undefined
      document.removeEventListener("keydown", hold, true)
    }
  }, [editing])
  return useCallback(() => {
    const held = keys.current ?? []
    keys.current = undefined
    return held
  }, [])
}

/** Says only what is known: «محفوظ» comes from the server's answer alone. */
function SaveNote({
  state,
  stopped,
}: {
  state: SolutionSheetProps["saveState"]
  stopped: boolean
}) {
  return (
    <p
      role="status"
      data-save-note
      className={cn("ml-saved", stopped && "ml-not-saved")}
    >
      {stopped
        ? "لم يُحفظ"
        : { idle: "", saving: "نحفظ", saved: "محفوظ", failed: "" }[state]}
    </p>
  )
}

/**
 * D109: writing stops when saving fails, and stays stopped while it is tried
 * again, until something is known to be saved.
 */
function useStopped(state: SolutionSheetProps["saveState"]) {
  const [stopped, setStopped] = useState(state === "failed")
  const next = state === "failed" || (stopped && state === "saving")
  if (next !== stopped) setStopped(next)
  return next
}

/**
 * Hands the work over a moment after the last change, and at once when the
 * student turns to anything outside the sheet or leaves.
 */
function useDebounced(
  onChange: SolutionSheetProps["onChange"],
  saveState: SolutionSheetProps["saveState"],
) {
  const latest = useRef(onChange)
  latest.current = onChange
  const waiting = useRef<SheetDraft>(undefined)
  const timer = useRef<ReturnType<typeof setTimeout>>(undefined)
  // True from a change until the page answers it: the «saved» before that
  // answer is about older work.
  const [unsent, setUnsent] = useState(false)
  if (unsent && !waiting.current && saveState !== "saved") setUnsent(false)

  const flush = useCallback(() => {
    clearTimeout(timer.current)
    const draft = waiting.current
    waiting.current = undefined
    if (draft) latest.current(draft)
  }, [])

  useEffect(() => {
    const outside = (event: Event) => {
      const target = event.target as Element | null
      if (!target?.closest?.("[data-solution-sheet]")) flush()
    }
    const hidden = () => document.hidden && flush()
    document.addEventListener("pointerdown", outside, true)
    document.addEventListener("focusin", outside, true)
    document.addEventListener("visibilitychange", hidden)
    return () => {
      document.removeEventListener("pointerdown", outside, true)
      document.removeEventListener("focusin", outside, true)
      document.removeEventListener("visibilitychange", hidden)
      flush()
    }
  }, [flush])

  const changed = (draft: SheetDraft) => {
    waiting.current = draft
    setUnsent(true)
    clearTimeout(timer.current)
    timer.current = setTimeout(flush, DEBOUNCE_MS)
  }
  return { changed, unsent, flush }
}
