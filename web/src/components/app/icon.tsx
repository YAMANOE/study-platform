import { cn } from "@/lib/utils"

/** The drawn lines of the app's icons, each in a square of 24. */
export const ICONS = {
  plan: "M19 4v16M14 6H5M14 12H8M14 18H5",
  subjects:
    "M12 7c-2-1.7-5-2-8-2v13c3 0 6 .3 8 2 2-1.7 5-2 8-2V5c-3 0-6 .3-8 2zM12 7v13",
  progress: "M20 17l-5.500-6-4 4L4 7M4 12V7h5",
  voice: "M4 10.500v3M8 7v10M12 4v16M16 8v8M20 10.500v3",
  back: "M4 12h16M14 6l6 6-6 6",
  down: "M6 9.500l6 6 6-6",
  next: "M14.500 6l-6 6 6 6",
  play: "M8 5.500v13l10.500-6.500z",
  pen: "M4 20l1-4.500L16 4.500l3.500 3.500L8.500 19zM13.500 7l3.500 3.500",
  flag: "M7 21V4M7 5h11l-2.500 4 2.500 4H7",
  leaf: "M6 3.500h12v17H6zM9.500 8h5M9.500 12h5M9.500 16h5",
  exam: "M7 4h10v16H7zM10 9h4M10 13h4",
  notebook: "M6 4h12v16H6zM10 4v16",
  ready: "M4 20h16M6 20v-5M12 20V10M18 20V5",
  tick: "M5 12.500l4.500 4.500L19 7",
  previous: "M9.500 6l6 6-6 6",
  up: "M6 14.500l6-6 6 6",
  plus: "M12 5v14M5 12h14",
  minus: "M5 12h14",
  pin: "M9 4h6l-1 6 3 3.500H7L10 10zM12 13.500V20",
  move: "M4 8h13M13 4l4 4-4 4M20 16H7M11 12l-4 4 4 4",
  clock:
    "M12 3.500a8.500 8.500 0 1 0 0 17a8.500 8.500 0 1 0 0-17M12 7.500V12l3 2",
  tune: "M4 7h9M19 7h1M4 17h1M11 17h9M16 4.500v5M8 14.500v5",
  remove: "M5 7h14M10 7V4h4v3M7 7l1 13h8l1-13",
  undo: "M9 6L4 11l5 5M4 11h10a5 5 0 0 1 0 10h-3",
  close: "M6 6l12 12M18 6L6 18",
  larger: "M11 4a7 7 0 1 0 0 14a7 7 0 1 0 0-14M16 16l4.500 4.500M11 8v6M8 11h6",
}

export function Icon({
  name,
  size = 16,
  className,
}: {
  name: keyof typeof ICONS
  size?: 16 | 24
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
      <path d={ICONS[name]} />
    </svg>
  )
}
