import { useEffect, useState } from "react"

/**
 * D123: the account's code once, barely visible, in the blank after the
 * question and never on it. It changes its place from minute to minute.
 */
export function CodeMark({ code }: { code: string }) {
  const [minute, setMinute] = useState(() => Math.floor(Date.now() / 60_000))
  useEffect(() => {
    const timer = setInterval(() => setMinute((value) => value + 1), 60_000)
    return () => clearInterval(timer)
  }, [])
  return (
    <p aria-hidden="true" data-watermark className="xm-code">
      <span style={{ insetInlineStart: `${(minute * 17) % 80}%` }}>{code}</span>
    </p>
  )
}
