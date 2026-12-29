import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import {
  createFileRoute,
  Link,
  Outlet,
  redirect,
  useMatch,
  useNavigate,
} from "@tanstack/react-router"
import { useEffect } from "react"

import { TabBar, TopNavigation } from "@/components/navigation"
import { Sheet, Sky } from "@/components/screen"
import { logout } from "@/lib/api"
import { forgetStudent, meQuery } from "@/lib/student"
import { cn } from "@/lib/utils"
import { apiErrorMessage } from "@/lib/validation"

/** The shell around every page that needs a signed-in student. */
export const Route = createFileRoute("/_student")({
  beforeLoad: async ({ context }) => {
    const me = await context.queryClient.ensureQueryData(meQuery)
    if (!me) throw redirect({ to: "/login" })
  },
  component: StudentShell,
})

const ACCOUNT = [
  { to: "/plan", label: "باقتي" },
  { to: "/devices", label: "أجهزتي" },
] as const

function StudentShell() {
  const navigate = useNavigate()
  const queryClient = useQueryClient()
  const { data: me } = useQuery(meQuery)
  // On a phone the open book needs the height; its own bar has the way back.
  const readingBook = useMatch({
    from: "/_student/book/$bookId/$page",
    shouldThrow: false,
  })
  const logoutMutation = useMutation({
    mutationFn: logout,
    onSuccess: () => forgetStudent(queryClient),
  })

  // Also covers a session that ended elsewhere: the query refetches on focus.
  useEffect(() => {
    if (me === null) navigate({ to: "/login" })
  }, [me, navigate])

  if (!me) return <Sky />

  return (
    <Sky>
      <header
        className={cn(
          "flex items-center gap-5 px-5 pt-3.5 pb-1.5 lg:px-9",
          readingBook && "max-lg:hidden",
        )}
      >
        <TopNavigation />
        <p className="min-w-0 flex-1 truncate text-section lg:text-end">
          <bdi>{me.name}</bdi>
        </p>
        {ACCOUNT.map(({ to, label }) => (
          <Link
            key={to}
            to={to}
            className="flex min-h-11 min-w-11 flex-none items-center justify-center rounded-chip text-meta font-bold text-brand-link active:text-brand-pressed"
          >
            {label}
          </Link>
        ))}
        <button
          type="button"
          aria-disabled={logoutMutation.isPending}
          onClick={() => {
            if (!logoutMutation.isPending) logoutMutation.mutate()
          }}
          className="min-h-11 flex-none rounded-chip text-meta font-bold text-brand-link active:text-brand-pressed"
        >
          تسجيل الخروج
        </button>
      </header>
      <p
        role="alert"
        className="px-5 text-meta text-wrong not-empty:pb-1.5 lg:px-9 lg:text-end"
      >
        {logoutMutation.isError &&
          `ما زلت داخل حسابك. ${apiErrorMessage(logoutMutation.error)}`}
      </p>
      {/* The bottom padding keeps the last line above the phone tab bar. */}
      <Sheet
        className={cn(
          "pb-24 lg:mx-6 lg:mt-1.5 lg:mb-6 lg:pb-9",
          readingBook && "max-lg:mt-2 max-lg:pt-1 lg:pt-5",
        )}
      >
        <Outlet />
      </Sheet>
      <TabBar />
    </Sky>
  )
}
