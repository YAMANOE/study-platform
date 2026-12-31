import { type ICONS, Icon } from "@/components/app/icon"
import { cn } from "@/lib/utils"

/** The name of the screen, what stands beside it, and one tool at the end. */
export function Title({
  back,
  tool,
  beside,
  children,
}: {
  back?: React.ReactNode
  tool?: React.ReactNode
  /** Small words on the line of the name. */
  beside?: React.ReactNode
  children: React.ReactNode
}) {
  return (
    <div className="app-title pl-title">
      {back}
      <h1 tabIndex={-1}>{children}</h1>
      {beside}
      {tool && <div className="pl-tool">{tool}</div>}
    </div>
  )
}

export const Plus = () => (
  <span className="pl-plus">
    <bdi>Plus</bdi>
  </span>
)

/** Round, in the subject's colour. Never without the subject's name nearby. */
export function Mark({ done }: { done?: "tick" | "full" | "none" }) {
  return (
    <span
      aria-hidden="true"
      className={cn(
        "pl-mark",
        done === "none" ? "pl-mark-none" : done && "pl-mark-full",
      )}
    >
      {done === "tick" && (
        <svg
          aria-hidden="true"
          width="12"
          height="12"
          viewBox="0 0 24 24"
          className="app-icon"
        >
          <path d="M5 12.500l4.500 4.500L19 7" />
        </svg>
      )}
    </span>
  )
}

/** Something the boards have and the platform cannot do yet: said, not hidden. */
export function NotReady({
  icon,
  children,
}: {
  icon: keyof typeof ICONS
  children: React.ReactNode
}) {
  return (
    <p data-not-ready className="app-act pl-idle">
      <Icon name={icon} />
      <span>{children}</span>
      <span className="app-t14">غير جاهزة بعد</span>
    </p>
  )
}
