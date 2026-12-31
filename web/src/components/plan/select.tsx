import { Icon } from "@/components/app/icon"

/** The list of the system itself, which a phone opens in its own way. */
export function Select({
  label,
  value,
  options,
  all,
  onChange,
}: {
  label: string
  value: string
  options: (readonly [value: string, name: string])[]
  /** The words of no choice, which is the empty value. */
  all?: string
  onChange: (value: string) => void
}) {
  return (
    <div className="pl-select">
      <select
        aria-label={label}
        value={value}
        data-set={!!all && value !== ""}
        onChange={({ target }) => onChange(target.value)}
      >
        {all && <option value="">{all}</option>}
        {options.map(([key, name]) => (
          <option key={key} value={key}>
            {name}
          </option>
        ))}
      </select>
      <Icon name="down" />
    </div>
  )
}
