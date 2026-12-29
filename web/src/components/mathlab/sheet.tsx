import {
  type KeyboardEvent,
  lazy,
  type ReactNode,
  Suspense,
  useCallback,
  useEffect,
  useLayoutEffect,
  useRef,
  useState,
} from "react"

import { RichText } from "@/components/rich-text"
import { StepBlock } from "@/components/step-block"
import { Button } from "@/components/ui/button"
import { cn } from "@/lib/utils"
import type { SheetDraft, SheetLine, SheetStroke, SolutionSheetProps } from "."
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
  const [asked, setAsked] = useState(false)
  const typeButton = useRef<HTMLButtonElement>(null)
  const tools = useRef<HTMLDivElement>(null)

  const blocked = useStopped(saveState)
  const revision = draft?.revision ?? 0
  const { changed, unsent } = useDebounced(onChange, saveState)

  const points = work.strokes.reduce((sum, one) => sum + one.points.length, 0)
  const full =
    work.strokes.length >= MAX_STROKES ||
    points >= MAX_POINTS ||
    work.strokes.some((one) => span(one)[1] >= MAX_HEIGHT)

  const show = (next: Work) => {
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
  // The keys take the lower half of a phone: what is written goes above them.
  useEffect(() => {
    if (editing !== undefined) tools.current?.scrollIntoView({ block: "start" })
  }, [editing])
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

  return (
    // biome-ignore lint/a11y/noStaticElementInteractions: shortcuts for the buttons inside, which do the same.
    <div
      data-solution-sheet
      onKeyDown={shortcuts}
      className="mx-auto flex w-full max-w-160 flex-col"
    >
      <section aria-label="السؤال" className="px-4 pt-3 pb-3.5">
        <RichText
          text={question}
          fallback={question}
          className="text-question whitespace-pre-line"
        />
      </section>

      {prefill.length > 0 && <Board lines={prefill} />}

      <div ref={tools} />
      {/* Over the paper while it scrolls, so the tools are always at hand. */}
      <div className="sticky top-0 z-10 border-b border-border bg-surface px-4 py-1.5">
        <div
          role="toolbar"
          aria-label="أدوات الكتابة"
          className="flex items-center gap-1"
        >
          <Tool
            name="قلم"
            pressed={tool === "pen"}
            onClick={() => setTool("pen")}
          >
            <path d="M4 20l1-5L16 4l4 4L9 19zM13.500 6.500l4 4" />
          </Tool>
          <Tool
            name="ممحاة"
            pressed={tool === "eraser"}
            onClick={() => setTool("eraser")}
          >
            <path d="M9 20l-5.500-5.500L14 4l6.500 6.500L11 20zM8.500 9.500L15 16M9 20h11" />
          </Tool>
          <Tool
            name="تراجع"
            disabled={blocked || past.length === 0}
            onClick={undo}
          >
            <path d="M15 5l5 5-5 5M20 10H9a5 5 0 000 10h3" />
          </Tool>
          <Tool
            name="إعادة"
            disabled={blocked || future.length === 0}
            onClick={redo}
          >
            <path d="M9 5l-5 5 5 5M4 10h11a5 5 0 010 10h-3" />
          </Tool>
          <button
            ref={typeButton}
            type="button"
            aria-label="أضف سطرًا بالكيبورد"
            aria-expanded={editing !== undefined}
            disabled={blocked || work.typed.length >= MAX_LINES}
            onClick={() => setEditing(work.typed.length)}
            className={toolClass(editing !== undefined)}
          >
            <bdi dir="ltr" className="text-section">
              x²
            </bdi>
          </button>
          <SaveNote state={unsent ? "saving" : saveState} stopped={blocked} />
        </div>
        {blocked && (
          <p
            role="alert"
            className="mt-1.5 rounded-task bg-wrong-tint p-3.5 text-body text-ink"
          >
            الحفظ متوقف، فوقّفنا الكتابة. كل اللي كتبته باقي على الورقة، وبتكمّل
            أول ما يرجع الحفظ.
          </p>
        )}
      </div>

      <div className="flex flex-col gap-2.5 px-4 pt-2.5 pb-5">
        {full && !blocked && (
          <p
            role="alert"
            className="rounded-task bg-warning-tint p-3.5 text-body"
          >
            امتلأت الورقة وما بتوسع كتابة أكثر. كل اللي كتبته باقي.
          </p>
        )}

        {work.typed.length >= MAX_LINES && !blocked && (
          <p
            role="alert"
            data-lines-full
            className="rounded-task bg-warning-tint p-3.5 text-body"
          >
            وصلت لأكثر عدد سطور بالكيبورد، {MAX_LINES} سطر. احذف سطرًا إذا بدك
            تضيف غيره، أو كمّل بالقلم.
          </p>
        )}

        {work.typed.length > 0 && (
          <ol aria-label="سطورك المكتوبة بالكيبورد" className="flex flex-col">
            {work.typed.map((line, index) => (
              <TypedLine
                key={index}
                line={line}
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

        <InkSurface
          label="ورقة الحل"
          strokes={work.strokes}
          tool={tool}
          points={points}
          blocked={blocked || full}
          onStroke={(stroke) =>
            change({ ...work, strokes: [...work.strokes, stroke] })
          }
        />
        <p className="hidden text-meta text-ink-secondary pointer-coarse:block">
          اكتب بإصبع أو بالقلم، وحرّك الورقة بإصبعين.
        </p>

        <Button onClick={() => setAsked(true)}>خلصت، صحّحلي</Button>
        <p role="status" className="text-body empty:hidden">
          {asked && "التصحيح لسا مش جاهز، فما في نتيجة نعرضها هلأ."}
        </p>
      </div>

      {editing !== undefined && (
        <div className="sticky bottom-0 z-20 border-t border-border bg-surface px-4 pt-2.5 pb-[max(10px,env(safe-area-inset-bottom))]">
          <Suspense
            fallback={
              <p role="status" className="text-body">
                جارٍ التحميل…
              </p>
            }
          >
            <LineEditor
              key={editing}
              line={work.typed[editing] ?? ""}
              blocked={blocked}
              takeEarlyKeys={takeEarlyKeys}
              onDone={(line) => {
                if (line !== (work.typed[editing] ?? "")) setLine(editing, line)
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

/** What the explanation had written when the student stopped it (D104). */
function Board({ lines }: { lines: SheetLine[] }) {
  return (
    <section
      data-prefill
      aria-labelledby="mathlab-board"
      className="mx-4 mb-3.5 rounded-task bg-brand-tint p-3.5"
    >
      <h3
        id="mathlab-board"
        className="pb-1 text-meta font-bold text-brand-link"
      >
        ما كُتب حتى التوقف
      </h3>
      <ol className="flex flex-col gap-4">
        {lines.map(({ id, text, reason }) => (
          <li key={id}>
            <StepBlock reason={reason} fallback={reason}>
              <RichText text={text} fallback={text} className="text-body" />
            </StepBlock>
          </li>
        ))}
      </ol>
    </section>
  )
}

function TypedLine({
  line,
  name,
  blocked,
  onEdit,
  onDelete,
}: {
  line: string
  name: string
  blocked: boolean
  onEdit: () => void
  onDelete: () => void
}) {
  return (
    <li className="flex min-h-11 items-center gap-1 border-b border-grid">
      <div className="min-w-0 flex-1">
        <RichText
          text={line}
          fallback={<bdi dir="ltr">{line}</bdi>}
          className="text-question"
        />
      </div>
      <Tool name={`تعديل ${name}`} disabled={blocked} onClick={onEdit}>
        <path d="M4 20l1-5L16 4l4 4L9 19z" />
      </Tool>
      <Tool name={`حذف ${name}`} disabled={blocked} onClick={onDelete}>
        <path d="M5 7h14M10 7V4h4v3M7 7l1 13h8l1-13" />
      </Tool>
    </li>
  )
}

const toolClass = (pressed = false) =>
  cn(
    "grid size-11 flex-none place-items-center rounded-chip text-ink disabled:cursor-default disabled:text-ink-disabled",
    pressed && "bg-brand-tint text-brand-link",
  )

function Tool({
  name,
  pressed,
  disabled,
  onClick,
  children,
}: {
  name: string
  pressed?: boolean
  disabled?: boolean
  onClick: () => void
  children: ReactNode
}) {
  return (
    <button
      type="button"
      aria-label={name}
      title={name}
      aria-pressed={pressed}
      disabled={disabled}
      onClick={onClick}
      className={toolClass(pressed)}
    >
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
      >
        {children}
      </svg>
    </button>
  )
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
      className={cn(
        "ms-auto text-meta whitespace-nowrap text-ink-secondary",
        stopped && "font-bold text-wrong",
      )}
    >
      {stopped
        ? "لم يُحفظ"
        : { idle: "", saving: "جارٍ الحفظ…", saved: "محفوظ", failed: "" }[state]}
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
