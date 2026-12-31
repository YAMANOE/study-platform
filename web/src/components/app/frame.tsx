import { Link, type LinkProps } from "@tanstack/react-router"
import { useEffect, useRef, useState } from "react"

import { type ICONS, Icon } from "@/components/app/icon"
import { cn } from "@/lib/utils"

const PLACES: {
  to: LinkProps["to"]
  label: string
  icon: keyof typeof ICONS
}[] = [
  { to: "/", label: "خطتي", icon: "plan" },
  { to: "/subjects", label: "موادي", icon: "subjects" },
  { to: "/progress", label: "تقدّمي", icon: "progress" },
]

/**
 * The calm frame of a signed-in screen (docs/plan D257, styles/app-system.css):
 * the three places on top, or at the bottom of a phone, and the assistant's bar.
 */
export function AppFrame({
  name,
  current,
  menu,
  assistant = true,
  children,
}: {
  /** The student's. */
  name: string
  /** The place this screen belongs to. */
  current: LinkProps["to"]
  /** The lines under the student's name. */
  menu: React.ReactNode
  /** Not where an exam is about to begin (D20). */
  assistant?: boolean
  children: React.ReactNode
}) {
  return (
    <div className="app-root">
      <header className="app-top">
        <nav aria-label="التنقّل" className="app-tabs">
          {PLACES.map(({ to, label, icon }) => (
            <Link
              key={label}
              to={to}
              activeOptions={{ exact: true }}
              aria-current={to === current ? "page" : undefined}
              className="app-tab"
            >
              <Icon name={icon} size={24} />
              {label}
            </Link>
          ))}
        </nav>
        <Account name={name}>{menu}</Account>
      </header>
      {children}
      {assistant && <Assistant />}
    </div>
  )
}

function Account({
  name,
  children,
}: {
  name: string
  children: React.ReactNode
}) {
  const node = useRef<HTMLDetailsElement>(null)
  useEffect(() => {
    const close = (event: Event) => {
      const { current } = node
      if (!current?.open) return
      if (event instanceof KeyboardEvent) {
        if (event.key !== "Escape") return
        current.querySelector("summary")?.focus()
      } else if (current.contains(event.target as Node)) return
      current.open = false
    }
    document.addEventListener("pointerdown", close)
    document.addEventListener("keydown", close)
    return () => {
      document.removeEventListener("pointerdown", close)
      document.removeEventListener("keydown", close)
    }
  }, [])
  return (
    <details ref={node} className="app-me">
      <summary aria-label={`حسابي، ${name}`}>
        <span aria-hidden="true" className="app-initial">
          {[...name][0]}
        </span>
        <bdi>{name}</bdi>
      </summary>
      <div className="app-menu">{children}</div>
    </details>
  )
}

const TOLD_MS = 3200

/** The assistant is not built yet (S10), so its bar says so and asks nothing. */
function Assistant() {
  const [told, setTold] = useState(false)
  useEffect(() => {
    if (!told) return
    const timer = setTimeout(() => setTold(false), TOLD_MS)
    return () => clearTimeout(timer)
  }, [told])
  return (
    <>
      <button
        type="button"
        data-assistant
        onClick={() => setTold(true)}
        className="app-helper"
      >
        اسأل مساعدك
        <Icon name="voice" size={24} />
      </button>
      <p role="status" className="app-tell">
        {told && "مساعدك غير جاهز بعد."}
      </p>
    </>
  )
}

/** The way back and the name of the screen. */
export function TitleRow({
  back,
  children,
}: {
  back: React.ReactNode
  children: React.ReactNode
}) {
  return (
    <div className="app-title">
      {back}
      <h1 tabIndex={-1}>{children}</h1>
    </div>
  )
}

/** The white sheet with its panel and its canvas, or with one thing in it. */
export function AppSheet({
  className,
  ...props
}: React.ComponentProps<"main">) {
  return <main className={cn("app-sheet", className)} {...props} />
}

/** The four lines every panel starts with, so the blue key stays in its place. */
export function Lead({
  state,
  title,
  about,
  colour,
  more,
}: {
  state: React.ReactNode
  title: React.ReactNode
  about: React.ReactNode
  /** Of the subject named in `about`. */
  colour?: string
  more: React.ReactNode
}) {
  return (
    <div className="app-lead">
      <p data-saved-place className="app-t14 app-strong app-soft">
        {state}
      </p>
      <p className="app-t28">{title}</p>
      <p>
        {about}
        {colour && (
          <i
            aria-hidden="true"
            className="app-dot"
            style={{ background: colour }}
          />
        )}
      </p>
      <p className="app-soft">{more}</p>
    </div>
  )
}
