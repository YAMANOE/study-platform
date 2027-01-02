import { queryOptions, useQuery } from "@tanstack/react-query"

import { ApiError, getStudyFields, type Student } from "@/lib/api"
import { apiErrorMessage } from "@/lib/validation"

/** «الحقل» of grade 12 (D248): the names and their order are the server's. */
export const studyFieldsQuery = queryOptions({
  queryKey: ["study-fields"],
  queryFn: getStudyFields,
  staleTime: 60 * 60_000,
})

/** An account of grade 12 from before the field was asked for. */
export const needsField = ({ grade, track }: Student) => grade === 12 && !track

/** What the student's field is called, once the list is here. */
export function useFieldName(track: string | null) {
  const { data } = useQuery({ ...studyFieldsQuery, enabled: !!track })
  return data?.find(({ key }) => key === track)?.name
}

const REFUSED: Record<string, string | undefined> = {
  no_field_in_grade: "الحقل لطلاب الصف الثاني عشر فقط.",
}

export function fieldErrorMessage(error: unknown) {
  if (!(error instanceof ApiError)) return apiErrorMessage(error)
  if (error.status === 422)
    return "لم يُقبل هذا الحقل. اختر من القائمة مرة ثانية."
  return REFUSED[error.code ?? ""] ?? apiErrorMessage(error)
}
