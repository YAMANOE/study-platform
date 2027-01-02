import { useQuery } from "@tanstack/react-query"
import { useMemo } from "react"

import { bookPageQuery, Reading } from "@/lib/library"
import { readerPage } from "@/lib/reader-page"

/** A page with those beside it: an example can start on one and end on another. */
export function usePage(bookId: string, page: number, enabled = true) {
  const own = useQuery({ ...bookPageQuery(bookId, page), enabled })
  const { previous_page = null, next_page = null } = own.data ?? {}
  const previous = useQuery({
    ...bookPageQuery(bookId, previous_page ?? 0),
    enabled: enabled && previous_page !== null,
  })
  const next = useQuery({
    ...bookPageQuery(bookId, next_page ?? 0),
    enabled: enabled && next_page !== null,
  })
  const waiting = own.isLoading || previous.isLoading || next.isLoading
  const reading = useMemo(
    () => own.data && new Reading(own.data, previous.data, next.data),
    [own.data, previous.data, next.data],
  )
  /** Once its neighbours are here too: its keys do not change afterwards. */
  const model = useMemo(
    () =>
      reading && !waiting
        ? readerPage(
            reading,
            previous.data && new Reading(previous.data, undefined, own.data),
            next.data && new Reading(next.data, own.data),
          )
        : undefined,
    [reading, waiting, own.data, previous.data, next.data],
  )
  return { ...own, reading, model, waiting }
}
