import { type QueryClient, queryOptions } from "@tanstack/react-query"

import {
  ApiError,
  type Book,
  getConsent,
  getMyPlan,
  getPlans,
  type MyPlan,
} from "@/lib/api"

export const plansQuery = queryOptions({
  queryKey: ["plans"],
  queryFn: getPlans,
  staleTime: Number.POSITIVE_INFINITY,
})

export const myPlanQuery = queryOptions({
  queryKey: ["my-plan"],
  queryFn: getMyPlan,
})

export const consentQuery = queryOptions({
  queryKey: ["consent"],
  queryFn: getConsent,
})

const LOCKS = [
  "consent_required",
  "subscription_required",
  "feature_not_in_plan",
  "quota_exhausted",
] as const

/** Why the API keeps a feature closed, with its own words for the student. */
export type Lock = { code: (typeof LOCKS)[number]; message: string }

/** A locked feature is an answer and not a failure: it has a next step. */
export function lockOf(error: unknown): Lock | undefined {
  if (!(error instanceof ApiError) || error.status !== 403) return undefined
  const code = LOCKS.find((one) => one === error.code)
  const { message } = (error.body ?? {}) as { message?: unknown }
  return code && typeof message === "string" ? { code, message } : undefined
}

/** Whether the pages outside the trial lesson are closed to this student. */
export const booksLocked = (mine: MyPlan | undefined) =>
  mine?.features.some(({ key, open }) => key === "book.full_page" && !open) ??
  false

/** Where the trial lesson of a book's subject begins, if one is chosen. */
export function trialOf(books: Book[] | undefined, bookId: string) {
  const own = books?.find(({ id }) => id === bookId)
  const found = books?.find(
    ({ title, grade, trial_lesson }) =>
      trial_lesson && title === own?.title && grade === own.grade,
  )
  return (
    found?.trial_lesson && {
      bookId: found.id,
      page: found.trial_lesson.first_page,
    }
  )
}

/** Consent opens and closes everything: nothing read before it is kept. */
export function standingChanged(queryClient: QueryClient) {
  queryClient.removeQueries({
    predicate: ({ queryKey }) =>
      !["me", "consent"].includes(String(queryKey[0])),
  })
  return queryClient.invalidateQueries(consentQuery)
}
