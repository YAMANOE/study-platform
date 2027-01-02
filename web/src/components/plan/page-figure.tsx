import { useQuery } from "@tanstack/react-query"
import { useMemo } from "react"

import { LockNote } from "@/components/locked"
import { PageCrop } from "@/components/plan/page-crop"
import type { Book, Box } from "@/lib/api"
import {
  activitiesOf,
  BOOK_KIND,
  bookPageQuery,
  Reading,
  spoken,
} from "@/lib/library"
import { lockOf } from "@/lib/plan"
import { meQuery } from "@/lib/student"
import { apiErrorMessage } from "@/lib/validation"

/** The part of the page that holds all of these, with a little air. */
function around(boxes: Box[]): Box {
  const pad = 0.012
  return [
    Math.max(Math.min(...boxes.map(([x]) => x)) - pad, 0),
    Math.max(Math.min(...boxes.map(([, y]) => y)) - pad, 0),
    Math.min(Math.max(...boxes.map(([, , x]) => x)) + pad, 1),
    Math.min(Math.max(...boxes.map(([, , , y]) => y)) + pad, 1),
  ]
}

/** The page of a book, and the example or question of it with what it needs. */
export function usePagePart(
  bookId: string,
  number: number,
  activityId: string | null,
) {
  const { data: page, error } = useQuery(bookPageQuery(bookId, number))
  const part = useMemo((): { name?: string; box: Box } => {
    const whole: Box = [0, 0, 1, 1]
    if (!page || !activityId) return { box: whole }
    const reading = new Reading(page)
    const activity = activitiesOf(reading).find(({ id }) => id === activityId)
    if (!activity) return { box: whole }
    const shown = [
      ...reading.chain(activity.id),
      ...reading.figures(activity.id),
      ...reading.tables(activity.id),
    ]
    return {
      name: spoken(activity.short),
      box: around(
        shown
          .filter((one) => one.page === page)
          .map(({ element }) => element.bbox),
      ),
    }
  }, [page, activityId])
  return { page, error, ...part }
}

/** The real page (D255), or why it does not open. */
export function PageFigure({
  part: { page, error, name, box },
  subject,
  kind,
  number,
}: {
  part: ReturnType<typeof usePagePart>
  subject: string
  kind: Book["kind"]
  /** As printed. */
  number: string | number
}) {
  const { data: me } = useQuery(meQuery)
  const lock = lockOf(error)
  const book = `${subject}، ${BOOK_KIND[kind]}`
  return (
    <>
      {lock && <LockNote lock={lock} />}
      {error && !lock && (
        <p role="alert" className="app-no">
          {apiErrorMessage(error)}
        </p>
      )}
      {page && (
        <figure data-left-page>
          <div className="pl-page">
            <div className="pl-page-head">
              <span>{book}</span>
              <span>{number}</span>
            </div>
            <PageCrop
              page={page}
              box={box}
              alt={[book, `صفحة ${number}`, name].filter(Boolean).join("، ")}
              code={me?.watermark_code ?? undefined}
            />
          </div>
          <figcaption className="app-t14 app-soft mt-2">
            {["من كتابك", `صفحة ${number}`, name].filter(Boolean).join("، ")}.
          </figcaption>
        </figure>
      )}
    </>
  )
}
