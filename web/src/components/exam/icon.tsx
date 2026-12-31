import { cn } from "@/lib/utils"

/** The lines the exam and the explanation add to those of the app's icons. */
const LINES = {
  mark: "M6 21V4h11l-2.500 4 2.500 4H6",
  grid: "M5 5h5v5H5zM14 5h5v5h-5zM5 14h5v5H5zM14 14h5v5h-5z",
  no: "M7 7l10 10M17 7L7 17",
  yes: "M5 12.500l4.500 4.500L19 7",
  dash: "M7 12h10",
  draft: "M5 19l1-4L16 5l3 3L9 18zM14 7l3 3",
  video: "M4 6h16v12H4zM10 9.500v5l4-2.500z",
  exam: "M7 4h10v16H7zM10 9h4M10 13h4",
  time: "M4 12h16M7 8v8M12 5v14M17 8v8",
  again: "M4 7h10v13H4zM10 7V4h10v13h-6",
  tip: "M12 4a6 6 0 0 1 3 11v2H9v-2a6 6 0 0 1 3-11zM10 20h4",
  before: "M9.500 6l6 6-6 6",
  rewind: "M8 5L4 9l4 4M4 9h9a6 6 0 0 1 0 12H8",
  words:
    "M3.500 5.500h17v13h-17zM7 11h4M13.500 11H17M7 14.500h6M15.500 14.500H17",
  play: "M8 5.500l10 6.500-10 6.500z",
  pause: "M9 6v12M15 6v12",
  pen: "M4 20l1-4.500L16 4.500l3.500 3.500L8.500 19zM14 6.500l3.500 3.500",
  rubber: "M9 19l-5-5L13.500 4.500l6 6L11 19zM8.500 9.500l6 6M9 19h11",
  forward: "M16 5l4 4-4 4M20 9h-9a6 6 0 0 0 0 12h5",
  wipe: "M4 7h16M4 12h7M4 17h16M15 10l4 4M19 10l-4 4",
  keys: "M3.500 6h17v12h-17zM7 10h.01M11 10h.01M15 10h2M7 14h10",
  sheets: "M6 3.500h9l3 3V20H6zM9 11h6M9 15h4",
}

export function Sign({
  name,
  size = 16,
  className,
}: {
  name: keyof typeof LINES
  size?: 12 | 16 | 24
  className?: string
}) {
  return (
    <svg
      aria-hidden="true"
      width={size}
      height={size}
      viewBox="0 0 24 24"
      className={cn("app-icon", className)}
    >
      <path d={LINES[name]} />
    </svg>
  )
}
