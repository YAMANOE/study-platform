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
