import { useQuery } from "@tanstack/react-query"
import { Link } from "@tanstack/react-router"

import { Button } from "@/components/ui/button"
import { booksQuery } from "@/lib/library"
import { type Lock, trialOf } from "@/lib/plan"
import { cn } from "@/lib/utils"

/** What the student can do about each lock. */
const STEPS: Record<
  Lock["code"],
  { to: "/plan" | "/plan/consent"; label: string }
> = {
  consent_required: { to: "/plan/consent", label: "اطلب الموافقة" },
  subscription_required: { to: "/plan", label: "افتح باقتي" },
  feature_not_in_plan: { to: "/plan", label: "افتح باقتي" },
  // «نفاد الحصة»: the rest stays open, and nothing asks for an upgrade.
  quota_exhausted: { to: "/plan", label: "افتح باقتي" },
}

export function LockIcon({ className }: { className?: string }) {
  return (
    <svg
      aria-hidden="true"
      width="24"
      height="24"
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="2"
      strokeLinecap="round"
      strokeLinejoin="round"
      className={cn("flex-none", className)}
    >
      <path d="M6 11h12v9H6zM8.500 11V8a3.500 3.500 0 017 0v3" />
    </svg>
  )
}

/**
 * Something the student may not open now, in place of it: what is locked, why
 * in the API's words, and the next step. It is no error, so it looks like none.
 */
export function Locked({
  lock,
  title,
  level = 1,
  bookId,
}: {
  lock: Lock
  title: string
  level?: 1 | 3
  /** Leads to the trial lesson of its subject. */
  bookId?: string
}) {
  const { data: books } = useQuery({ ...booksQuery, enabled: !!bookId })
  const trial = bookId ? trialOf(books, bookId) : undefined
  const { to, label } = STEPS[lock.code]
  const Heading = `h${level}` as const
  return (
    <div data-locked={lock.code} className="flex flex-col gap-3">
      <span className="grid size-14 place-items-center rounded-full bg-brand-tint text-brand-link">
        <LockIcon />
      </span>
      <Heading className="text-title">{title}</Heading>
      <p role="status" className="text-body">
        {lock.message}
      </p>
      <Button
        asChild
        variant={lock.code === "quota_exhausted" ? "quiet" : "primary"}
        className={
          lock.code === "quota_exhausted"
            ? undefined
            : "grid place-items-center text-center lg:min-w-60 lg:self-start"
        }
      >
        <Link to={to}>{label}</Link>
      </Button>
      {trial && (
        <Button asChild variant="quiet">
          <Link
            to="/book/$bookId/$page"
            params={{ bookId: trial.bookId, page: String(trial.page) }}
          >
            افتح الدرس التجريبي
          </Link>
        </Button>
      )}
    </div>
  )
}

/** The same in a line or two, where the rest of the screen stays open. */
export function LockNote({
  lock,
  children,
}: {
  lock: Lock
  children?: React.ReactNode
}) {
  const { to, label } = STEPS[lock.code]
  return (
    <div
      data-locked={lock.code}
      role="status"
      className="flex items-start gap-3 rounded-task bg-brand-tint px-3.5 py-2.5"
    >
      <LockIcon className="mt-0.5 text-brand-link" />
      <div className="min-w-0 flex-1">
        <p className="text-body">{lock.message}</p>
        {children}
        <Button asChild variant="quiet">
          <Link to={to}>{label}</Link>
        </Button>
      </div>
    </div>
  )
}
