import { queryOptions } from "@tanstack/react-query"

import {
  getMistake,
  getMistakes,
  getProgressRecord,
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
