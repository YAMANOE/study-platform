import { Icon } from "@/components/app/icon"
import { RichText } from "@/components/rich-text"
import type { SolutionSheetProps } from "."
import "@/styles/mathlab.css"

/** The way out, and what this is. */
export function SheetName({
  kind,
  place,
  backName,
  onClose,
  children,
}: Pick<SolutionSheetProps, "kind" | "place" | "backName" | "onClose"> & {
  children?: React.ReactNode
}) {
  return (
    <div className="ml-name">
      <button
        type="button"
        aria-label={backName}
        title={backName}
        className="ex-out ml-out"
        onClick={onClose}
      >
        <Icon name="back" size={20} />
      </button>
      <h2 tabIndex={-1}>
        <span className="sr-only">MathLab، </span>
        <RichText text={kind} fallback={kind} />
      </h2>
      <small>{place}</small>
      <div className="ml-acts">{children}</div>
    </div>
  )
}
