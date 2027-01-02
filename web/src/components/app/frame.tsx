import { Link, type LinkProps } from "@tanstack/react-router"
import { lazy, Suspense, useEffect, useRef, useState } from "react"
import { createPortal } from "react-dom"

import { type ICONS, Icon } from "@/components/app/icon"
import { AssistantMark } from "@/components/app/mark"
import { Settings } from "@/components/app/settings"
import { useSmall } from "@/components/app/small"
import { Waves } from "@/components/app/waves"
import type { Student } from "@/lib/api"
import {
  assistantHidden,
  assistantWindow,
  closeAssistant,
  hideAssistant,
} from "@/lib/assistant"
import { setLook, useDark } from "@/lib/look"
import { cn } from "@/lib/utils"

export type Place = "/" | "/today" | "/subjects" | "/progress"

const PLACES: {
  to: Extract<LinkProps["to"], Place>
  label: string
  icon: keyof typeof ICONS
}[] = [
  { to: "/", label: "لوحتي", icon: "home" },
  { to: "/today", label: "خطتي", icon: "plan" },
  { to: "/subjects", label: "موادي", icon: "subjects" },
  { to: "/progress", label: "تقدّمي", icon: "progress" },
]

/**
 * The frame of a signed-in screen (board J99, styles/frame.css): the four
 * places in a panel at the side, or in a bar at the foot of a phone, with the
 * settings, and the one key of the assistant: round at the corner of a wide
 * screen, and one of the items of the bar on a phone.
 */
export function AppFrame({
  me,
  current,
  assistant = true,
  bare = false,
  children,
}: {
  me: Student
  /** The place this screen belongs to, if it belongs to one. */
  current?: Place
  /** Not where an exam is about to begin (D20). */
  assistant?: boolean
  /** The open book takes the whole screen: no panel, and no bar of ours. */
  bare?: boolean
  children: React.ReactNode
}) {
  const small = useSmall()
  const [open, setOpen] = usePanel()
  const [settings, setSettings] = useState(false)
  const [moves, setMoves] = useState(false)
  /** Pressed since the screen opened, so what follows is a movement. */
  const [turned, setTurned] = useState(false)
  const [away, setAway] = useState(document.hidden)

  useEffect(() => {
    // The first drawing of the panel is not a movement of it.
    const timer = setTimeout(() => setMoves(true), 60)
    const seen = () => setAway(document.hidden)
    document.addEventListener("visibilitychange", seen)
    return () => {
      clearTimeout(timer)
      document.removeEventListener("visibilitychange", seen)
    }
  }, [])

  const places = PLACES.map(({ to, label, icon }) => (
    <Link
      key={to}
      to={to}
      activeOptions={{ exact: true, includeSearch: false }}
      activeProps={{}}
      aria-current={to === current ? "page" : undefined}
      onClick={() => setOpen(false, true)}
      className="fr-place"
    >
      <Icon name={icon} size={20} />
      <span className="fr-name">{label}</span>
    </Link>
  ))

  if (bare)
    return (
      <div className="app-root" data-away={away || undefined}>
        {children}
        {assistant && !small && <Assistant where="corner" />}
        <AssistantPlace shut={!assistant} />
      </div>
    )
  return (
    <div
      className="app-root fr-root"
      data-side={small ? undefined : open ? "open" : "folded"}
      data-moves={moves || undefined}
      data-turned={turned || undefined}
      data-away={away || undefined}
    >
      {!small && (
        <Panel
          me={me}
          open={open}
          onOpen={(next) => {
            setTurned(true)
            setOpen(next)
          }}
          onSettings={() => setSettings(true)}
        >
          {places}
        </Panel>
      )}
      {children}
      {small && (
        <>
          <button
            type="button"
            aria-haspopup="dialog"
            aria-label="الإعدادات"
            onClick={() => setSettings(true)}
            className="fr-gear"
          >
            <Icon name="gear" size={20} />
          </button>
          <nav aria-label="التنقّل" className="fr-bar">
            {places}
            {assistant && <Assistant where="bar" />}
          </nav>
        </>
      )}
      {assistant && !small && <Assistant where="corner" />}
      <AssistantPlace shut={!assistant} />
      {settings && <Settings me={me} onClose={() => setSettings(false)} />}
    </div>
  )
}

function Panel({
  me,
  open,
  onOpen,
  onSettings,
  children,
}: {
  me: Student
  open: boolean
  onOpen: (open: boolean, over?: boolean) => void
  onSettings: () => void
  children: React.ReactNode
}) {
  const dark = useDark()
  return (
    <nav id="panel" aria-label="التنقّل" className="fr-side">
      <Waves />
      {/* On the seam between the panel and the page. It points where it goes. */}
      <button
        type="button"
        aria-controls="panel"
        aria-expanded={open}
        aria-label={open ? "صغّر القائمة" : "كبّر القائمة"}
        title={open ? "صغّر القائمة" : "كبّر القائمة"}
        onClick={() => onOpen(!open)}
        className="fr-handle"
      >
        <Icon name="previous" />
      </button>
      <div className="fr-places">{children}</div>
      <div className="fr-foot">
        <div className="fr-me">
          <span aria-hidden="true" className="fr-initial">
            {[...me.name][0]}
          </span>
          <span>
            <b>
              <bdi>{me.name}</bdi>
            </b>
            <small>{gradeName(me.grade)}</small>
          </span>
        </div>
        <div className="fr-keys">
          <button
            type="button"
            aria-haspopup="dialog"
            onClick={onSettings}
            className="fr-place"
          >
            <Icon name="gear" size={20} />
            <span className="fr-name">الإعدادات</span>
          </button>
          <button
            type="button"
            onClick={() => setLook(dark ? "light" : "dark")}
            className="fr-place fr-theme"
          >
            <Icon name={dark ? "sun" : "moon"} size={20} />
            <span className="fr-name">بدّل المظهر</span>
          </button>
        </div>
      </div>
    </nav>
  )
}

export const gradeName = (grade: number) =>
  grade === 11 ? "الحادي عشر" : "الثاني عشر"

const PANEL = "panel"
/** One with the media query of styles/frame.css. */
const slim = matchMedia("(max-width: 1120px)")

const keptOpen = () => {
  try {
    return localStorage.getItem(PANEL) !== "folded"
  } catch {
    return true
  }
}

/**
 * Open or folded to icons, as this device was left. In a narrower window it is
 * icons at first, and what is opened there lies over the page and is not kept.
 */
function usePanel() {
  const [open, setOpen] = useState(() => !slim.matches && keptOpen())
  useEffect(() => {
    const changed = () => setOpen(!slim.matches && keptOpen())
    slim.addEventListener("change", changed)
    return () => slim.removeEventListener("change", changed)
  }, [])
  // Over the page it leaves as whatever lies over a page does.
  useEffect(() => {
    if (!open) return
    const leave = (event: Event) => {
      if (!slim.matches) return
      if (event instanceof KeyboardEvent) {
        if (event.key === "Escape") setOpen(false)
      } else if (!(event.target as Element).closest?.(".fr-side"))
        setOpen(false)
    }
    document.addEventListener("pointerdown", leave)
    document.addEventListener("keydown", leave)
    return () => {
      document.removeEventListener("pointerdown", leave)
      document.removeEventListener("keydown", leave)
    }
  }, [open])

  /** `over`: only where it lies over the page. */
  const set = (next: boolean, over = false) => {
    if (over && !slim.matches) return
    setOpen(next)
    if (slim.matches) return
    try {
      localStorage.setItem(PANEL, next ? "open" : "folded")
    } catch {
      // It then holds until the page is closed.
    }
  }
  return [open, set] as const
}

// Of its own file, which comes when it is first opened.
const AssistantWindow = lazy(() =>
  import("@/components/assistant/window").then((file) => ({
    default: file.AssistantWindow,
  })),
)

/** The window of the assistant where it is open, and the way back to one put away. */
function AssistantPlace({ shut }: { shut: boolean }) {
  const open = assistantWindow.use()
  const hidden = assistantHidden.use()
  const [told, setTold] = useState(false)
  const was = useRef(hidden)
  useEffect(() => {
    if (was.current === hidden) return
    was.current = hidden
    setTold(!!hidden)
    if (!hidden) return
    const timer = setTimeout(() => setTold(false), TOLD_MS)
    return () => clearTimeout(timer)
  }, [hidden])
  // Not before an exam, nor in «اختبر نفسك»: an open one leaves (D20, D128).
  useEffect(() => {
    if (shut) closeAssistant()
  }, [shut])

  if (open && !shut) {
    const window = (
      <Suspense fallback={null}>
        <AssistantWindow {...open} />
      </Suspense>
    )
    return open.inside?.isConnected ? createPortal(window, open.inside) : window
  }
  return (
    <div role="status">
      {told && !shut && (
        <p className="app-tell as-told">
          أُخفي مساعدك. تجده في الإعدادات.
          <button type="button" onClick={() => hideAssistant(false)}>
            أظهره
          </button>
        </p>
      )}
    </div>
  )
}
const TOLD_MS = 6000

/** The one key of the assistant. It opens its window, and closes it. */
export function Assistant({
  where,
}: {
  /** At the corner of a wide screen, in a phone's bar, in the line of the open book, or on MathLab. */
  where: "corner" | "bar" | "line" | "sheet"
}) {
  const inBar = where === "bar"
  const open = assistantWindow.use()
  const key = useRef<HTMLButtonElement>(null)
  // The window gives the focus back to the key that opened it.
  const opened = useRef(false)
  useEffect(() => {
    if (opened.current && !open) key.current?.focus({ preventScroll: true })
    if (!open) opened.current = false
  }, [open])
  useEffect(() => {
    if (where !== "sheet") return
    // The full screen it was opened in goes, and the window stays.
    return () => {
      const open = assistantWindow.get()
      if (open) assistantWindow.set({ ...open, inside: undefined })
    }
  }, [where])
  if (assistantHidden.use()) return null
  return (
    <button
      ref={key}
      type="button"
      data-assistant
      aria-haspopup="dialog"
      aria-expanded={!!open}
      aria-label={inBar ? undefined : "اسأل مساعدك"}
      title={inBar ? undefined : "اسأل مساعدك"}
      onClick={() => {
        if (open) return closeAssistant()
        opened.current = true
        const inside = key.current?.closest("dialog") ?? undefined
        assistantWindow.set({ large: false, inside })
      }}
      className={
        {
          bar: "fr-place",
          line: "app-square",
          corner: "fr-ask",
          sheet: "ml-ask",
        }[where]
      }
    >
      <AssistantMark
        size={{ bar: 28, line: 32, corner: 56, sheet: 56 }[where]}
      />
      {inBar && <span className="fr-name">مساعدك</span>}
    </button>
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

/** A screen of the account: its name, and one column on the sheet. */
export function AccountPage({
  title,
  back,
  children,
}: {
  title: string
  back?: LinkProps["to"]
  children: React.ReactNode
}) {
  return (
    <>
      <TitleRow
        back={
          back && (
            <Link to={back} aria-label="رجوع" className="app-square">
              <Icon name="back" size={24} />
            </Link>
          )
        }
      >
        {title}
      </TitleRow>
      <AppSheet className="app-sheet-plain">
        <div className="flex w-full max-w-160 flex-col gap-5">{children}</div>
      </AppSheet>
    </>
  )
}

/** The white sheet with its panel and its canvas, or with one thing in it. */
export function AppSheet({
  className,
  ...props
}: React.ComponentProps<"main">) {
  return <main className={cn("app-sheet", className)} {...props} />
}
