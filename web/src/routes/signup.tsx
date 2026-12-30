import {
  createFileRoute,
  Outlet,
  redirect,
  useChildMatches,
} from "@tanstack/react-router"

import { type Look, Sky } from "@/components/entry/stage"
import { meQuery, newCodeQuery } from "@/lib/student"

const CODE = "/signup/code"

/**
 * The four steps of a new account, each at an address of its own. The sky
 * behind them is one, and does not start again with every step.
 */
export const Route = createFileRoute("/signup")({
  beforeLoad: async ({ context: { queryClient }, location }) => {
    // If the API does not answer, still show the form: it reports the problem.
    const me = await queryClient.ensureQueryData(meQuery).catch(() => null)
    const atCode = location.pathname === CODE
    if (!me) {
      if (atCode) throw redirect({ to: "/signup", replace: true })
      return
    }
    // The account is made. Its code is on the screen this once, so no other
    // step opens until the student says that it is kept.
    if (queryClient.getQueryData(newCodeQuery.queryKey)) {
      if (!atCode) throw redirect({ to: CODE, replace: true })
      return
    }
    throw redirect({ to: atCode ? "/recovery-code" : "/", replace: true })
  },
  component: SignupSteps,
})

const LOOKS: Record<string, Look | undefined> = {
  "/signup/": "at-account",
  "/signup/verify": "at-verify",
  "/signup/class": "at-class",
  "/signup/code": "at-code",
}

function SignupSteps() {
  const look = useChildMatches({
    select: (matches) => LOOKS[matches[0]?.routeId ?? ""] ?? "at-account",
  })
  return (
    <div className="entry">
      <Sky look={look} />
      <Outlet />
    </div>
  )
}
