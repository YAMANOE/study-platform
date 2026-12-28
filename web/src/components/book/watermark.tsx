import { useEffect, useId, useState } from "react"

/**
 * D123: the account's code, repeated and barely visible, moving from time to
 * time. It lets every tap through and is fainter than anything it crosses.
 */
export function Watermark({ code }: { code: string }) {
  const id = useId()
  const [shift, setShift] = useState(() => Math.floor(Date.now() / 60_000))
  useEffect(() => {
    const timer = setInterval(() => setShift((value) => value + 1), 60_000)
    return () => clearInterval(timer)
  }, [])

  return (
    <svg
      aria-hidden="true"
      data-watermark
      className="pointer-events-none absolute inset-0 size-full text-ink opacity-6"
    >
      <defs>
        <pattern
          id={id}
          width="170"
          height="130"
          patternUnits="userSpaceOnUse"
          patternTransform={`translate(${(shift * 37) % 170} ${(shift * 53) % 130}) rotate(-24)`}
        >
          <text
            x="85"
            y="65"
            textAnchor="middle"
            direction="rtl"
            fill="currentColor"
            className="text-meta"
          >
            {code}
          </text>
        </pattern>
      </defs>
      <rect width="100%" height="100%" fill={`url(#${id})`} />
    </svg>
  )
}
