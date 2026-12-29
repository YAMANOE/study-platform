import { useId, useLayoutEffect, useMemo, useRef, useState } from "react"

import {
  ActivityButtons,
  layStrips,
  type Strip,
} from "@/components/book/activity-buttons"
import { PageRegion } from "@/components/book/page-image"
import { Panel } from "@/components/book/panel"
import { Spots } from "@/components/book/spots"
import { Watermark } from "@/components/book/watermark"
import { Button } from "@/components/ui/button"
import type { Box } from "@/lib/api"
import {
  activitiesOf,
  bandsOf,
  middle,
  type Reading,
  spotsOf,
} from "@/lib/library"

/** On a computer, about the natural size of the print. */
const FULL_WIDTH = 896

/**
 * The original page (D45) with the two buttons of every example and question,
 * and its spots. Opening a spot cuts the page under it and puts the panel in
 * between, so the rest of the page moves down (D24, D25, D253).
 */
export function InteractivePage({
  reading,
  alt,
  subject,
  zoom,
  watermark,
  openId,
  onOpen,
  onVideo,
  onSheet,
}: {
  reading: Reading
  alt: string
  subject: string
  zoom: number
  watermark?: string | null
  openId?: string
  onOpen: (id?: string) => void
  onVideo: (id: string) => void
  onSheet: (id: string) => void
}) {
  const panelId = useId()
  const stage = useRef<HTMLDivElement>(null)
  const keep = useRef<{ id: string; top: number }>(undefined)
  const [attempt, setAttempt] = useState(0)
  const [failed, setFailed] = useState(false)
  const { page } = reading
  const scroller = useRef<HTMLDivElement>(null)
  const [available, setAvailable] = useState(0)
  useLayoutEffect(() => {
    const node = scroller.current
    if (!node) return
    const measure = () => setAvailable(Math.min(node.clientWidth, FULL_WIDTH))
    measure()
    const observer = new ResizeObserver(measure)
    observer.observe(node)
    return () => observer.disconnect()
  }, [])
  const width = available * zoom
  const height = (width * page.height) / page.width

  const { activities, bands, spots } = useMemo(() => {
    const activities = activitiesOf(reading)
    const bands = bandsOf(reading)
    return { activities, bands, spots: spotsOf(reading, activities, bands) }
  }, [reading])
  const strips = useMemo(
    () => layStrips(activities, bands, width, height),
    [activities, bands, width, height],
  )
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

  const cuts = [
    ...new Set([
      ...strips.map(({ band }) => middle(band)),
      ...(open ? [open.cut] : []),
      1,
    ]),
  ].sort((a, b) => a - b)
  const slices = cuts.map(
    (cut, index): Box => [0, cuts[index - 1] ?? 0, 1, cut],
  )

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
        ref={scroller}
        data-scroller
        className="isolate overflow-x-auto [overflow-anchor:none]"
      >
        <div
          ref={stage}
          data-stage
          className="relative mx-auto bg-surface"
          style={{ width }}
        >
          {width > 0 &&
            slices.map((slice, index) => {
              const [, top, , cut] = slice
              const strip = strips.find(({ band }) => middle(band) === cut)
              return (
                <div key={cut} className="contents">
                  <PageRegion
                    key={attempt}
                    page={page}
                    box={slice}
                    alt={index === 0 ? alt : ""}
                    onError={() => setFailed(true)}
                  >
                    <Spots
                      // A spot belongs to the slice its top edge is in.
                      spots={spots.filter(
                        ({ box }) => box[1] >= top && box[1] < cut,
                      )}
                      within={slice}
                      openId={open?.id}
                      panelId={panelId}
                      onOpen={(id) => change(id === open?.id ? undefined : id)}
                    />
                  </PageRegion>
                  {strip && (
                    <ActivityButtons
                      strip={strip}
                      onVideo={onVideo}
                      onSheet={onSheet}
                    />
                  )}
                  {open?.cut === cut && (
                    // As wide as the screen at every zoom, wherever scrolled.
                    <div
                      className="sticky inset-x-0 z-1 mx-auto bg-surface px-2 py-2.5"
                      style={{
                        width: available,
                        // Clear of buttons that reach below the cut.
                        marginTop: strip && below(strip, height),
                      }}
                    >
                      <Panel
                        key={open.id}
                        id={panelId}
                        subject={subject}
                        spot={open}
                        reading={reading}
                        onOpen={change}
                        onClose={() => change(undefined)}
                      />
                    </div>
                  )}
                </div>
              )
            })}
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

/** How far the buttons of a strip reach over the page under it. */
function below({ band, gap, pairs }: Strip, height: number) {
  const reach = Math.max(...pairs.map(({ top }) => top + 44)) - gap
  return Math.min(Math.max(reach, 0), ((band.bottom - band.top) / 2) * height)
}
