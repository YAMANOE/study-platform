import {
  useEffect,
  useId,
  useLayoutEffect,
  useMemo,
  useRef,
  useState,
} from "react"

import {
  ActivityButtons,
  type Column,
  layPage,
} from "@/components/book/activity-buttons"
import { PageRegion, usePageImage } from "@/components/book/page-image"
import { Panel } from "@/components/book/panel"
import { Spots } from "@/components/book/spots"
import { TooFast } from "@/components/book/too-fast"
import { Watermark } from "@/components/book/watermark"
import { Button } from "@/components/ui/button"
import { type Box, imageWait } from "@/lib/api"
import {
  activitiesOf,
  bandsOf,
  crowdedFigures,
  printsOf,
  type Reading,
  splitsOf,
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
  onImageFailed,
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
  /** The page may have been closed to the student since it was read. */
  onImageFailed: () => void
}) {
  const panelId = useId()
  const stage = useRef<HTMLDivElement>(null)
  const keep = useRef<{ id: string; top: number }>(undefined)
  const [attempt, setAttempt] = useState(0)
  const [failed, setFailed] = useState(false)
  const [refused, setRefused] = useState(false)
  const image = useRef<{ asking?: boolean; again?: boolean; timer?: number }>(
    {},
  )
  useEffect(() => {
    const { current } = image
    return () => clearTimeout(current.timer)
  }, [])
  const [scan, setScan] = useState<HTMLImageElement>()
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
  const src = usePageImage(page, width)

  const { activities, bands, splits, spots } = useMemo(() => {
    const activities = [...activitiesOf(reading), ...crowdedFigures(reading)]
    const prints = printsOf(reading)
    const bands = bandsOf(prints)
    const splits = splitsOf(activities, prints, bands)
    const spots = spotsOf(reading, activities, bands, splits)
    return { activities, bands, splits, spots }
  }, [reading])
  const layout = useMemo(
    () => layPage(activities, bands, splits, width, height),
    [activities, bands, splits, width, height],
  )
  const open = spots.find(({ id }) => id === openId)
  const tap = (id: string) => change(id === open?.id ? undefined : id)

  /** Every piece of the page reports the one image, so it is asked about once. */
  const imageFailed = async (url: string) => {
    const { current } = image
    if (current.asking) return
    current.asking = true
    const wait = await imageWait(url)
    current.asking = false
    if (wait === undefined || (wait === 0 && current.again)) {
      setFailed(true)
      onImageFailed()
      return
    }
    current.again = true
    setRefused(wait > 0)
    clearTimeout(current.timer)
    current.timer = window.setTimeout(() => {
      setRefused(false)
      setAttempt((count) => count + 1)
    }, wait * 1000)
  }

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
      ...layout.strips.map(({ cut }) => cut),
      ...layout.splits.flatMap(({ top, bottom }) => [top, bottom]),
      ...(open ? [open.cut] : []),
      1,
    ]),
  ].sort((a, b) => a - b)

  /** A piece of the page with its spots. */
  const region = (box: Box, onTop: boolean) => {
    const [left, top, right, bottom] = box
    // A spot belongs to the piece its top edge is in.
    const inside = spots.filter(
      ({ kind, box: [x, y] }) =>
        kind !== "figure" && y >= top && y < bottom && x >= left && x < right,
    )
    return (
      <PageRegion
        key={attempt}
        page={page}
        box={box}
        alt={onTop ? alt : ""}
        src={src}
        onLoad={(loaded) => {
          image.current.again = false
          if (!scan) setScan(loaded)
        }}
        onError={imageFailed}
      >
        <Spots
          spots={inside}
          within={box}
          openId={open?.id}
          panelId={panelId}
          onOpen={tap}
        />
      </PageRegion>
    )
  }
  /** One column from `from` to `to`, opened where its buttons go. */
  const column = (
    { left, right, strips }: Column,
    from: number,
    to: number,
    onTop: boolean,
  ) =>
    [...strips, undefined].map((strip, index, all) => {
      const top = all[index - 1]?.cut ?? from
      const bottom = strip?.cut ?? to
      return (
        <div key={index} className="contents">
          {bottom > top &&
            region([left, top, right, bottom], onTop && index === 0)}
          {strip && (
            <ActivityButtons
              strip={strip}
              scan={scan}
              column={{ left, right }}
              onVideo={onVideo}
              onSheet={onSheet}
              onParts={tap}
              openId={open?.id}
            />
          )}
        </div>
      )
    })

  return (
    <div className="flex flex-col gap-2">
      {refused && <TooFast />}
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
            cuts.map((cut, index) => {
              const from = cuts[index - 1] ?? 0
              const split = layout.splits.find(({ top }) => top === from)
              const strip = layout.strips.find((one) => one.cut === cut)
              return (
                <div key={cut} className="contents">
                  {split ? (
                    <div data-split className="flex items-start">
                      {split.columns.map((one, side) => (
                        <div
                          key={one.left}
                          className="flex-none"
                          style={{ width: (one.right - one.left) * width }}
                        >
                          {column(one, from, cut, index + side === 0)}
                        </div>
                      ))}
                    </div>
                  ) : (
                    region([0, from, 1, cut], index === 0)
                  )}
                  {strip && (
                    <ActivityButtons
                      strip={strip}
                      scan={scan}
                      onVideo={onVideo}
                      onSheet={onSheet}
                      onParts={tap}
                      openId={open?.id}
                    />
                  )}
                  {open?.cut === cut && (
                    // As wide as the screen at every zoom, wherever scrolled.
                    <div
                      className="sticky inset-x-0 z-1 mx-auto bg-surface px-2 py-2.5"
                      style={{ width: available }}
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
