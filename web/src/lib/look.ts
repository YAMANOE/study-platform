import { useLayoutEffect, useSyncExternalStore } from "react"

/**
 * Light, dark, or as the device is set. Kept on this device alone. index.html
 * reads the same key before the first paint, so that nothing flashes.
 */
export const LOOKS = ["light", "dark", "auto"] as const
export type Look = (typeof LOOKS)[number]

const KEY = "look"
const system = matchMedia("(prefers-color-scheme: dark)")
const watchers = new Set<() => void>()
/** Entry pages keep their own colours: only the signed-in app has a dark mode. */
let inside = false

function read(): Look {
  try {
    const kept = localStorage.getItem(KEY)
    return LOOKS.find((one) => one === kept) ?? "auto"
  } catch {
    return "auto"
  }
}
let look = read()

const isDark = () => look === "dark" || (look === "auto" && system.matches)

function paint() {
  const root = document.documentElement
  const dark = inside && isDark()
  if (dark) root.dataset.theme = "dark"
  else delete root.dataset.theme
  const set = (name: string, content: string) =>
    document
      .querySelector(`meta[name=${name}]`)
      ?.setAttribute("content", content)
  set("color-scheme", dark ? "dark" : "light")
  set("theme-color", dark ? "#0B1A33" : inside ? "#EAF4FE" : "#CFE7FE")
  for (const watcher of watchers) watcher()
}
system.addEventListener("change", paint)
// Another tab of the same device.
window.addEventListener("storage", ({ key }) => {
  if (key !== KEY && key !== null) return
  look = read()
  paint()
})

export function setLook(next: Look) {
  look = next
  try {
    localStorage.setItem(KEY, next)
  } catch {
    // Private windows can refuse. It then holds until the page is closed.
  }
  paint()
}

const watch = (watcher: () => void) => {
  watchers.add(watcher)
  return () => {
    watchers.delete(watcher)
  }
}
export const useLook = () => useSyncExternalStore(watch, () => look)
export const useDark = () => useSyncExternalStore(watch, isDark)

function setInside(next: boolean) {
  inside = next
  paint()
}

/** For a screen of the signed-in app. */
export function useInside() {
  useLayoutEffect(() => setInside(true), [])
}

/** Which pages these are. One with the script of index.html. */
export const isEntryPage = (path: string) =>
  /^\/(login|signup|recover|consent|soon|dev)(\/|$)/.test(path)

/** For a page before the log-in, whatever index.html took it for. */
export function useOutside(outside: boolean) {
  useLayoutEffect(() => {
    if (outside) setInside(false)
  }, [outside])
}
