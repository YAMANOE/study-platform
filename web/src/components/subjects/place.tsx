import { useQuery } from "@tanstack/react-query"

import type { StoredPlace } from "@/lib/api"
import { activitiesOf, bookPageQuery, Reading, spoken } from "@/lib/library"
import { pageOf } from "@/lib/subjects"

/** What the student stopped at, by the name printed over it: «مثال 3». */
export function useStop(place?: StoredPlace) {
  const id = place?.activity_id
  const { data } = useQuery({
    ...bookPageQuery(place?.book_id ?? "", place?.page ?? 0),
    enabled: !!id,
  })
  if (!data || !id) return undefined
  const found = activitiesOf(new Reading(data)).find((one) => one.id === id)
  return found && spoken(found.short)
}

/** «صفحة 107، مثال 3». */
export function StopLine({ place }: { place: StoredPlace }) {
  const stop = useStop(place)
  return [`صفحة ${pageOf(place)}`, stop].filter(Boolean).join("، ")
}
