import { useEffect, useRef } from "react"

import { cn } from "@/lib/utils"

const REACHED =
  'a[href], button:not([disabled]), input, select, textarea, [tabindex]:not([tabindex="-1"])'

/**
 * Something over the page: the settings, or a sheet of details. The page behind
 * it rests. The key that goes back, Escape and a press outside it all close it,
 * the focus stays inside, and then returns to where it was.
 */
export function Over({
  label,
  about,
  role,
  className,
  leaveMs = 0,
  onClose,
  children,
}: {
  /** The id of its heading. */
  label: string
  /** The id of what explains it, where it asks for a yes. */
  about?: string
  role?: "alertdialog"
  className?: string
  /** How long it takes to leave. */
  leaveMs?: number
  onClose: () => void
  children: (close: () => void) => React.ReactNode
}) {
  const node = useRef<HTMLDialogElement>(null)
  const closing = useRef(false)

  useEffect(() => {
    const { current } = node
    const from = document.activeElement
    const root = document.documentElement
    current?.showModal()
    // The key that closes it is the first, and it is where the eye begins.
    current?.querySelector<HTMLElement>("[data-close]")?.focus()
    const gap = window.innerWidth - root.clientWidth
    root.style.overflow = "hidden"
    if (gap > 0) root.style.paddingInlineEnd = `${gap}px`
    return () => {
      current?.close()
      root.style.overflow = ""
      root.style.paddingInlineEnd = ""
      if (from instanceof HTMLElement && from.isConnected)
        from.focus({ preventScroll: true })
    }
  }, [])

  const close = () => {
    if (closing.current) return
    const calm = matchMedia("(prefers-reduced-motion: reduce)").matches
    if (calm || !leaveMs) return onClose()
    closing.current = true
    node.current?.setAttribute("data-leaves", "")
    setTimeout(onClose, leaveMs)
  }

  return (
    <dialog
      ref={node}
      role={role}
      aria-labelledby={label}
      aria-describedby={about}
      className={cn("fr-over", className)}
      onCancel={(event) => {
        event.preventDefault()
        close()
      }}
      onClick={({ target, clientX: x, clientY: y }) => {
        // What is outside its box is the dialog's too, and so is its own edge.
        if (target !== node.current) return
        const box = node.current.getBoundingClientRect()
        if (x < box.left || x > box.right || y < box.top || y > box.bottom)
          close()
      }}
      onKeyDown={(event) => {
        if (event.key !== "Tab") return
        const all = [
          ...(node.current?.querySelectorAll<HTMLElement>(REACHED) ?? []),
        ].filter((one) => one.tabIndex >= 0 && one.checkVisibility())
        const at = all.indexOf(document.activeElement as HTMLElement)
        const out = event.shiftKey ? at <= 0 : at === all.length - 1
        if (!out) return
        event.preventDefault()
        all.at(event.shiftKey ? -1 : 0)?.focus()
      }}
    >
      {children(close)}
    </dialog>
  )
}
