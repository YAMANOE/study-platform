import { Sign } from "@/components/exam/icon"
import { cn } from "@/lib/utils"

/** One tool of the row at the bottom. Its word goes where there is no room. */
export function Tool({
  sign,
  name,
  quiet,
  children,
  ...props
}: {
  sign?: React.ComponentProps<typeof Sign>["name"]
  name: string
  /** Its sign alone, at every width. */
  quiet?: boolean
} & React.ComponentProps<"button">) {
  return (
    <button
      type="button"
      aria-label={name}
      title={quiet ? name : undefined}
      {...props}
      className={cn("ex-tool", props.className)}
    >
      {sign && <Sign name={sign} size={24} />}
      {!quiet && <span>{name}</span>}
      {children}
    </button>
  )
}
