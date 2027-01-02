import { type ICONS, Icon } from "@/components/app/icon"
import { Lines } from "@/components/app/waves"
import { subjectStyle } from "@/lib/library"
import { tell } from "@/lib/planner"
import { cn } from "@/lib/utils"

export const Plus = () => (
  <span className="pl-plus">
    <bdi>Plus</bdi>
  </span>
)

/**
 * What leads a page of the plan, on the colour of its subject: how it stands,
 * the line that matters, two more, and its keys. `slim` lies it in one band.
 */
export function LeadCard({
  state,
  title,
  about,
  more,
  subject,
  slim,
  children,
}: {
  state: React.ReactNode
  title: React.ReactNode
  about: React.ReactNode
  more: React.ReactNode
  /** None before a book was opened. */
  subject?: string
  slim?: boolean
  children: React.ReactNode
}) {
  return (
    <div
      className={cn(
        "pl-lead",
        slim && "pl-lead-slim",
        !subject && "pl-lead-new",
      )}
      style={
        subject ? (subjectStyle(subject) as React.CSSProperties) : undefined
      }
    >
      <Lines />
      <div className="pl-lead-words">
        <p>{state}</p>
        <p className="pl-lead-name">{title}</p>
        <p>{about}</p>
        <p>{more}</p>
      </div>
      <div className="pl-lead-keys">{children}</div>
    </div>
  )
}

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

/** The same as a quiet key: pressed, it says that it is not ready. */
export function NotReadyKey({
  icon,
  plus,
  children,
}: {
  icon: keyof typeof ICONS
  plus?: boolean
  children: string
}) {
  return (
    <button
      type="button"
      data-not-ready
      onClick={() => tell(`«${children}» غير جاهزة بعد.`)}
      className="app-act"
    >
      <Icon name={icon} />
      <span>{children}</span>
      {plus && <Plus />}
    </button>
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
