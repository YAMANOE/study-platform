import { type QueryClient, queryOptions } from "@tanstack/react-query"

import { getDevices, getMe } from "@/lib/api"
import { forgetWork } from "@/lib/practice"

export const meQuery = queryOptions({
  queryKey: ["me"],
  queryFn: getMe,
  staleTime: 60_000,
})

export const devicesQuery = queryOptions({
  queryKey: ["devices"],
  queryFn: getDevices,
})

/** Siblings share devices (D157): leave nothing of the previous student. */
export function forgetStudent(queryClient: QueryClient) {
  // Set and not cleared: the shell watches this one, and leaves when it is null.
  queryClient.setQueryData(meQuery.queryKey, null)
  queryClient.removeQueries({
    predicate: ({ queryKey }) => queryKey[0] !== meQuery.queryKey[0],
  })
  queryClient.getMutationCache().clear()
  forgetWork()
}
