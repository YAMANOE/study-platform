/** Days and weeks of the student's own calendar. The week begins on Sunday. */

export const DAYS = [
  "الأحد",
  "الاثنين",
  "الثلاثاء",
  "الأربعاء",
  "الخميس",
  "الجمعة",
  "السبت",
]

const two = (count: number) => String(count).padStart(2, "0")

/** «2027-01-12», in the time of the device: how a day stands in an address. */
export const dayKey = (at: Date) =>
  `${at.getFullYear()}-${two(at.getMonth() + 1)}-${two(at.getDate())}`

/** The day an address names, or none when it names no real day. */
export function dayOf(key: string | undefined) {
  if (!key || !/^\d{4}-\d{2}-\d{2}$/.test(key)) return undefined
  const [year, month, day] = key.split("-").map(Number)
  const at = new Date(year, month - 1, day)
  return dayKey(at) === key ? at : undefined
}

export const addDays = (at: Date, days: number) =>
  new Date(at.getFullYear(), at.getMonth(), at.getDate() + days)

export const weekStart = (at: Date) => addDays(at, -at.getDay())

export const monthName = (at: Date) =>
  at.toLocaleDateString("ar-JO-u-nu-latn", { month: "long" })

/** «الثلاثاء 12 كانون الثاني» */
export const longDay = (at: Date) =>
  `${DAYS[at.getDay()]} ${at.getDate()} ${monthName(at)}`

/** «12/1» */
export const shortDate = (at: Date) => `${at.getDate()}/${at.getMonth() + 1}`

/** «الثلاثاء 12/1» */
export const shortDay = (iso: string) => {
  const at = new Date(iso)
  return `${DAYS[at.getDay()]} ${shortDate(at)}`
}

/** «من 10 إلى 16 كانون الثاني», with both months when the week has two. */
export function weekRange(start: Date, month = true) {
  const end = addDays(start, 6)
  const first =
    start.getMonth() === end.getMonth() ? "" : ` ${monthName(start)}`
  return month
    ? `من ${start.getDate()}${first} إلى ${end.getDate()} ${monthName(end)}`
    : `من ${start.getDate()} إلى ${end.getDate()}`
}
