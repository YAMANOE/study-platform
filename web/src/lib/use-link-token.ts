import { useSyncExternalStore } from "react"

const watch = (changed: () => void) => {
  window.addEventListener("hashchange", changed)
  return () => window.removeEventListener("hashchange", changed)
}

/** What follows `#`. Browsers do not send it, so no server logs it. */
function token() {
  const raw = window.location.hash.slice(1)
  try {
    // Some messaging apps write the `=` at its end as `%3D`.
    return decodeURIComponent(raw)
  } catch {
    return raw
  }
}

export const useLinkToken = () => useSyncExternalStore(watch, token)
