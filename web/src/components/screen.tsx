import type * as React from "react"

import { cn } from "@/lib/utils"

/** The sky: the background of every screen. */
export function Sky({ className, ...props }: React.ComponentProps<"div">) {
  return (
    <div
      className={cn("flex min-h-dvh flex-col bg-sky", className)}
      {...props}
    />
  )
}

/**
 * The white sheet that holds the content. On a phone it runs to the bottom
 * edge; from 1024px it is a card with a 24px margin around it.
 */
export function Sheet({ className, ...props }: React.ComponentProps<"main">) {
  return (
    <main
      className={cn(
        "flex flex-1 flex-col rounded-t-sheet bg-surface px-4 pt-4.5 lg:rounded-b-sheet lg:p-9",
        className,
      )}
      {...props}
    />
  )
}
