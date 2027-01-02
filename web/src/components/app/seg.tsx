import { cn } from "@/lib/utils"

/** One of a few that stand together. The arrows move inside it. */
export function Seg<T extends string>({
  label,
  options,
  value,
  onChange,
  className,
}: {
  label: string
  options: { value: T; name: string; icon?: React.ReactNode }[]
  value: T
  onChange: (value: T) => void
  className?: string
}) {
  return (
    <div
      role="radiogroup"
      aria-label={label}
      className={cn("fr-seg", className)}
      onKeyDown={(event) => {
        // The row begins at the right, so the one before is at the right.
        const step = {
          ArrowRight: -1,
          ArrowUp: -1,
          ArrowLeft: 1,
          ArrowDown: 1,
        }[event.key]
        if (!step) return
        event.preventDefault()
        const at = options.findIndex((one) => one.value === value)
        const next = (at + step + options.length) % options.length
        onChange(options[next].value)
        event.currentTarget
          .querySelectorAll<HTMLElement>("[role=radio]")
          [next]?.focus()
      }}
    >
      {options.map((one) => (
        // biome-ignore lint/a11y/useSemanticElements: a key of the frame, and no field of a form.
        <button
          key={one.value}
          type="button"
          role="radio"
          aria-checked={one.value === value}
          aria-label={one.icon ? one.name : undefined}
          title={one.icon ? one.name : undefined}
          tabIndex={one.value === value ? 0 : -1}
          onClick={() => onChange(one.value)}
        >
          {one.icon ?? one.name}
        </button>
      ))}
    </div>
  )
}
