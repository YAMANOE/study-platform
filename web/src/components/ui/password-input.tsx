import * as React from "react"

import { cn } from "@/lib/utils"
import { Input } from "./input"

function PasswordInput({
  className,
  ...props
}: Omit<React.ComponentProps<"input">, "type">) {
  const [visible, setVisible] = React.useState(false)

  return (
    <div className="relative">
      <Input
        {...props}
        type={visible ? "text" : "password"}
        // The field is left-to-right, so `ps` is the left side, under the button.
        className={cn("ps-20", className)}
      />
      <button
        type="button"
        onClick={() => setVisible((value) => !value)}
        aria-label={visible ? "إخفاء كلمة المرور" : "إظهار كلمة المرور"}
        className="absolute inset-y-1.5 end-1.5 min-w-16 rounded-chip text-meta font-bold text-brand-link"
      >
        {visible ? "إخفاء" : "إظهار"}
      </button>
    </div>
  )
}

export { PasswordInput }
