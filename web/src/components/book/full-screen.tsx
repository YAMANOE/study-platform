import { useQuery } from "@tanstack/react-query"
import { useEffect, useRef, useState } from "react"
import { Icon } from "@/components/app/icon"
import { Player } from "@/components/book/player"
import { SheetView } from "@/components/book/sheet-view"
import { HelpClosed } from "@/components/exam/help-closed"
import { useTell } from "@/components/exam/not-ready"
import { Locked } from "@/components/locked"
import { RichText } from "@/components/rich-text"
import { StudyElsewhere } from "@/components/study-device"
import "@/styles/exams.css"
import "@/styles/explain.css"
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
  short,
  reading,
  waiting,
  watermark,
  goOn = false,
  onVideo,
  onClose,
}: {
  view: "video" | "sheet"
  id: string
  name: string
  /** The same, where the number is enough. */
  short: string
  reading: Reading
  /** Whether the pages beside this one are still on their way. */
  waiting: boolean
  watermark?: string | null
  /** The explanation was asked for on the sheet: it plays at once. */
  goOn?: boolean
  /** From a sheet opened on the page to the explanation, in its place. */
  onVideo: () => void
  onClose: () => void
}) {
  const dialog = useRef<HTMLDialogElement>(null)
  const heading = useRef<HTMLHeadingElement>(null)
  const [fromVideo, setFromVideo] = useState<FromVideo>()
  const [turns, setTurns] = useState(goOn ? 1 : 0)
  const { tell, line } = useTell()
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

  const { page, printed_page_number, lesson } = reading.page
  const place = `صفحة ${printed_page_number ?? page}`
  const backName = `ارجع إلى ${place}`
  const [first, ...rest] = short.split("، ")
  const swap = () => {
    if (!fromVideo) return onVideo()
    setFromVideo(undefined)
    setTurns(turns + 1)
  }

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
      className="app-root ex-full"
    >
      <header className="ex-top">
        <button
          type="button"
          aria-label={`${backName}، ${spoken(name)}`}
          onClick={onClose}
          className="ex-out"
        >
          <Icon name="back" size={24} />
          <span>{backName}</span>
        </button>
        <div className="ex-what">
          <h2 id="full-screen-title" ref={heading} tabIndex={-1}>
            <bdi>{sheet ? "MathLab" : "فيديو الشرح"}</bdi>،{" "}
            <RichText text={first} fallback={spoken(first)} />
          </h2>
          <p className="app-t14 app-soft">
            {[...rest.map(spoken), place].join("، ")}
            {lesson?.lesson_name && (
              <span className="ex-lesson">، {lesson.lesson_name}</span>
            )}
          </p>
        </div>
      </header>
      {/* Hidden and not removed: the board comes back as it was. */}
      {view === "video" && (
        <div hidden={sheet} className="contents">
          <Video
            {...{ id, name, reading, backName, onClose, tell }}
            active={!sheet}
            goOn={turns}
            onAlone={setFromVideo}
          />
        </div>
      )}
      {sheet &&
        (waiting && !fromVideo ? (
          <Loading />
        ) : (
          <SheetView
            id={fromVideo?.explanation.activity_id ?? reading.start(id)}
            pageId={id}
            name={name}
            reading={reading}
            from={fromVideo}
            place={place}
            onClose={onClose}
            swap={(started) => (
              <div className="ex-swap">
                <button type="button" className="app-key" onClick={swap}>
                  {started ? "كمّل فيديو الشرح" : "فيديو الشرح"}
                </button>
              </div>
            )}
          />
        ))}
      {watermark && <BoardMark code={watermark} />}
      {line}
    </dialog>
  )
}

/** D123: the code once, along the foot of the board, from place to place. */
function BoardMark({ code }: { code: string }) {
  const [minute, setMinute] = useState(() => Math.floor(Date.now() / 60_000))
  useEffect(() => {
    const timer = setInterval(() => setMinute((value) => value + 1), 60_000)
    return () => clearInterval(timer)
  }, [])
  return (
    <span
      aria-hidden="true"
      data-watermark
      className="ex-code"
      style={{ left: `${8 + ((minute * 17) % 60)}%` }}
    >
      {code}
    </span>
  )
}

type VideoProps = Omit<React.ComponentProps<typeof Player>, "opened">

function Video(props: VideoProps) {
  const { id } = props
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
  return <Player opened={data} {...props} />
}

export function Loading() {
  return (
    <div className="ex-alone">
      <p role="status">جارٍ التحميل…</p>
    </div>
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
      <div className="ex-alone xm-notes">
        <Locked lock={lock} title={locked} level={3} />
      </div>
    )
  const exam = examIn(error)
  if (exam)
    return (
      <div className="ex-alone xm-notes">
        <h3 className="app-t28">{title}</h3>
        <HelpClosed exam={exam} />
      </div>
    )
  const stop = stopOf(error)
  if (stop)
    return (
      <div className="ex-alone xm-notes">
        <StudyElsewhere stop={stop} level={3} />
      </div>
    )
  return (
    <div className="ex-alone xm-notes">
      <h3 className="app-t28">{title}</h3>
      <p role="alert">{apiErrorMessage(error)}</p>
      <button type="button" className="app-key app-key-main" onClick={onRetry}>
        حاول مرة ثانية
      </button>
    </div>
  )
}
