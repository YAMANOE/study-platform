import { useLayoutEffect, useRef, useState } from "react"

import { PageRegion, usePageImage } from "@/components/book/page-image"
import { TooFast } from "@/components/book/too-fast"
import { PageMark } from "@/components/book/watermark"
import { type BookPage, type Box, imageWait } from "@/lib/api"

/** A page is never drawn wider than this, as on the page of the book. */
const WIDEST = 860

/** A piece of the real page, or the whole of it, as large as there is room. */
export function PageCrop({
  page,
  box,
  alt,
  code,
}: {
  page: BookPage
  box: Box
  alt: string
  /** The student's own, at its foot (D123). */
  code?: string
}) {
  const node = useRef<HTMLDivElement>(null)
  const [room, setRoom] = useState(0)
  const share = box[2] - box[0]
  const width = Math.min(room, WIDEST * share)
  const src = usePageImage(page, width / share)
  const [attempt, setAttempt] = useState(0)
  const [state, setState] = useState<"failed" | "waiting">()
  const timer = useRef<number>(undefined)
  useLayoutEffect(() => {
    const { current } = node
    if (!current) return
    const measure = () => setRoom(current.clientWidth)
    measure()
    const observer = new ResizeObserver(measure)
    observer.observe(current)
    return () => {
      observer.disconnect()
      clearTimeout(timer.current)
    }
  }, [])
  const again = () => {
    setState(undefined)
    setAttempt((count) => count + 1)
  }
  return (
    <div ref={node}>
      {state === "waiting" && <TooFast />}
      {state === "failed" && (
        <div role="alert" className="grid justify-items-start gap-2 p-4">
          <p>لم تصل صورة الصفحة. تأكّد من اتصالك بالإنترنت.</p>
          <button type="button" onClick={again} className="app-key">
            حاول مرة ثانية
          </button>
        </div>
      )}
      {width > 0 && !state && (
        <div className="mx-auto" style={{ width }}>
          <PageRegion
            key={attempt}
            page={page}
            box={box}
            alt={alt}
            src={src}
            onError={async () => {
              const wait = await imageWait(src)
              setState(wait ? "waiting" : "failed")
              if (wait) timer.current = window.setTimeout(again, wait * 1000)
            }}
          >
            {code && <PageMark code={code} />}
          </PageRegion>
        </div>
      )}
    </div>
  )
}
