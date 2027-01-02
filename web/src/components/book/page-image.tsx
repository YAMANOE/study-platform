import { useEffect, useState } from "react"

import { type BookPage, type Box, imageWait } from "@/lib/api"
import { cn } from "@/lib/utils"

/**
 * The page's image, no larger than the screen can show when the whole page is
 * `across` CSS pixels wide.
 */
type Picture = Pick<BookPage, "image_url" | "image_widths">

export function imageAt(
  { image_url, image_widths = [] }: Picture,
  across: number,
) {
  const pixels = across * window.devicePixelRatio
  const width = image_widths.find((one) => one >= pixels) ?? image_widths.at(-1)
  return width ? `${image_url}?width=${width}` : image_url
}

/**
 * The address of the image for a page that is `width` CSS pixels wide now. All
 * the pieces of the page take it from here, so they share one download. After
 * zooming in, the one on the screen stays until the larger has arrived; after
 * zooming out, nothing new is asked for.
 */
export function usePageImage(page: Picture, width: number) {
  const [across, setAcross] = useState(0)
  if (width > across) setAcross(width)
  const wanted = imageAt(page, Math.max(width, across))
  const [src, setSrc] = useState<string>()
  if (!src && width > 0) setSrc(wanted)

  useEffect(() => {
    if (!src || src === wanted) return
    let timer: number | undefined
    let left = false
    const larger = new Image()
    larger.onload = () => setSrc(wanted)
    // The softer print can be read meanwhile, so nothing is said.
    larger.onerror = async () => {
      const wait = await imageWait(wanted)
      if (wait && !left)
        timer = window.setTimeout(() => {
          larger.src = wanted
        }, wait * 1000)
    }
    larger.src = wanted
    return () => {
      left = true
      clearTimeout(timer)
      larger.onload = null
      larger.onerror = null
    }
  }, [src, wanted])
  return src ?? wanted
}

/** A region of the original page, untouched (D45), as wide as its box asks. */
export function PageRegion({
  page,
  box: [x0, y0, x1, y1],
  alt,
  className,
  src = imageAt(page, Number.POSITIVE_INFINITY),
  onError,
  onLoad,
  children,
}: {
  page: Picture & Pick<BookPage, "width" | "height">
  box: Box
  alt: string
  className?: string
  /** From `usePageImage`. Left out: the full image. */
  src?: string
  onError?: (url: string) => void
  onLoad?: (image: HTMLImageElement) => void
  children?: React.ReactNode
}) {
  const width = x1 - x0
  const height = y1 - y0
  return (
    <div
      // Clipped and not hidden: a focus inside must never scroll the print.
      className={cn("relative isolate overflow-clip", className)}
      style={{
        aspectRatio: `${width * page.width} / ${height * page.height}`,
      }}
    >
      <img
        src={src}
        alt={alt}
        draggable={false}
        onError={onError && ((event) => onError(event.currentTarget.src))}
        onLoad={onLoad && ((event) => onLoad(event.currentTarget))}
        className="absolute max-w-none select-none"
        style={{
          width: `${100 / width}%`,
          // The page's own shape: a smaller image is rounded to whole pixels.
          height: `${100 / height}%`,
          left: `${(-100 * x0) / width}%`,
          top: `${(-100 * y0) / height}%`,
        }}
      />
      {children}
    </div>
  )
}

/** What the page prints, in place of text nobody should take as certain. */
export function PrintedRegion({ page, box }: { page: BookPage; box: Box }) {
  // A little air around the ink, and never larger than the scan itself.
  const pad = 0.008
  const wide: Box = [
    Math.max(box[0] - pad, 0),
    Math.max(box[1] - pad, 0),
    Math.min(box[2] + pad, 1),
    Math.min(box[3] + pad, 1),
  ]
  return (
    <div style={{ maxWidth: (wide[2] - wide[0]) * page.width }}>
      <PageRegion
        page={page}
        box={wide}
        alt="صورة هذا الجزء من صفحة الكتاب"
        className="rounded-chip border border-border"
      />
    </div>
  )
}
