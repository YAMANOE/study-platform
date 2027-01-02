import { useEffect, useState } from "react"

/** A shorter wait goes by without a word. */
const QUIET_MS = 3000

/** The server asked to wait, and the page goes on by itself afterwards. */
export function TooFast() {
  const [lasts, setLasts] = useState(false)
  useEffect(() => {
    const timer = setTimeout(() => setLasts(true), QUIET_MS)
    return () => clearTimeout(timer)
  }, [])
  return (
    lasts && (
      <p role="status" data-too-fast className="px-4 text-body lg:px-0">
        فتحت صفحات كثيرة بسرعة. انتظر قليلًا، وتظهر الصفحة وحدها.
      </p>
    )
  )
}
