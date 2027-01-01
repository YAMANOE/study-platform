import { type QueryClient, queryOptions } from "@tanstack/react-query"

import {
  getBookDetail,
  getBookSummaries,
  getCovers,
  getExamDetails,
  getHome,
  getPracticeDetail,
  getTaskDetail,
  type PlanTask,
  pictureUrl,
} from "@/lib/api"
import { DAYS, dayOf, shortDate } from "@/lib/dates"

/** The sheets of details of «لوحتي», as its address names them. */
export const SHEETS = ["answers", "tasks", "books", "exams", "task"] as const
export type SheetName = (typeof SHEETS)[number]

export const homeQuery = queryOptions({
  queryKey: ["home"],
  queryFn: getHome,
})

const detail = {
  // The student comes back from a book or an exam: asked for at each opening.
  staleTime: 0,
  // A lock is an answer, and asking again gives the same one.
  retry: false,
} as const

export const practiceDetailQuery = (first: string, last: string) =>
  queryOptions({
    queryKey: ["home", "practice", first, last],
    queryFn: () => getPracticeDetail(first, last),
    ...detail,
  })
export const taskDetailQuery = (first: string, last: string) =>
  queryOptions({
    queryKey: ["home", "tasks", first, last],
    queryFn: () => getTaskDetail(first, last),
    ...detail,
  })
export const examDetailsQuery = queryOptions({
  queryKey: ["home", "exams"],
  queryFn: () => getExamDetails(1),
  ...detail,
})
export const bookDetailQuery = (id: string) =>
  queryOptions({
    queryKey: ["home", "book", id],
    queryFn: () => getBookDetail(id),
    ...detail,
  })
export const bookSummariesQuery = queryOptions({
  queryKey: ["home", "books"],
  queryFn: getBookSummaries,
})
export const coversQuery = queryOptions({
  queryKey: ["covers"],
  queryFn: getCovers,
  staleTime: 10 * 60_000,
})

export const loadHome = (queryClient: QueryClient) =>
  // Fetched at every visit: the student has just come from a book or an exam.
  queryClient.fetchQuery(homeQuery)

export const coverUrl = (bookId: string) =>
  pictureUrl(`/api/v1/library/books/${encodeURIComponent(bookId)}/cover`)

/** The picture of a page, without taking the page itself (D160). */
export const pagePictureUrl = (bookId: string, page: number, width: number) =>
  pictureUrl(
    `/api/v1/library/books/${encodeURIComponent(bookId)}/pages/${page}/image?width=${width}`,
  )

// --- days -----------------------------------------------------------------------

/** One stretch of a chart: the words under it, and what it is called aloud. */
export type Stretch = { under: string; name: string }

/** «جمعة» under a chart, and «الجمعة 25/12» in words. The last one is today. */
export function dayWords(key: string, today: string): Stretch {
  const at = dayOf(key)
  if (!at) return { under: key, name: key }
  const name = key === today ? "اليوم" : DAYS[at.getDay()]
  return {
    under: key === today ? name : name.replace(/^ال/, ""),
    name: `${name} ${shortDate(at)}`,
  }
}

/** Seven days, named by the last of them. */
export function weekWords(last: string): Stretch {
  const at = dayOf(last)
  const under = at ? shortDate(at) : last
  return { under, name: `الأسبوع حتى ${under}` }
}

/** An axis in round steps, of four at the most, that holds all of these. */
export function axisOf(values: number[]) {
  const top = Math.max(...values, 1)
  for (let ten = 1; ; ten *= 10)
    for (const step of [ten, 2 * ten, 5 * ten])
      if (Math.ceil(top / step) <= 4) {
        const count = Math.max(Math.ceil(top / step), 2)
        return { step, count, max: step * count }
      }
}

// --- words ----------------------------------------------------------------------

export const answersText = ({
  right,
  wrong,
}: {
  right: number
  wrong: number
}) => `${right} صحيحة، ${wrong} خطأ`

/** By its hour. One without an hour comes last. */
export const byHour = (a: PlanTask, b: PlanTask) =>
  (a.start_minute ?? 9999) - (b.start_minute ?? 9999)

/** An exam by its subject too, unless its title says it. */
export const examTitle = ({
  title,
  subject,
}: {
  title: string
  subject: string
}) => (title.includes(subject) ? title : `${subject}، ${title}`)

/** The drawn sign of a subject. Only two are drawn; the rest have a book. */
export const signOf = (subject: string | null) =>
  subject?.includes("الرياضيات")
    ? "maths"
    : subject?.includes("الفيزياء")
      ? "physics"
      : "subjects"
