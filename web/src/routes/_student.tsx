import { useQuery, useQueryClient } from "@tanstack/react-query"
import {
  createFileRoute,
  Outlet,
  redirect,
  useMatches,
  useNavigate,
} from "@tanstack/react-router"
import { lazy, Suspense, useEffect } from "react"

import { AppFrame, type Place } from "@/components/app/frame"
import { AuthScreen } from "@/components/auth-screen"
import { useExamPlace } from "@/components/exam/place"
import { FieldFirst } from "@/components/field-form"
import { Sky } from "@/components/screen"
import { Button } from "@/components/ui/button"
import { needsField, studyFieldsQuery } from "@/lib/fields"
import { useInside } from "@/lib/look"
import { displaced } from "@/lib/notices"
import { hasUnsavedWork } from "@/lib/practice"
import { leaveForAnother, meQuery } from "@/lib/student"
import { usePageTitle } from "@/lib/use-page-title"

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

const PLAN = [
  "/_student/today",
  "/_student/week",
  "/_student/left/$bookId",
  "/_student/task/$taskId",
  "/_student/arrange",
]

/** The open book has the whole screen, unless there is none to open. */
const READER = "/_student/book/$bookId/$page"

/** «اختبر نفسك»: no help before it is handed in (D128). */
const SELF_TEST = "/_student/book/$bookId/lesson/$first_/test"

/** Which of the four places a screen belongs to. Those of the account, to none. */
function placeOf(route = ""): Place | undefined {
  if (route === "/_student/") return "/"
  if (PLAN.includes(route)) return "/today"
  if (/^\/_student\/(progress|exams|result)/.test(route)) return "/progress"
  if (/^\/_student\/(subjects|book)/.test(route)) return "/subjects"
  return undefined
}

function StudentShell() {
  const navigate = useNavigate()
  const queryClient = useQueryClient()
  const { data: me } = useQuery(meQuery)
  const locked = displaced.use()
  const last = useMatches().at(-1)
  const route = last?.routeId
  const exam = useExamPlace()
  const fieldless = !!me && needsField(me)
  const fields = useQuery({ ...studyFieldsQuery, enabled: fieldless })
  useInside()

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
  if (fieldless && fields.isPending) return <Sky />
  // A list that does not come keeps nobody out: they are asked another time.
  if (fieldless && fields.data)
    return (
      <AppFrame me={me} assistant={false}>
        <FieldFirst fields={fields.data} />
      </AppFrame>
    )
  return (
    <AppFrame
      me={me}
      current={placeOf(route)}
      assistant={!exam?.start && route !== SELF_TEST}
      bare={route === READER && last?.status !== "error"}
    >
      <Outlet />
    </AppFrame>
  )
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
