import { useSyncExternalStore } from "react"

/** One with the media query of styles/app-system.css. */
const small = matchMedia("(max-width: 860px)")

const watch = (changed: () => void) => {
  small.addEventListener("change", changed)
  return () => small.removeEventListener("change", changed)
}

/** Whether the screen is a phone's: the page is read whole first, then larger. */
export const useSmall = () => useSyncExternalStore(watch, () => small.matches)
