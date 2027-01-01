import { useQuery } from "@tanstack/react-query"
import { useEffect, useRef, useState } from "react"
import { Icon } from "@/components/app/icon"
import { Player } from "@/components/book/player"
import { SheetFrame, SheetView } from "@/components/book/sheet-view"
import { HelpClosed } from "@/components/exam/help-closed"
import { useTell } from "@/components/exam/not-ready"
import { Locked } from "@/components/locked"
import { RichText } from "@/components/rich-text"
import { StudyElsewhere } from "@/components/study-device"
import "@/styles/exams.css"
import "@/styles/explain.css"
import "@/styles/film.css"
import type { Explanation, SheetStart } from "@/lib/api"
import { type Reading, spoken } from "@/lib/library"
import { setLook, useDark } from "@/lib/look"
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

/** What the line at the top says, on both faces. */
export type Head = {
  /** The kind of thing it is, with its number: «مثال 1», «أتدرّب». */
  kind: string
  /** «الفرع 3، صفحة 105». */
  place: string
  lesson?: string | null
  /** «ارجع إلى صفحة 105». */
  backName: string
  /** The whole name, for who hears it. */
  name: string
  onClose: () => void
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
  assistant = true,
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
  /** Not in «اختبر نفسك», where the assistant has no key. */
  assistant?: boolean
  /** From a sheet opened on the page to the explanation, in its place. */
  onVideo: () => void
  onClose: () => void
}) {
  const dialog = useRef<HTMLDialogElement>(null)
  const [fromVideo, setFromVideo] = useState<FromVideo>()
  const [turns, setTurns] = useState(goOn ? 1 : 0)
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
  useEffect(
    () =>
      dialog.current
        ?.querySelector<HTMLElement>(
          `[data-face=${sheet ? "sheet" : "video"}] h2`,
        )
        ?.focus({ preventScroll: true }),
    [sheet],
  )

  const { page, printed_page_number, lesson } = reading.page
  const place = `صفحة ${printed_page_number ?? page}`
  const [kind, ...rest] = short.split("، ")
  const head: Head = {
    kind,
    place: [...rest.map(spoken), place].join("، "),
    lesson: lesson?.lesson_name,
    backName: `ارجع إلى ${place}`,
    name: spoken(name),
    onClose,
  }
  const swap = () => {
    if (!fromVideo) return onVideo()
    setFromVideo(undefined)
    setTurns(turns + 1)
  }
  const mark = watermark ? <BoardMark code={watermark} /> : undefined

  return (
    <dialog
      ref={dialog}
      data-full-screen={sheet ? "sheet" : "video"}
      aria-label={`${sheet ? "MathLab" : "فيديو الشرح"}، ${head.name}`}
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
      {/* Hidden and not removed: the board comes back as it was. */}
      {view === "video" && (
        <div hidden={sheet} data-face="video" className="vf-page">
          <VideoTop head={head} />
          <Video
            {...{ id, name, reading, onClose }}
            backName={head.backName}
            watermark={mark}
            active={!sheet}
            goOn={turns}
            onAlone={setFromVideo}
          />
        </div>
      )}
      {sheet && (
        <div data-face="sheet" className="contents">
          {waiting && !fromVideo ? (
            <SheetFrame head={head}>
              <Loading />
            </SheetFrame>
          ) : (
            <SheetView
              id={fromVideo?.explanation.activity_id ?? reading.start(id)}
              pageId={id}
              name={name}
              reading={reading}
              from={fromVideo}
              head={head}
              watermark={mark}
              assistant={assistant}
              onVideo={swap}
            />
          )}
        </div>
      )}
    </dialog>
  )
}

/** The thin line over the picture. It follows light and dark; the room does not. */
function VideoTop({ head }: { head: Head }) {
  const { tell, line } = useTell()
  return (
    <header className="vf-top">
      <button
        type="button"
        aria-label={`${head.backName}، ${head.name}`}
        onClick={head.onClose}
        className="ex-out"
      >
        <Icon name="back" size={20} />
        <span>{head.backName}</span>
      </button>
      <div className="vf-what">
        <h2 tabIndex={-1}>
          فيديو الشرح،{" "}
          <RichText text={head.kind} fallback={spoken(head.kind)} />
        </h2>
        <p className="app-t14 app-soft">
          {head.place}
          {head.lesson && <span className="vf-lesson">، {head.lesson}</span>}
        </p>
      </div>
      <div className="vf-end">
        <div className="vf-idea">
          <LessonIdea tell={tell} />
        </div>
        <LookKey />
      </div>
      {line}
    </header>
  )
}

/** «شوف فكرة الدرس» (D180). The introductions are not made yet, and it says so. */
export function LessonIdea({ tell }: { tell: (text: string) => void }) {
  return (
    <button
      type="button"
      className="app-quiet"
      onClick={() => tell("مقدمة الدرس غير جاهزة بعد.")}
    >
      شوف فكرة الدرس
    </button>
  )
}

/** Light or dark, from where he is. */
export function LookKey({ className = "app-square" }: { className?: string }) {
  const dark = useDark()
  const name = dark ? "الوضع الفاتح" : "الوضع الداكن"
  return (
    <button
      type="button"
      aria-label={name}
      title={name}
      className={className}
      onClick={() => setLook(dark ? "light" : "dark")}
    >
      <Icon name={dark ? "sun" : "moon"} size={20} />
    </button>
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
      className="vf-code"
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
