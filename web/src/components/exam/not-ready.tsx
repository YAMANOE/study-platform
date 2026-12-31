import { useCallback, useEffect, useState } from "react"

const TOLD_MS = 4200

/** One short line above everything, gone by itself. Always there to be heard. */
export function useTell() {
  const [told, setTold] = useState<{ text: string }>()
  useEffect(() => {
    if (!told) return
    const timer = setTimeout(() => setTold(undefined), TOLD_MS)
    return () => clearTimeout(timer)
  }, [told])
  return {
    tell: useCallback((text: string) => setTold({ text }), []),
    line: (
      <p role="status" data-told className="app-tell xm-tell">
        {told?.text}
      </p>
    ),
  }
}
