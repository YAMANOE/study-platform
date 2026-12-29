import { useQuery } from "@tanstack/react-query"
import { useEffect, useRef, useState } from "react"
import { Player } from "@/components/book/player"
import { SheetView } from "@/components/book/sheet-view"
import { Watermark } from "@/components/book/watermark"
import { HelpClosed } from "@/components/exam/help-closed"
import { Locked } from "@/components/locked"
import { RichText } from "@/components/rich-text"
import { StudyElsewhere } from "@/components/study-device"
import { Button } from "@/components/ui/button"
import type { Explanation, SheetStart } from "@/lib/api"
import { type Reading, spoken } from "@/lib/library"
import { examIn, stopOf } from "@/lib/notices"
import { lockOf } from "@/lib/plan"
import { openExplanation } from "@/lib/practice"
import { apiErrorMessage } from "@/lib/validation"

/** How the student came to the sheet from the explanation. */
export type FromVideo = {
  explanation: Explanation
  /** Null for «حلّ لحالك»: a clean sheet, with nothing of the board (D180). */
  start: SheetStart | null
}

/**
 * The whole screen over the page (D253): the explanation, and MathLab in its
 * place when the student goes on alone. Closing it leaves the page where it was.
 */
export function FullScreen({
  view,
  id,
  name,
  reading,
  waiting,
  watermark,
  onClose,
}: {
  view: "video" | "sheet"
  id: string
  name: string
  reading: Reading
  /** Whether the pages beside this one are still on their way. */
  waiting: boolean
  watermark?: string | null
  onClose: () => void
}) {
  const dialog = useRef<HTMLDialogElement>(null)
  const heading = useRef<HTMLHeadingElement>(null)
  const [fromVideo, setFromVideo] = useState<FromVideo>()
  const sheet = view === "sheet" || !!fromVideo

  useEffect(() => {
    const node = dialog.current
    const root = document.documentElement
    const top = window.scrollY
    node?.showModal()
    root.style.overflow = "hidden"
    return () => {
      node?.close()
      root.style.overflow = ""
      window.scrollTo({ top, behavior: "instant" })
    }
  }, [])
  // The screen reader hears which of the two is on the screen now.
  // biome-ignore lint/correctness/useExhaustiveDependencies: runs when one takes the other's place.
  useEffect(() => heading.current?.focus(), [sheet])

  return (
    <dialog
      ref={dialog}
      data-full-screen={sheet ? "sheet" : "video"}
      aria-labelledby="full-screen-title"
      onCancel={(event) => {
        event.preventDefault()
        onClose()
      }}
      onKeyDown={(event) => {
        // Escape inside a field belongs to the field.
        const field = (event.target as HTMLElement).closest(
          "input:not([type=range]), textarea, math-field, [contenteditable=true]",
        )
        if (event.key === "Escape" && field) event.preventDefault()
      }}
      className="fixed inset-0 m-0 size-full max-h-none max-w-none overflow-hidden bg-surface text-ink"
    >
      <div className="flex h-full flex-col">
        <header className="flex flex-none items-center gap-2 border-b border-border ps-4 pe-2 pt-[max(4px,env(safe-area-inset-top))] pb-1">
          <h2
            id="full-screen-title"
            ref={heading}
            tabIndex={-1}
            className="flex min-w-0 flex-1 gap-1 text-section whitespace-nowrap outline-none"
          >
            {sheet ? "MathLab" : "فيديو الشرح"} ·{" "}
            <RichText
              text={name}
              fallback={spoken(name)}
              className="min-w-0 truncate"
            />
          </h2>
          {fromVideo && (
            <button
              type="button"
              onClick={() => setFromVideo(undefined)}
              className="min-h-11 flex-none rounded-chip bg-brand-tint px-3.5 text-section text-brand-link active:text-brand-pressed"
            >
              ارجع للفيديو
            </button>
          )}
          <button
            type="button"
            aria-label="إغلاق"
            onClick={onClose}
            className="grid size-11 flex-none place-items-center rounded-full text-ink"
          >
            <svg
              aria-hidden="true"
              width="24"
              height="24"
              viewBox="0 0 24 24"
              fill="none"
              stroke="currentColor"
              strokeWidth="2"
              strokeLinecap="round"
            >
              <path d="M6 6l12 12M18 6L6 18" />
            </svg>
          </button>
        </header>
        {/* Hidden and not removed: the board comes back as it was. */}
        {view === "video" && (
          <div hidden={sheet} className="min-h-0 flex-1">
            <Video id={id} reading={reading} onAlone={setFromVideo} />
          </div>
        )}
        {sheet &&
          (waiting && !fromVideo ? (
            <Loading />
          ) : (
            <SheetView
              id={fromVideo?.explanation.activity_id ?? reading.start(id)}
              pageId={id}
              reading={reading}
              from={fromVideo}
            />
          ))}
      </div>
      {watermark && <Watermark code={watermark} />}
    </dialog>
  )
}

function Video({
  id,
  reading,
  onAlone,
}: {
  id: string
  reading: Reading
  onAlone: (from: FromVideo) => void
}) {
  const { data, error, refetch } = useQuery({
    queryKey: ["explanation", id],
    queryFn: () => openExplanation(id),
    // It holds the place reached, which must be asked for at every opening.
    gcTime: 0,
    staleTime: Number.POSITIVE_INFINITY,
    structuralSharing: false,
  })
  if (error)
    return (
      <Failed
        title="لم يُفتح الشرح"
        locked="هذا الشرح مقفل"
        error={error}
        onRetry={() => refetch()}
      />
    )
  if (!data) return <Loading />
  return <Player opened={data} id={id} reading={reading} onAlone={onAlone} />
}

export function Loading() {
  return (
    <p role="status" className="p-4 text-body">
      جارٍ التحميل…
    </p>
  )
}

export function Failed({
  title,
  locked,
  error,
  onRetry,
}: {
  title: string
  /** The title when the student may not open it. */
  locked: string
  error: unknown
  onRetry: () => void
}) {
  const lock = lockOf(error)
  if (lock)
    return (
      <div className="mx-auto w-full max-w-160 p-4">
        <Locked lock={lock} title={locked} level={3} />
      </div>
    )
  const exam = examIn(error)
  if (exam)
    return (
      <div className="mx-auto flex w-full max-w-160 flex-col gap-3 p-4">
        <h3 className="text-title">{title}</h3>
        <HelpClosed exam={exam} />
      </div>
    )
  const stop = stopOf(error)
  if (stop)
    return (
      <div className="mx-auto w-full max-w-160 p-4">
        <StudyElsewhere stop={stop} level={3} />
      </div>
    )
  return (
    <div className="mx-auto flex w-full max-w-160 flex-col gap-3 p-4">
      <h3 className="text-title">{title}</h3>
      <p role="alert" className="text-body">
        {apiErrorMessage(error)}
      </p>
      <Button onClick={onRetry}>حاول مرة ثانية</Button>
    </div>
  )
}
