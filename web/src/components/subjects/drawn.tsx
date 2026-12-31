/** The lines these screens need beside the ones of `components/app/icon.tsx`. */
export const DRAWN = {
  search: "M11 4a7 7 0 1 0 0 14a7 7 0 1 0 0-14M16 16l4.500 4.500",
  exam: "M7 3.500h10v17H7zM10 8h4M10 12h4M10 16h2",
  plus: "M12 5v14M5 12h14",
  tick: "M5 12.500l4.500 4.500L19 7.500",
}

export function Drawn({ d, size = 16 }: { d: string; size?: 16 | 24 }) {
  return (
    <svg
      aria-hidden="true"
      width={size}
      height={size}
      viewBox="0 0 24 24"
      className="app-icon"
    >
      <path d={d} />
    </svg>
  )
}
