import type { BookPage, Box } from "@/lib/api"
import { cn } from "@/lib/utils"

/** A region of the original page, untouched (D45), as wide as its box asks. */
export function PageRegion({
  page,
  box: [x0, y0, x1, y1],
  alt,
  className,
  onError,
  onLoad,
  children,
}: {
  page: BookPage
  box: Box
  alt: string
  className?: string
  onError?: () => void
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
        src={page.image_url}
        alt={alt}
        draggable={false}
        onError={onError}
        onLoad={onLoad && ((event) => onLoad(event.currentTarget))}
        className="absolute max-w-none select-none"
        style={{
          width: `${100 / width}%`,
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
