import { type QueryClient, queryOptions } from "@tanstack/react-query"

import { getMe } from "@/lib/api"

export const meQuery = queryOptions({
  queryKey: ["me"],
  queryFn: getMe,
  staleTime: 60_000,
})

/** Siblings share devices (D157): leave nothing of the previous student. */
export function forgetStudent(queryClient: QueryClient) {
  queryClient.clear()
  queryClient.setQueryData(meQuery.queryKey, null)
}
