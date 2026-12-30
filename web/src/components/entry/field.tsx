import { type ReactNode, type Ref, useRef, useState } from "react"

import { Icon } from "@/components/entry/icon"

export type Look = "" | "good" | "bad" | "wait"
/** What a field says now: a key of its texts, and how it looks with it. */
export type Say = { key: string; look: Look }
export const AT_REST: Say = { key: "rules", look: "" }
export const bad = (key: string): Say => ({ key, look: "bad" })

/** One rule: a ring that ticks itself off. */
export function Rule({ met, children }: { met: boolean; children: ReactNode }) {
  return (
    <span className={met ? "rule met" : "rule"}>
      <span className="tk" aria-hidden="true">
        <Icon of="tick" size={20} />
      </span>
      <span>{children}</span>
    </span>
  )
}

export function Rules({ children }: { children: ReactNode }) {
  return <div className="msg rules on">{children}</div>
}

/** A quiet line under a field. */
export function Note({ children }: { children: ReactNode }) {
  return <p className="msg note on">{children}</p>
}

type FieldProps = Omit<React.ComponentProps<"input">, "ref" | "onChange"> & {
  ref?: Ref<HTMLInputElement>
  id: string
  label: string
  value: string
  onType: (value: string) => void
  /** Written into the field in place of what was typed, the caret kept. */
  normalise?: (value: string) => string
  say: Say
  /** By key: `rules` at rest, notes, and errors. */
  texts?: Record<string, ReactNode>
  /** Focus went somewhere that is not this field's own buttons. */
  onLeave?: () => void
  /** Eight dashes beside the label, so many of them lit. */
  pips?: number
  /** Whether a sign at the end shows the look. */
  sign?: boolean
  /** Of a message outside the field, when it says nothing itself. */
  describedBy?: string
}

/** A slot cut into the sky, with its label inside and one line of words under it. */
export function Field({
  id,
  label,
  value,
  onType,
  normalise,
  say,
  texts,
  onLeave,
  pips,
  sign,
  describedBy,
  type = "text",
  ...props
}: FieldProps) {
  const [shown, setShown] = useState(false)
  const own = useRef<HTMLInputElement>(null)
  const secret = type === "password"
  const { key, look } = say
  const text = texts?.[key]

  const typed = (input: HTMLInputElement, composing: boolean) => {
    // A phone keyboard still composing a word is left alone until it ends.
    if (normalise && !composing) {
      const clean = normalise(input.value)
      if (clean !== input.value) {
        const caret = input.selectionStart
        input.value = clean
        if (type !== "email") input.setSelectionRange(caret, caret)
      }
    }
    onType(input.value)
  }

  return (
    // biome-ignore lint/a11y/noStaticElementInteractions: hears the focus leave
    <div
      className={["fld", look].filter(Boolean).join(" ")}
      data-field={id}
      onBlur={({ currentTarget, relatedTarget }) => {
        if (!currentTarget.contains(relatedTarget)) onLeave?.()
      }}
    >
      <div className={secret ? "box has-eye" : "box"}>
        <label htmlFor={id}>{label}</label>
        <input
          ref={own}
          id={id}
          name={id}
          type={secret && shown ? "text" : type}
          placeholder=" "
          dir="ltr"
          value={value}
          aria-invalid={look === "bad"}
          aria-describedby={describedBy ?? `${id}-say`}
          onChange={(event) =>
            typed(
              event.target,
              (event.nativeEvent as InputEvent).isComposing === true,
            )
          }
          onCompositionEnd={(event) => typed(event.currentTarget, false)}
          {...props}
        />
        {pips !== undefined && (
          <span className="pips" aria-hidden="true">
            {Array.from({ length: 8 }, (_, index) => (
              <i key={index} className={index < pips ? "on" : undefined} />
            ))}
          </span>
        )}
        {sign && (
          <span className="sgn" aria-hidden="true">
            <Icon of="tickRing" size={36} className="y" />
            <Icon of="alert" size={36} className="x" />
            <Icon of="wait" size={36} className="w" />
          </span>
        )}
        {secret && (
          <button
            type="button"
            className="eye"
            aria-pressed={shown}
            aria-label={shown ? "إخفاء كلمة المرور" : "إظهار كلمة المرور"}
            // The keyboard stays open and the caret where it was.
            onPointerDown={(event) => event.preventDefault()}
            onClick={() => {
              const input = own.current
              const caret = input?.selectionStart ?? null
              setShown(!shown)
              requestAnimationFrame(() => {
                if (input && document.activeElement === input)
                  input.setSelectionRange(caret, caret)
              })
            }}
          >
            {shown ? "إخفاء" : "إظهار"}
          </button>
        )}
      </div>
      {texts && (
        <div className="say" id={`${id}-say`} aria-live="polite">
          {look === "bad" ? (
            <div key={key} className="msg err on">
              {text}
            </div>
          ) : (
            text
          )}
        </div>
      )}
    </div>
  )
}
