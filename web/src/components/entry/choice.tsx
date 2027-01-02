import type { ReactNode } from "react"

import { Icon } from "@/components/entry/icon"

export type Option<T extends string> = {
  value: T
  text: string
  /** Large, before the text. */
  number?: string
}

/** One of several, as big keys to press. The error takes the place of `side`. */
export function Choice<T extends string>({
  id,
  label,
  options,
  value,
  onChoose,
  error,
  big,
  side,
  className = "",
}: {
  id: string
  label: string
  options: readonly Option<T>[]
  value: T | ""
  onChoose: (value: T) => void
  error?: string
  big?: boolean
  side?: ReactNode
  className?: string
}) {
  return (
    <div
      className={`cho ${className}${error ? " bad" : ""}`}
      role="radiogroup"
      aria-labelledby={`${id}-l`}
      aria-describedby={`${id}-e`}
      aria-invalid={!!error}
      aria-required="true"
    >
      <div className="lg">
        <span id={`${id}-l`}>{label}</span>
        {side}
        <span role="alert" id={`${id}-e`}>
          {error && <span className="er">{error}</span>}
        </span>
      </div>
      <div className="keys">
        {options.map((option) => (
          <label key={option.value} className={big ? "key big" : "key"}>
            <input
              type="radio"
              name={id}
              id={`${id}-${option.value}`}
              value={option.value}
              checked={value === option.value}
              onChange={() => onChoose(option.value)}
            />
            {option.number && <b aria-hidden="true">{option.number}</b>}
            <span>{option.text}</span>
            <span className="ck" aria-hidden="true">
              <Icon of="tick" size={28} />
            </span>
          </label>
        ))}
      </div>
    </div>
  )
}

export function Tick({
  id,
  checked,
  onTick,
  text,
  small,
}: {
  id: string
  checked: boolean
  onTick: (checked: boolean) => void
  text: string
  small: string
}) {
  return (
    <label className="tick">
      <input
        type="checkbox"
        id={id}
        name={id}
        checked={checked}
        onChange={(event) => onTick(event.target.checked)}
      />
      <span className="bx" aria-hidden="true">
        <Icon of="tick" size={30} />
      </span>
      <span>
        {text}
        <small>{small}</small>
      </span>
    </label>
  )
}
