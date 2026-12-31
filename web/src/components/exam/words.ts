import type { Exam } from "@/lib/api"

/** The noun follows the number: «سؤال واحد», «سؤالان», «3 أسئلة», «20 سؤالًا». */
const count =
  (one: string, two: string, few: string, many: string) => (n: number) => {
    if (n === 1) return one
    if (n === 2) return two
    return `${n} ${n % 100 >= 3 && n % 100 <= 10 ? few : many}`
  }
export const questions = count("سؤال واحد", "سؤالان", "أسئلة", "سؤالًا")
export const minutes = count("دقيقة واحدة", "دقيقتان", "دقائق", "دقيقة")
export const marks = count("علامة واحدة", "علامتان", "علامات", "علامة")
export const replies = count("إجابة واحدة", "إجابتان", "إجابات", "إجابة")

/** Minutes only: a clock that counts seconds asks to be watched. */
export function timeWords(ms: number) {
  if (ms <= 0) return "انتهى الوقت"
  if (ms < 60_000) return "أقل من دقيقة"
  return `باقي ${minutes(Math.ceil(ms / 60_000))}`
}

export const clockAt = (at: Date | string) =>
  new Date(at).toLocaleTimeString("en-GB", {
    hour: "2-digit",
    minute: "2-digit",
  })

/** «اليوم», or the day and the month: «8/1». */
export function dayOf(iso: string) {
  const at = new Date(iso)
  return at.toDateString() === new Date().toDateString()
    ? "اليوم"
    : `${at.getDate()}/${at.getMonth() + 1}`
}

export const typeOf = ({
  kind,
  counted_by_school,
}: Pick<Exam, "kind"> & { counted_by_school?: boolean }) =>
  counted_by_school
    ? "امتحان مدرسي محسوب"
    : kind === "lesson"
      ? "امتحان الدرس"
      : "امتحان الوحدة"
