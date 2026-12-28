import * as React from "react"

const GRADES = [
  { value: "11", label: "الحادي عشر" },
  { value: "12", label: "الثاني عشر" },
]

/** Two native radio buttons drawn with the input-field recipe. */
function GradeInput({
  value,
  ref,
  name,
  onChange,
  onBlur,
  ...props
}: {
  value: string
  ref?: React.Ref<HTMLInputElement>
  name: string
  onChange: (value: string) => void
  onBlur: () => void
}) {
  const labelId = React.useId()
  return (
    <div
      {...props}
      role="radiogroup"
      aria-labelledby={labelId}
      className="group"
    >
      <p id={labelId} className="mb-1.5 text-section">
        صفّك
      </p>
      <div className="grid grid-cols-2 gap-3">
        {GRADES.map((grade, index) => (
          <label
            key={grade.value}
            className="relative grid min-h-14 place-items-center"
          >
            <input
              // An error on this field moves the focus to its first choice.
              ref={index === 0 ? ref : undefined}
              type="radio"
              name={name}
              value={grade.value}
              checked={value === grade.value}
              onChange={() => onChange(grade.value)}
              onBlur={onBlur}
              className="peer absolute inset-0 cursor-pointer appearance-none rounded-task border border-control bg-surface checked:border-2 checked:border-brand checked:bg-brand-tint group-aria-invalid:border-2 group-aria-invalid:border-wrong"
            />
            <span className="pointer-events-none relative text-body peer-checked:font-bold peer-checked:text-brand-link">
              {grade.label}
            </span>
          </label>
        ))}
      </div>
    </div>
  )
}

export { GradeInput }
