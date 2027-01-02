import { type QueryClient, useQuery } from "@tanstack/react-query"
import {
  createRootRouteWithContext,
  Outlet,
  useRouterState,
} from "@tanstack/react-router"

import { isEntryPage, useOutside } from "@/lib/look"
import { meQuery } from "@/lib/student"

export const Route = createRootRouteWithContext<{ queryClient: QueryClient }>()(
  { component: Root },
)

function Root() {
  const path = useRouterState({
    select: ({ resolvedLocation, location }) =>
      (resolvedLocation ?? location).pathname,
  })
  const { data: me } = useQuery({ ...meQuery, enabled: false })
  // At the first address a visitor has the landing page, and a student a home.
  useOutside(isEntryPage(path) || (path === "/" && me === null))
  return <Outlet />
}
