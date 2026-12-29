import { MathfieldElement } from "mathlive"
import { useEffect, useRef, useState } from "react"

import { Button } from "@/components/ui/button"
import { cn } from "@/lib/utils"
import { MAX_LINE_LENGTH } from "./ink"
import "./mathlab.css"

// The page already has the maths fonts, from KaTeX. Nothing else is fetched.
MathfieldElement.fontsDirectory = null
MathfieldElement.soundsDirectory = null

type Key = {
  label: string
  /** What a screen reader says, where the sign alone is not enough. */
  name?: string
  /** LaTeX; `#@` is what stands before the caret and `#?` an empty box. */
  insert?: string
  command?: "deleteBackward" | "moveToPreviousChar" | "moveToNextChar"
}

const sign = (label: string, name?: string, insert = label): Key => ({
  label,
  name,
  insert,
})

const SIGNS: Key[] = [
  sign("7"),
  sign("8"),
  sign("9"),
  sign("+", "زائد"),
  sign("x"),
  sign("y"),
  { label: "⌫", name: "امسح", command: "deleteBackward" },
  sign("4"),
  sign("5"),
  sign("6"),
  sign("−", "ناقص", "-"),
  sign("xⁿ", "أس", "#@^{#?}"),
  sign("√", "جذر", "\\sqrt{#0}"),
  sign("a/b", "كسر", "\\frac{#0}{#?}"),
  sign("1"),
  sign("2"),
  sign("3"),
  sign("×", "ضرب", "\\times"),
  sign("(", "افتح قوسًا"),
  sign(")", "أغلق القوس"),
  sign("=", "يساوي"),
  sign("0"),
  sign(".", "فاصلة عشرية"),
  sign("′", "شرطة المشتقة", "'"),
  sign("π", "باي", "\\pi"),
  sign("∞", "ما لا نهاية", "\\infty"),
  { label: "←", name: "لليسار", command: "moveToPreviousChar" },
  { label: "→", name: "لليمين", command: "moveToNextChar" },
  sign("sin", undefined, "\\sin"),
  sign("cos", undefined, "\\cos"),
  sign("tan", undefined, "\\tan"),
  sign("ln", undefined, "\\ln"),
  sign("lim", undefined, "\\lim_{#?}"),
  sign("∫", "تكامل", "\\int"),
]

const LETTERS = [..."abcdefghijklmnopqrstuvwxyz"].map((one) => sign(one))
LETTERS.push(sign("θ", "ثيتا", "\\theta"))

/** One line of maths, typed or tapped. It is kept as LaTeX between dollars. */
export default function LineEditor({
  line,
  blocked,
  takeEarlyKeys,
  onDone,
  onCancel,
}: {
  line: string
  blocked: boolean
  /** The keys pressed before the field was here, once. */
  takeEarlyKeys: () => string[]
  onDone: (line: string) => void
  onCancel: () => void
}) {
  const host = useRef<HTMLDivElement>(null)
  const field = useRef<MathfieldElement>(undefined)
  const [letters, setLetters] = useState(false)
  const [tooLong, setTooLong] = useState(false)
  const done = useRef(() => {})
  done.current = () => {
    const latex = toLatex(field.current?.value ?? "")
    if (blocked) return
    const typed = `$${latex}$`
    if (!latex) onCancel()
    else if ([...typed].length > MAX_LINE_LENGTH) setTooLong(true)
    else onDone(typed)
  }

  // biome-ignore lint/correctness/useExhaustiveDependencies: the field is made once for a line.
  useEffect(() => {
    const node = new MathfieldElement()
    // The keys below take the place of MathLive's own keyboard.
    node.mathVirtualKeyboardPolicy = "manual"
    node.value = line.replace(/^\$|\$$/g, "")
    node.setAttribute("aria-label", "سطر رياضي")
    node.dir = "ltr"
    host.current?.append(node)
    node.menuItems = []
    const keys = (event: KeyboardEvent) => {
      if (event.key === "Enter") done.current()
      else if (event.key === "Escape") onCancel()
      else return
      event.preventDefault()
      event.stopPropagation()
    }
    node.addEventListener("keydown", keys, true)
    node.addEventListener("input", () => setTooLong(false))
    // MathLive takes the keyboard in a timer after `focus()`, and says so with
    // this event. Until then the keys still go to what had it before.
    node.addEventListener(
      "focusin",
      () => {
        for (const key of takeEarlyKeys()) {
          if (key === "Enter") return done.current()
          if (key === "Backspace") node.executeCommand("deleteBackward")
          else
            node.executeCommand(["typedText", key, { simulateKeystroke: true }])
        }
      },
      { once: true },
    )
    node.focus()
    field.current = node
    return () => node.remove()
  }, [])

  useEffect(() => {
    if (field.current) field.current.readOnly = blocked
  }, [blocked])

  const press = ({ insert, command }: Key) => {
    const node = field.current
    if (!node || blocked) return
    if (command) node.executeCommand(command)
    else if (insert) node.insert(insert, { focus: true, format: "latex" })
    node.focus()
  }

  return (
    <div data-line-editor className="flex flex-col gap-2">
      <div
        ref={host}
        dir="ltr"
        className="min-h-14 overflow-hidden rounded-answer border border-control px-2 text-title focus-within:border-brand focus-within:ring-2 focus-within:ring-brand"
      />
      {tooLong && (
        <p
          role="alert"
          data-line-too-long
          className="rounded-task bg-warning-tint p-3.5 text-body"
        >
          هذا السطر أطول من اللي بنقدر نحفظه. قسّمه على سطرين.
        </p>
      )}
      {/* biome-ignore lint/a11y/useSemanticElements: a group of keys, not of form fields. */}
      <div
        role="group"
        aria-label="رموز الرياضيات"
        dir="ltr"
        className="grid grid-cols-7 gap-1"
      >
        {(letters ? LETTERS : SIGNS).map((key) => (
          <button
            key={key.label}
            type="button"
            aria-label={key.name}
            disabled={blocked}
            // The caret stays in the field while the keys are tapped.
            onPointerDown={(event) => event.preventDefault()}
            onClick={() => press(key)}
            className={keyClass}
          >
            {key.label}
          </button>
        ))}
        <button
          type="button"
          aria-label={letters ? "الأرقام والرموز" : "الأحرف"}
          onPointerDown={(event) => event.preventDefault()}
          onClick={() => setLetters(!letters)}
          className={cn(keyClass, "bg-surface text-brand-link")}
        >
          {letters ? "123" : "abc"}
        </button>
      </div>
      <div className="flex items-center gap-5">
        <Button
          variant="quiet"
          disabled={blocked}
          onClick={() => done.current()}
        >
          أضف السطر
        </Button>
        <Button
          variant="quiet"
          className="min-w-11 justify-center"
          onClick={onCancel}
        >
          إلغاء
        </Button>
      </div>
    </div>
  )
}

const keyClass =
  "grid h-11 min-w-0 place-items-center rounded-chip border border-border bg-brand-tint text-section text-ink disabled:text-ink-disabled"

/** MathLive has commands of its own that KaTeX does not know. */
const toLatex = (value: string) =>
  value
    .replace(/\\placeholder(\[[^\]]*\])?\{[^{}]*\}/g, "")
    .replace(/\\exponentialE(?![a-zA-Z])/g, "e")
    .replace(/\\differentialD(?![a-zA-Z])/g, "d")
    .replace(/\\imaginaryI(?![a-zA-Z])/g, "i")
    .replace(/\\m(left|right)(?![a-zA-Z])/g, "\\$1")
    .replace(/\$/g, "")
    .trim()
