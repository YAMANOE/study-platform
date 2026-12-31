import {
  type KeyboardEvent,
  lazy,
  Suspense,
  useCallback,
  useEffect,
  useLayoutEffect,
  useRef,
  useState,
} from "react"
import { Sign } from "@/components/exam/icon"
import { Row } from "@/components/explain/row"
import { Tool } from "@/components/explain/tool"
import { RichText } from "@/components/rich-text"
import { cn } from "@/lib/utils"
import type { SheetDraft, SheetStroke, SolutionSheetProps } from "."
import { MAX_HEIGHT, MAX_LINES, MAX_POINTS, MAX_STROKES, span } from "./ink"
import { InkSurface } from "./ink-surface"

// The maths field is 220 kB: it comes only when the student asks to type.
const LineEditor = lazy(() => import("./line-editor"))

const DEBOUNCE_MS = 600
const UNDO_STEPS = 200

type Work = Pick<SheetDraft, "strokes" | "typed">

/** A sheet belongs to one activity: another activity starts another sheet. */
export function SolutionSheet(props: SolutionSheetProps) {
  return <Sheet key={props.activityId} {...props} />
}

function Sheet({
  question,
  prefill,
  draft,
  onChange,
  saveState,
  picture,
  notes,
  hints,
  compare,
}: SolutionSheetProps) {
  const [work, setWork] = useState<Work>(() => ({
    strokes: draft?.strokes ?? [],
    typed: draft?.typed ?? [],
  }))
  const [past, setPast] = useState<Work[]>([])
  const [future, setFuture] = useState<Work[]>([])
  const [tool, setTool] = useState<SheetStroke["tool"]>("pen")
  /** The typed line that is open: its place, or the end for a new one. */
  const [editing, setEditing] = useState<number>()
  /** «صحّحلي»: of the whole sheet, of one line, or of nothing written yet. */
  const [asked, setAsked] = useState<"sheet" | "line" | "empty">()
  const typeButton = useRef<HTMLButtonElement>(null)
  const scroller = useRef<HTMLElement>(null)
  const paper = useRef<HTMLDivElement>(null)
  /** The ruled line he is on, counted on the paper alone. */
  const [current, setCurrent] = useState(0)
  const [size, setSize] = useState({ width: 0, height: 0 })
  const measured = useCallback(
    (width: number, height: number) =>
      setSize((known) =>
        known.width === width && known.height === height
          ? known
          : { width, height },
      ),
    [],
  )
  const least = useRoom(scroller, paper, work.typed.length, size.width)

  const blocked = useStopped(saveState)
  const revision = draft?.revision ?? 0
  const { changed, unsent } = useDebounced(onChange, saveState)

  const points = work.strokes.reduce((sum, one) => sum + one.points.length, 0)
  const full =
    work.strokes.length >= MAX_STROKES ||
    points >= MAX_POINTS ||
    work.strokes.some((one) => span(one)[1] >= MAX_HEIGHT)

  const show = (next: Work) => {
    setAsked(undefined)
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
    if (!before || blocked) return
    setPast(past.slice(0, -1))
    setFuture([...future, work])
    show(before)
  }
  const redo = () => {
    const after = future.at(-1)
    if (!after || blocked) return
    setFuture(future.slice(0, -1))
    setPast([...past, work])
    show(after)
  }
  const setLine = (index: number, line?: string) => {
    const typed = [...work.typed]
    typed.splice(index, 1, ...(line === undefined ? [] : [line]))
    change({ ...work, typed })
  }
  // The keys take the lower half of a phone: what is typed goes above them.
  useEffect(() => {
    if (editing !== undefined)
      paper.current?.scrollIntoView({ block: "start", behavior: "instant" })
  }, [editing])
  // What the board had written may be tall: his own lines come into sight.
  // biome-ignore lint/correctness/useExhaustiveDependencies: once, when the paper has its size.
  useEffect(() => {
    const node = scroller.current
    if (!node || !size.width || !paper.current) return
    const line = LINE * size.width
    const end = paper.current.offsetTop + 2 * line
    if (prefill.length > 0 && end > node.clientHeight)
      node.scrollTo({ top: end - node.clientHeight, behavior: "instant" })
  }, [size.width > 0])
  const takeEarlyKeys = useEarlyKeys(editing)
  const closeEditor = () => {
    setEditing(undefined)
    typeButton.current?.focus()
  }

  const shortcuts = (event: KeyboardEvent) => {
    // Inside the maths field these keys are the field's own.
    if ((event.target as Element).closest("math-field")) return
    if (!(event.ctrlKey || event.metaKey)) return
    const key = event.key.toLowerCase()
    if (key === "z" && !event.shiftKey) undo()
    else if (key === "y" || (key === "z" && event.shiftKey)) redo()
    else return
    event.preventDefault()
  }

  const line = LINE * size.width
  const count = line > 0 ? Math.round(size.height / line) : 0
  const before = prefill.length + work.typed.length
  const here = work.strokes.filter(
    (one) => one.tool === "pen" && lineOf(one) === current,
  )
  const empty = work.strokes.length === 0 && work.typed.length === 0
  const finish = () => setAsked(empty ? "empty" : "sheet")

  return (
    // biome-ignore lint/a11y/noStaticElementInteractions: shortcuts for the buttons inside, which do the same.
    <div data-solution-sheet onKeyDown={shortcuts} className="contents">
      {picture ?? (
        <section aria-label="السؤال" className="ex-clip">
          <RichText
            text={question}
            fallback={question}
            className="ex-typed whitespace-pre-line"
          />
        </section>
      )}
      <section
        ref={scroller}
        data-sheet
        aria-label="ورقة الحل"
        className="ex-board ex-sheet"
      >
        {prefill.length > 0 && (
          <section data-prefill aria-label="ما كُتب حتى التوقف">
            <ol className="ex-rows ex-heard">
              {prefill.map(({ id, text, reason }, index) => (
                <Row
                  key={id}
                  number={index + 1}
                  reason={reason}
                  passed={1}
                  begun
                >
                  <RichText text={text} fallback={text} />
                </Row>
              ))}
            </ol>
          </section>
        )}
        {work.typed.length > 0 && (
          <ol aria-label="سطورك المكتوبة بالكيبورد">
            {work.typed.map((typed, index) => (
              <TypedLine
                key={index}
                line={typed}
                number={prefill.length + index + 1}
                name={`السطر ${index + 1}`}
                blocked={blocked}
                onEdit={() => setEditing(index)}
                onDelete={() => {
                  setLine(index)
                  closeEditor()
                }}
              />
            ))}
          </ol>
        )}
        <div
          ref={paper}
          className="ex-paper"
          style={{ "--ln": `${line}px` } as object}
        >
          <ol className="ex-lines">
            {Array.from({ length: count }, (_, index) => (
              <li
                key={index}
                className={cn("ex-line", index === current && "ex-line-now")}
              >
                <button
                  type="button"
                  aria-pressed={index === current}
                  aria-label={`السطر ${before + index + 1}`}
                  onClick={() => setCurrent(index)}
                >
                  <span className="ex-number">{before + index + 1}</span>
                </button>
              </li>
            ))}
          </ol>
          {work.strokes.length === 0 && line > 0 && (
            <p
              aria-hidden="true"
              className="app-t14 app-soft ex-write-here"
              style={{ top: current * line, height: line }}
            >
              اكتب هنا بالقلم أو&nbsp;
              <span className="pointer-coarse:hidden">بالفأرة</span>
              <span className="hidden pointer-coarse:inline">بإصبعك</span>
            </p>
          )}
          <InkSurface
            label="ورقة الحل"
            className="ex-ink"
            strokes={work.strokes}
            tool={tool}
            points={points}
            blocked={blocked || full}
            least={least}
            line={LINE}
            onSize={measured}
            onStroke={(stroke) => {
              setCurrent(lineOf(stroke))
              change({ ...work, strokes: [...work.strokes, stroke] })
            }}
          />
        </div>
      </section>

      <SaveNote state={unsent ? "saving" : saveState} stopped={blocked} />

      <section aria-label="ملاحظات الورقة" className="ex-slot">
        {notes}
        {blocked && (
          <p role="alert" className="ex-notice">
            الحفظ متوقف، فوقّفنا الكتابة. كل اللي كتبته باقي على الورقة، وبتكمّل
            أول ما يرجع الحفظ.
          </p>
        )}
        {full && !blocked && (
          <p role="alert" className="ex-notice">
            امتلأت الورقة وما بتوسع كتابة أكثر. كل اللي كتبته باقي.
          </p>
        )}
        {work.typed.length >= MAX_LINES && !blocked && (
          <p role="alert" data-lines-full className="ex-notice">
            وصلت لأكثر عدد سطور بالكيبورد، {MAX_LINES} سطر. احذف سطرًا إذا بدك
            تضيف غيره، أو كمّل بالقلم.
          </p>
        )}
        <div className="ex-now">
          <h3 className="app-strong">
            {asked === "sheet"
              ? "أنهيت الورقة"
              : `أنت في السطر ${before + current + 1}`}
          </h3>
          {asked !== "sheet" && (
            <button
              type="button"
              className="app-act ex-check"
              onClick={() => setAsked(here.length > 0 ? "line" : "empty")}
            >
              <Sign name="yes" />
              صحّح السطر
              <bdi className="xm-plus">Plus</bdi>
            </button>
          )}
        </div>
        <p role="status">
          {asked === "empty"
            ? empty
              ? "اكتب أول سطر من حلك."
              : "اكتب في هذا السطر أولًا."
            : asked
              ? "التصحيح لسا مش جاهز، فما في نتيجة نعرضها هلأ."
              : empty &&
                (prefill.length > 0
                  ? "كمّل من حيث توقّف الشرح."
                  : "هذه ورقة فارغة. اكتب أول سطر من الحل.")}
          {asked === "sheet" && compare && ` ${compare.where}`}
        </p>
        <p className="hidden app-t14 app-soft pointer-coarse:block ex-fingers">
          حرّك الورقة بإصبعين.
        </p>
        {hints}
      </section>

      <div role="toolbar" aria-label="أدوات الكتابة" className="ex-tools">
        <Tool
          sign="pen"
          name="قلم"
          aria-pressed={tool === "pen"}
          onClick={() => setTool("pen")}
        />
        <Tool
          sign="rubber"
          name="ممحاة"
          aria-pressed={tool === "eraser"}
          onClick={() => setTool("eraser")}
        />
        <Tool
          sign="rewind"
          name="تراجع"
          disabled={blocked || past.length === 0}
          onClick={undo}
        />
        <Tool
          sign="forward"
          name="إعادة"
          quiet
          disabled={blocked || future.length === 0}
          onClick={redo}
        />
        <Tool
          sign="wipe"
          name="امسح السطر"
          disabled={blocked || here.length === 0}
          onClick={() =>
            change({
              ...work,
              strokes: work.strokes.filter((one) => !here.includes(one)),
            })
          }
        />
        <Tool
          ref={typeButton}
          sign="keys"
          name="إدخال رياضي"
          aria-expanded={editing !== undefined}
          disabled={blocked || work.typed.length >= MAX_LINES}
          onClick={() => setEditing(work.typed.length)}
        />
      </div>

      <div className="ex-main">
        {asked === "sheet" && compare ? (
          <button
            type="button"
            className="app-key app-key-main"
            onClick={compare.onPress}
          >
            {compare.name}
          </button>
        ) : (
          <button
            type="button"
            aria-label="خلصت، صحّحلي"
            className="app-key app-key-main"
            onClick={finish}
          >
            خلصت، صحّحلي
            <bdi className="xm-plus">Plus</bdi>
          </button>
        )}
      </div>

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

/** The height of a ruled line, as a share of the width of the paper. */
const LINE = 1 / 6

/** The ruled line a stroke stands on, by its middle. */
function lineOf({ points }: SheetStroke) {
  const ys = points.map(({ y }) => y)
  const middle =
    (ys.reduce((a, b) => Math.min(a, b)) +
      ys.reduce((a, b) => Math.max(a, b))) /
    2
  return Math.max(0, Math.floor(middle / LINE))
}

/** The paper fills what is left of the screen under the lines before it. */
function useRoom(
  scroller: React.RefObject<HTMLElement | null>,
  paper: React.RefObject<HTMLElement | null>,
  typed: number,
  width: number,
) {
  const [least, setLeast] = useState(0)
  // biome-ignore lint/correctness/useExhaustiveDependencies: when a line comes above the paper too.
  useLayoutEffect(() => {
    const node = scroller.current
    if (!node) return
    const measure = () => {
      const above = paper.current?.offsetTop ?? 0
      setLeast(Math.max(3 * LINE * width, node.clientHeight - above - 1))
    }
    measure()
    const observer = new ResizeObserver(measure)
    observer.observe(node)
    return () => observer.disconnect()
  }, [scroller, paper, typed, width])
  return least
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
    const hold = (event: globalThis.KeyboardEvent) => {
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

function TypedLine({
  line,
  number,
  name,
  blocked,
  onEdit,
  onDelete,
}: {
  line: string
  number: number
  name: string
  blocked: boolean
  onEdit: () => void
  onDelete: () => void
}) {
  return (
    <li className="ex-row ex-typed-line">
      <div className="ex-name">
        <span className="ex-number">{number}</span>
        <Tool
          sign="pen"
          name={`تعديل ${name}`}
          quiet
          disabled={blocked}
          onClick={onEdit}
        />
        <Tool
          sign="no"
          name={`حذف ${name}`}
          quiet
          disabled={blocked}
          onClick={onDelete}
        />
      </div>
      <div className="ex-writing ex-own">
        <RichText text={line} fallback={<bdi dir="ltr">{line}</bdi>} />
      </div>
    </li>
  )
}

/** Says only what is known: «كتابتك محفوظة» comes from the server's answer alone. */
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
      className={cn("app-t14 app-soft ex-saved", stopped && "ex-not-saved")}
    >
      {stopped
        ? "لم يُحفظ"
        : {
            idle: "",
            saving: "نحفظ كتابتك",
            saved: "كتابتك محفوظة",
            failed: "",
          }[state]}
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
  return { changed, unsent }
}
