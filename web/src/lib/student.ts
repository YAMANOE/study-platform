import { type QueryClient, queryOptions } from "@tanstack/react-query"

import {
  getDevices,
  getMe,
  getRecoveryCodeStatus,
  getSessions,
  getStudyDevice,
} from "@/lib/api"
import { forgetAssistant, meetStudent } from "@/lib/assistant"
import { displaced, studyStop } from "@/lib/notices"
import { tell } from "@/lib/planner"
import { forgetWork, resumeWork } from "@/lib/practice"
import { forgetDraft } from "@/lib/signup"

/** Whose work and pages this tab holds, also after they were signed out. */
let owner: string | undefined

export const meQuery = queryOptions({
  queryKey: ["me"],
  queryFn: async ({ client }) => {
    const me = await getMe()
    if (!me) return me
    if (owner && owner !== me.id) forgetPages(client)
    owner = me.id
    meetStudent(me.id)
    // The student is back: what waited for them can be saved now.
    if (displaced.get()) resumeWork()
    displaced.set(undefined)
    return me
  },
  staleTime: 60_000,
})

export const devicesQuery = queryOptions({
  queryKey: ["devices"],
  queryFn: getDevices,
})

/** Which device studies now (D160). */
export const studyQuery = queryOptions({
  queryKey: ["study-device"],
  queryFn: getStudyDevice,
})

export const sessionsQuery = queryOptions({
  queryKey: ["sessions"],
  queryFn: getSessions,
})

export const recoveryCodeQuery = queryOptions({
  queryKey: ["recovery-code"],
  queryFn: getRecoveryCodeStatus,
})

/** The code just issued, until the student says that it is kept. */
export const newCodeQuery = queryOptions({
  queryKey: ["new-recovery-code"],
  queryFn: (): string | null => null,
  staleTime: Number.POSITIVE_INFINITY,
  gcTime: Number.POSITIVE_INFINITY,
})

/**
 * Everything of a student that outlives a screen. A new store of the kind is
 * emptied here, and tried in tests/two-siblings.spec.ts.
 */
function forgetPages(queryClient: QueryClient) {
  queryClient.removeQueries({
    predicate: ({ queryKey }) => queryKey[0] !== meQuery.queryKey[0],
  })
  studyStop.set(undefined)
  forgetWork()
  forgetAssistant()
  // «تراجع» of the plan would undo it in another's.
  tell()
}

/**
 * A sibling signed in on this browser in another tab, and this page is locked.
 * What was not saved stays here for its owner, and is sent to nobody (D157).
 */
export function leaveForAnother(queryClient: QueryClient) {
  queryClient.setQueryData(meQuery.queryKey, null)
}

/** Siblings share devices (D157): leave nothing of the previous student. */
export function forgetStudent(queryClient: QueryClient) {
  // Set and not cleared: the shell watches this one, and leaves when it is null.
  queryClient.setQueryData(meQuery.queryKey, null)
  queryClient.getMutationCache().clear()
  // Of a sign-up that was begun here and left: a name, a phone and an email.
  forgetDraft()
  forgetPages(queryClient)
}
