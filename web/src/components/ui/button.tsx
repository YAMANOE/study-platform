import { Slot } from "@radix-ui/react-slot"
import { cva, type VariantProps } from "class-variance-authority"
import type * as React from "react"

import { cn } from "@/lib/utils"

const buttonVariants = cva("", {
  variants: {
    variant: {
      // One per screen (DESIGN.md, fixed rule 1).
      primary:
        "min-h-14 self-stretch rounded-button bg-button px-5 text-section text-on-brand hover:bg-none active:bg-brand-pressed active:bg-none",
      quiet:
        "flex min-h-11 items-center self-start text-section text-brand-link underline decoration-1 underline-offset-6 active:text-brand-pressed",
    },
  },
  defaultVariants: { variant: "primary" },
})

function Button({
  className,
  variant,
  asChild = false,
  type = "button",
  ...props
}: React.ComponentProps<"button"> &
  VariantProps<typeof buttonVariants> & { asChild?: boolean }) {
  const classes = cn(buttonVariants({ variant }), className)
  if (asChild) return <Slot className={classes} {...props} />
  return <button type={type} className={classes} {...props} />
}

export { Button, buttonVariants }
