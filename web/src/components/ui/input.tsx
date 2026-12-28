import type * as React from "react"

import { cn } from "@/lib/utils"

/**
 * Usernames, passwords and phone numbers are Latin text, so the field itself
 * is left-to-right (`dir="ltr"`) while its text sits on the right, where the
 * Arabic label starts. Inside it, `text-end` therefore means "right".
 */
function Input({ className, ...props }: React.ComponentProps<"input">) {
  return (
    <input
      dir="ltr"
      className={cn(
        "min-h-14 w-full min-w-0 rounded-task border border-control bg-surface px-3.5 text-end text-body text-ink aria-invalid:border-2 aria-invalid:border-wrong",
        className,
      )}
      {...props}
    />
  )
}

/** For text the student writes in Arabic, such as a name. */
function ArabicInput({ className, ...props }: React.ComponentProps<"input">) {
  return <Input dir="rtl" className={cn("text-start", className)} {...props} />
}

export { ArabicInput, Input }
