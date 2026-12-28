import { Link, type LinkProps } from "@tanstack/react-router"

import { cn } from "@/lib/utils"

// Order and icons are fixed by DESIGN.md.
const DESTINATIONS: { to: LinkProps["to"]; label: string; icon: string }[] = [
  { to: "/", label: "خطتي", icon: "M19 4v16M14 6H5M14 12H8M14 18H5" },
  {
    to: "/subjects",
    label: "موادي",
    icon: "M12 7c-2-1.7-5-2-8-2v13c3 0 6 .3 8 2 2-1.700 5-2 8-2V5c-3 0-6 .3-8 2zM12 7v13",
  },
  {
    to: "/progress",
    label: "تقدّمي",
    icon: "M20 17l-5.500-6-4 4L4 7M4 12V7h5",
  },
]

function Destinations({ className }: { className: string }) {
  return DESTINATIONS.map(({ to, label, icon }) => (
    <Link
      key={label}
      to={to}
      activeOptions={{ exact: to === "/" }}
      // The router sets aria-current="page" on the open destination.
      className={cn(
        "flex items-center justify-center rounded-chip text-meta text-ink-secondary aria-[current=page]:font-bold aria-[current=page]:text-brand-link",
        className,
      )}
    >
      {({ isActive }) => (
        <>
          <svg
            aria-hidden="true"
            width="24"
            height="24"
            viewBox="0 0 24 24"
            fill="none"
            stroke="currentColor"
            strokeWidth={isActive ? 2.2 : 1.8}
            strokeLinecap="round"
            strokeLinejoin="round"
          >
            <path d={icon} />
          </svg>
          {label}
        </>
      )}
    </Link>
  ))
}

/** Phone: the bottom tab bar. */
export function TabBar() {
  return (
    <nav
      aria-label="التنقّل"
      className="glass-tabs fixed inset-x-0 bottom-0 grid grid-cols-3 px-4 pt-1.5 pb-[max(10px,env(safe-area-inset-bottom))] lg:hidden"
    >
      <Destinations className="min-h-13.5 flex-col gap-0.5" />
    </nav>
  )
}

/** From 1024px: the same three destinations in the top bar. */
export function TopNavigation() {
  return (
    <nav aria-label="التنقّل" className="hidden gap-2 lg:flex">
      <Destinations className="min-h-11 gap-2 px-3" />
    </nav>
  )
}
