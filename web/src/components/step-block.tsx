import type * as React from "react"

import { RichText } from "@/components/rich-text"
import { cn } from "@/lib/utils"

/**
 * One step of a solution: its reason, then its line, held together by an edge.
 * The board, the solution and MathLab all show a step this way, so a reason is
 * never taken for that of the line above it. Lists of steps leave `gap-4`.
 */
export function StepBlock({
  reason,
  fallback,
  className,
  children,
  ...rest
}: {
  reason?: string | null
  /** In place of a reason whose maths cannot be read. */
  fallback: React.ReactNode
} & React.ComponentProps<"div">) {
  return (
    <div
      {...rest}
      data-step-block
      className={cn(
        "flex flex-col border-s-2 border-brand-line ps-3",
        className,
      )}
    >
      {reason && (
        <div data-reason>
          <RichText
            text={reason}
            fallback={fallback}
            className="text-body text-ink-secondary"
          />
        </div>
      )}
      {children}
    </div>
  )
}
