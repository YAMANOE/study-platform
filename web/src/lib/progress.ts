import { queryOptions } from "@tanstack/react-query"

import {
  getMistake,
  getMistakes,
  getProgressRecord,
  type IdeaRecord,
  type LessonPlace,
  type MistakeFilter,
  type Tally,
} from "@/lib/api"

export const recordQuery = queryOptions({
  queryKey: ["progress", "record"],
  queryFn: getProgressRecord,
})

export const mistakesQuery = (filter: MistakeFilter) =>
  queryOptions({
    queryKey: ["progress", "mistakes", filter],
    queryFn: () => getMistakes(filter),
    // A lock is an answer, and asking again gives the same one.
    retry: false,
  })

export const mistakeQuery = (id: string) =>
  queryOptions({
    queryKey: ["progress", "mistake", id],
    queryFn: () => getMistake(id),
  })

/** What there is of a tally, in the words of the result page. */
export const tallyText = ({ correct, wrong, blank }: Tally) =>
  [
    `صحيحة: ${correct}`,
    `خاطئة: ${wrong}`,
    ...(blank ? [`دون إجابة: ${blank}`] : []),
  ].join(" · ")

export const answered = ({ correct, wrong, blank }: Tally) =>
  correct + wrong + blank > 0

export const unitTitle = ({ unit_number, unit_name }: LessonPlace) =>
  unit_name ?? `الوحدة ${unit_number ?? ""}`.trim()

/** Answered right once, in an exam, where there is no help (D131, D140). */
export const alone = ({ correct }: Tally) => correct > 0

export const aloneIn = (ideas: IdeaRecord[]) => ideas.filter(alone).length

/** «3 أفكار»: the noun follows the number. */
function counted(count: number, [one, two, few, many]: string[]) {
  if (count === 1) return one
  if (count === 2) return two
  return `${count} ${count % 100 >= 3 && count % 100 <= 10 ? few : many}`
}

export const ideasText = (count: number) =>
  counted(count, ["فكرة واحدة", "فكرتان", "أفكار", "فكرة"])

export const examsText = (count: number) =>
  counted(count, ["امتحان واحد", "امتحانان", "امتحانات", "امتحانًا"])

export const mistakesText = (count: number) =>
  counted(count, ["خطأ واحد", "خطآن", "أخطاء", "خطأً"])

export const timesText = (count: number) =>
  counted(count, ["مرة واحدة", "مرتان", "مرات", "مرة"])

/** «صح 1، خطأ 1», of what there is. */
export const shortTally = ({ correct, wrong }: Omit<Tally, "blank">) =>
  [correct > 0 && `صح ${correct}`, wrong > 0 && `خطأ ${wrong}`]
    .filter(Boolean)
    .join("، ")
