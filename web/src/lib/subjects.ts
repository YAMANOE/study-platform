import { queryOptions } from "@tanstack/react-query"

import {
  type Box,
  getLessonParts,
  getSubjects,
  type LessonParts,
  type StoredPlace,
} from "@/lib/api"
import { elementKey, printedNumber } from "@/lib/library"

/** The pages of a lesson, the rules it prints and its boxes to check oneself. */
export const lessonPartsQuery = (bookId: string, first: number) =>
  queryOptions({
    queryKey: ["books", bookId, "lesson-parts", first],
    queryFn: () => getLessonParts(bookId, first),
    staleTime: 10 * 60_000,
  })

/** «الرياضيات، الوحدة 3». */
export const placeIn = (
  subject: string,
  { unit_number }: { unit_number: string | number | null },
) =>
  [subject, unit_number && `الوحدة ${unit_number}`].filter(Boolean).join("، ")

/** «الصفحات 103 إلى 120», of those that are prepared. */
export function pagesFrom({ pages }: LessonParts) {
  const [first, last] = [pages[0], pages.at(-1)].map(
    (page) => page && printedNumber(page),
  )
  return first === last ? `صفحة ${first}` : `الصفحات ${first} إلى ${last}`
}

/** «موادي», as the server lists it for the student. */
export const subjectsQuery = queryOptions({
  queryKey: ["subjects"],
  queryFn: getSubjects,
})

/** «الثاني عشر، الصحي». */
export const classLine = (grade: number, field?: string) =>
  [grade === 11 ? "الحادي عشر" : "الثاني عشر", field].filter(Boolean).join("، ")

/** The page opens as it was left: the question, its explanation or its sheet. */
export function searchOf({ activity_id, view }: StoredPlace) {
  if (!activity_id) return {}
  const key = elementKey(activity_id)
  if (view === "explanation") return { video: key }
  return view === "sheet" ? { mathlab: key } : { open: key }
}

export const pageOf = ({ page, printed_page_number }: StoredPlace) =>
  printed_page_number ?? String(page)

type Words = Record<"one" | "two" | "few" | "many" | "other", string>
const plural = new Intl.PluralRules("ar")

/** A number with its noun: «سؤال واحد», «سؤالان», «3 أسئلة», «18 سؤالًا». */
export function counted(count: number, words: Words) {
  const rule = plural.select(count)
  if (rule === "one" || rule === "two") return words[rule]
  return `${count} ${words[rule === "zero" ? "other" : rule]}`
}

export const QUESTIONS: Words = {
  one: "سؤال واحد",
  two: "سؤالان",
  few: "أسئلة",
  many: "سؤالًا",
  other: "سؤال",
}
/** After «في». */
export const PAGES: Words = {
  one: "صفحة واحدة",
  two: "صفحتين",
  few: "صفحات",
  many: "صفحة",
  other: "صفحة",
}
export const UNFINISHED: Words = {
  one: "تمرين واحد غير مكتمل",
  two: "تمرينان غير مكتملين",
  few: "تمارين غير مكتملة",
  many: "تمرينًا غير مكتمل",
  other: "تمرين غير مكتمل",
}

/** A frame around a box of the page, with a little air. */
export const frameOf = ([x0, y0, x1, y1]: Box, air = 0.008) => ({
  left: `${100 * (x0 - air)}%`,
  top: `${100 * (y0 - air)}%`,
  width: `${100 * (x1 - x0 + 2 * air)}%`,
  height: `${100 * (y1 - y0 + 2 * air)}%`,
})
