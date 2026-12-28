import { useId, useLayoutEffect, useRef, useState } from "react"

import { PageRegion } from "@/components/book/page-image"
import { Panel } from "@/components/book/panel"
import { Spots } from "@/components/book/spots"
import { Watermark } from "@/components/book/watermark"
import { Button } from "@/components/ui/button"
import type { Box } from "@/lib/api"
import { type Reading, spotsOf } from "@/lib/library"

/** Wide enough on a computer for the print to be its natural size. */
const FULL_WIDTH = "min(100cqw, 896px)"

/**
 * The original page with its spots. Opening one cuts the page under it and
 * puts the panel in between, so the rest of the page moves down (D24, D25).
 */
export function InteractivePage({
  reading,
  waiting,
  alt,
  subject,
  zoom,
  watermark,
  openId,
  onOpen,
}: {
  reading: Reading
  waiting: boolean
  alt: string
  subject: string
  zoom: number
  watermark?: string | null
  openId?: string
  onOpen: (id?: string) => void
}) {
  const panelId = useId()
  const stage = useRef<HTMLDivElement>(null)
  const keep = useRef<{ id: string; top: number }>(undefined)
  const [attempt, setAttempt] = useState(0)
  const [failed, setFailed] = useState(false)
  const { page } = reading
  const spots = spotsOf(reading)
  const open = spots.find(({ id }) => id === openId)

  const spotTop = (id: string) =>
    document
      .getElementById(`spot-${id}`)
      ?.parentElement?.getBoundingClientRect().top

  const change = (id: string | undefined) => {
    const anchor = id ?? openId
    const top = anchor && spotTop(anchor)
    keep.current =
      anchor && typeof top === "number" ? { id: anchor, top } : undefined
    onOpen(id)
  }

  // A panel closing above the tapped spot must not pull it from under the
  // finger. Then, if the new panel starts too low to be seen, bring it up.
  // biome-ignore lint/correctness/useExhaustiveDependencies: only when another spot opens or closes.
  useLayoutEffect(() => {
    if (keep.current) {
      const top = spotTop(keep.current.id)
      if (top !== undefined) window.scrollBy(0, top - keep.current.top)
      if (!openId) {
        document
          .getElementById(`spot-${keep.current.id}`)
          ?.focus({ preventScroll: true })
      }
      keep.current = undefined
    }
    if (!openId) return
    const panel = document.getElementById(panelId)?.getBoundingClientRect()
    const line = window.innerHeight * 0.4
    if (panel && (panel.top > line || panel.top < 0)) {
      window.scrollBy({
        top: panel.top - line,
        behavior: matchMedia("(prefers-reduced-motion: reduce)").matches
          ? "instant"
          : "smooth",
      })
    }
  }, [openId])

  const slices: Box[] = open
    ? [
        [0, 0, 1, open.cut],
        [0, open.cut, 1, 1],
      ]
    : [[0, 0, 1, 1]]

  return (
    <div className="flex flex-col gap-2">
      {failed && (
        <div role="alert" className="flex flex-col px-4 text-body lg:px-0">
          <p>لم تصل صورة الصفحة. تأكّد من اتصالك بالإنترنت.</p>
          <Button
            variant="quiet"
            onClick={() => {
              setFailed(false)
              setAttempt(attempt + 1)
            }}
          >
            حاول مرة ثانية
          </Button>
        </div>
      )}
      <div
        data-scroller
        className="isolate overflow-x-auto [container-type:inline-size] [overflow-anchor:none]"
      >
        <div
          ref={stage}
          data-stage
          className="relative mx-auto bg-surface"
          style={{ width: `calc(${FULL_WIDTH} * ${zoom})` }}
        >
          {slices.map((slice, index) => (
            <div key={index} className="contents">
              <PageRegion
                key={attempt}
                page={page}
                box={slice}
                alt={index === 0 ? alt : ""}
                onError={() => setFailed(true)}
              >
                <Spots
                  spots={spots.filter(({ box }) =>
                    // A spot belongs to the slice its top edge is in.
                    index === 0 ? box[1] < slice[3] : box[1] >= slice[1],
                  )}
                  within={slice}
                  openId={open?.id}
                  panelId={panelId}
                  onOpen={(id) => change(id === open?.id ? undefined : id)}
                />
              </PageRegion>
              {index === 0 && open && (
                // As wide as the screen at every zoom, wherever it is scrolled.
                <div
                  className="sticky inset-x-0 z-1 mx-auto bg-surface px-2 py-2.5"
                  style={{ width: FULL_WIDTH }}
                >
                  <Panel
                    key={open.id}
                    id={panelId}
                    subject={subject}
                    spot={open}
                    reading={reading}
                    waiting={waiting}
                    onOpen={change}
                    onClose={() => change(undefined)}
                  />
                </div>
              )}
            </div>
          ))}
          {watermark && (
            <div className="pointer-events-none absolute inset-0 z-2">
              <Watermark code={watermark} />
            </div>
          )}
        </div>
      </div>
    </div>
  )
}
