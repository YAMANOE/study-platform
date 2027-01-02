/** The strokes the entry screens draw their small signs with. */
export const ICONS = {
  back: "M4 12h16M14 6l6 6-6 6",
  tick: "M6.500 12.500l3.700 3.700L17.500 8.500",
  tickRing:
    "M6.500 12.500l3.700 3.700L17.500 8.500M12 2.500a9.500 9.500 0 1 0 0 19a9.500 9.500 0 1 0 0-19",
  alert:
    "M12 7.500v5.500M12 16.500v.01M12 2.500a9.500 9.500 0 1 0 0 19a9.500 9.500 0 1 0 0-19",
  wait: "M12 3a9 9 0 1 1-9 9",
  copy: "M9 9h11v11H9zM5 15H4V4h11v1",
  done: "M5 12.500l4.500 4.500L19 7",
} as const

export function Icon({
  of,
  size = 22,
  className = "",
}: {
  of: keyof typeof ICONS
  size?: number
  className?: string
}) {
  return (
    <svg
      className={`ic ${className}`}
      aria-hidden="true"
      width={size}
      height={size}
      viewBox="0 0 24 24"
    >
      <path d={ICONS[of]} />
    </svg>
  )
}
