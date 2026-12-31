import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import {
  createFileRoute,
  Link,
  Outlet,
  redirect,
  useMatch,
  useMatches,
  useNavigate,
} from "@tanstack/react-router"
import { lazy, Suspense, useEffect } from "react"

import { AppFrame } from "@/components/app/frame"
import { AuthScreen } from "@/components/auth-screen"
import { useExamPlace } from "@/components/exam/place"
import { TabBar, TopNavigation } from "@/components/navigation"
import { Sheet, Sky } from "@/components/screen"
import { Button } from "@/components/ui/button"
import { logout } from "@/lib/api"
import { displaced } from "@/lib/notices"
import { hasUnsavedWork } from "@/lib/practice"
import { forgetStudent, leaveForAnother, meQuery } from "@/lib/student"
import { usePageTitle } from "@/lib/use-page-title"
import { apiErrorMessage } from "@/lib/validation"

/** The shell around every page that needs a signed-in student. */
export const Route = createFileRoute("/_student")({
  beforeLoad: async ({ context, location }) => {
    const me = await context.queryClient.ensureQueryData(meQuery)
    // A visitor's home is the landing page. Every other page asks to log in.
    if (!me && location.pathname !== "/") throw redirect({ to: "/login" })
    return { visitor: !me }
  },
  component: Home,
})

// Of its own file: a student never loads it.
const Landing = lazy(() =>
  import("@/components/entry/landing").then((file) => ({
    default: file.Landing,
  })),
)

function Home() {
  const { visitor } = Route.useRouteContext()
  if (!visitor) return <StudentShell />
  return (
    <Suspense fallback={null}>
      <Landing />
    </Suspense>
  )
}

/** «موادي» and what it leads to, in the calm frame like the book. */
const SUBJECTS = [
  "/_student/subjects",
  "/_student/subjects_/$grade/$title",
  "/_student/book/$bookId/lesson/$first",
  "/_student/book/$bookId/lesson/$first_/summary",
  "/_student/book/$bookId/lesson/$first_/test",
]

const ACCOUNT = [
  { to: "/plan", label: "باقتي" },
  { to: "/devices", label: "أجهزتي" },
] as const

function StudentShell() {
  const navigate = useNavigate()
  const queryClient = useQueryClient()
  const { data: me } = useQuery(meQuery)
  const locked = displaced.use()
  // The book is in the calm frame (D257). The other screens follow it one by one.
  const page = useMatch({
    from: "/_student/book/$bookId/$page",
    shouldThrow: false,
  })
  const index = useMatch({
    from: "/_student/book/$bookId/",
    shouldThrow: false,
  })
  const place = calmPlace(useMatches().at(-1)?.routeId)
  const subjects = useMatches({
    select: (all) => all.some(({ routeId }) => SUBJECTS.includes(routeId)),
  })
  const exam = useExamPlace()
  const logoutMutation = useMutation({
    mutationFn: logout,
    onSuccess: () => forgetStudent(queryClient),
  })

  // Also covers a session that ended elsewhere: the query refetches on focus.
  useEffect(() => {
    if (me === null) navigate({ to: "/login" })
  }, [me, navigate])

  if (!me) return <Sky />
  if (locked)
    return (
      <AccountLocked
        name={me.name}
        onSwitch={() => leaveForAnother(queryClient)}
      />
    )

  const leave = () => {
    if (!logoutMutation.isPending) logoutMutation.mutate()
  }
  const refused =
    logoutMutation.isError &&
    `ما زلت داخل حسابك. ${apiErrorMessage(logoutMutation.error)}`

  if (page || index || place || subjects || exam)
    return (
      <AppFrame
        name={me.name}
        current={exam ? "/progress" : (place ?? "/subjects")}
        assistant={!exam?.start}
        menu={
          <>
            {ACCOUNT.map(({ to, label }) => (
              <Link key={to} to={to} className="app-menu-line">
                {label}
              </Link>
            ))}
            <button
              type="button"
              aria-disabled={logoutMutation.isPending}
              onClick={leave}
              className="app-menu-line"
            >
              تسجيل الخروج
            </button>
            <p role="alert" className="app-no max-w-64 not-empty:p-3">
              {refused}
            </p>
          </>
        }
      >
        <Outlet />
      </AppFrame>
    )

  return (
    <Sky className="app-inside">
      <header className="flex items-center gap-5 px-5 pt-3.5 pb-1.5 lg:px-9">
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
          onClick={leave}
          className="min-h-11 flex-none rounded-chip text-meta font-bold text-brand-link active:text-brand-pressed"
        >
          تسجيل الخروج
        </button>
      </header>
      <p
        role="alert"
        className="px-5 text-meta text-wrong not-empty:pb-1.5 lg:px-9 lg:text-end"
      >
        {refused}
      </p>
      {/* The bottom padding keeps the last line above the phone tab bar. */}
      <Sheet className="pb-24 lg:mx-6 lg:mt-1.5 lg:mb-6 lg:pb-9">
        <Outlet />
      </Sheet>
      <TabBar />
    </Sky>
  )
}

/** The tab of a screen of «خطتي» or «تقدّمي», both in the calm frame. */
function calmPlace(route = "") {
  if (route.startsWith("/_student/progress")) return "/progress"
  return [
    "/_student/",
    "/_student/week",
    "/_student/left/$bookId",
    "/_student/task/$taskId",
    "/_student/arrange",
  ].includes(route)
    ? "/"
    : undefined
}

/**
 * A sibling signed in on this browser in another tab (D157): nothing of this
 * account is shown, and what was not saved waits here for its owner.
 */
function AccountLocked({
  name,
  onSwitch,
}: {
  name: string
  onSwitch: () => void
}) {
  usePageTitle("أُقفل هذا الحساب")
  const waiting = hasUnsavedWork()
  // Closing the tab is what would lose it.
  useEffect(() => {
    if (!waiting) return
    const warn = (event: BeforeUnloadEvent) => event.preventDefault()
    window.addEventListener("beforeunload", warn)
    return () => window.removeEventListener("beforeunload", warn)
  }, [waiting])
  return (
    <AuthScreen title="أُقفل هذا الحساب">
      <div data-account-locked className="flex flex-col gap-5">
        <p role="status" className="text-body">
          فُتح حساب آخر على هذا الجهاز، فأُقفل حساب <bdi>{name}</bdi>.
        </p>
        {waiting && (
          <p className="text-body">
            في هذه الصفحة كتابة لم تُحفظ. تبقى محمية ولا تُرسل من الحساب الآخر،
            وتُحفظ عندما يدخل صاحبها من هنا. لا تغلق الصفحة قبل ذلك.
          </p>
        )}
        <Button onClick={onSwitch}>تبديل الحساب</Button>
      </div>
    </AuthScreen>
  )
}
