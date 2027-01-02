import { useQuery } from "@tanstack/react-query"
import {
  useCallback,
  useEffect,
  useRef,
  useState,
  useSyncExternalStore,
} from "react"

import { Icon } from "@/components/app/icon"
import { type FromVideo, LessonIdea } from "@/components/book/full-screen"
import { useTell } from "@/components/exam/not-ready"
import { CutOut } from "@/components/explain/cut-out"
import { WrittenBoard } from "@/components/film/board"
import {
  type Clock,
  useBoardClock,
  useVideoClock,
} from "@/components/film/clock"
import { Recording, useSaid } from "@/components/film/recording"
import { Timeline } from "@/components/film/timeline"
import { RichText } from "@/components/rich-text"
import { StudyNote } from "@/components/study-device"
import { type ExplanationStep, getHints } from "@/lib/api"
import {
  captionOf,
  clockTime,
  isFilm,
  ON_PAUSE,
  stepName,
  stepsInWords,
} from "@/lib/film"
import type { Reading } from "@/lib/library"
import { type StudyStop, studyStop } from "@/lib/notices"
import { currentStep, type OpenExplanation } from "@/lib/practice"
import { cn } from "@/lib/utils"

/** While it plays, the place is saved this often, and at every stop. */
const SAVE_EVERY_MS = 5000
/** The keys leave this long after the last sign of him. */
const IDLE_MS = 2600
const BACK_MS = 10_000
const ARROW_MS = 5000
/** The end of a recording is found to the nearest picture. */
const END_MS = 40

/** Whether the browser itself knows that it has no connection. */
const watchLine = (changed: () => void) => {
  window.addEventListener("online", changed)
  window.addEventListener("offline", changed)
  return () => {
    window.removeEventListener("online", changed)
    window.removeEventListener("offline", changed)
  }
}
const useOnline = () => useSyncExternalStore(watchLine, () => navigator.onLine)

type State = "before" | "playing" | "paused" | "done" | "off" | "drag"

type PlayerProps = {
  opened: OpenExplanation
  id: string
  name: string
  reading: Reading
  /** Not while MathLab is in its place. */
  active: boolean
  /** Grows each time the student comes back to it from MathLab. */
  goOn: number
  /** «ارجع إلى صفحة 105». */
  backName: string
  onAlone: (from: FromVideo) => void
  onClose: () => void
  /** D123, over the picture. */
  watermark?: React.ReactNode
}

/**
 * «فيديو الشرح» is a video player and nothing else (D269, board J54). What is
 * recorded is played; what is not yet, which is everything today, is written
 * step by step inside the same picture, under the same keys.
 */
export function Player(props: PlayerProps) {
  const { explanation } = props.opened
  if (!isFilm(explanation)) return <NotPrepared {...props} />
  return explanation.video_url ? (
    <Recorded {...props} src={explanation.video_url} />
  ) : (
    <Written {...props} />
  )
}

function Written(props: PlayerProps) {
  const { opened, goOn, id, name, reading } = props
  const { explanation, position } = opened
  const clock = useBoardClock(
    explanation.duration_ms ?? 0,
    position ?? 0,
    goOn > 0,
  )
  const [words, setWords] = useState(false)
  return (
    <Theatre
      {...props}
      {...{ clock, words, setWords }}
      picture={
        <WrittenBoard
          {...{ id, name, explanation, reading }}
          position={clock.position}
        />
      }
    />
  )
}

function Recorded({ src, ...props }: PlayerProps & { src: string }) {
  const { opened, goOn, name } = props
  const { explanation, position } = opened
  const video = useRef<HTMLVideoElement>(null)
  const clock = useVideoClock(
    video,
    explanation.duration_ms ?? 0,
    position ?? 0,
    goOn > 0,
  )
  const [words, setWords] = useState(false)
  const said = useSaid(video, explanation.captions_url, words)
  return (
    <Theatre
      {...props}
      {...{ clock, words, setWords, said, video }}
      picture={
        <Recording
          video={video}
          src={src}
          captions={explanation.captions_url}
          label={`فيديو الشرح، ${name.replaceAll("$", "")}`}
        />
      }
    />
  )
}

type PhoneVideo = HTMLVideoElement & { webkitEnterFullscreen?: () => void }

function Theatre({
  opened: { explanation, changed, keeper },
  active,
  goOn,
  backName,
  onAlone,
  onClose,
  watermark,
  clock,
  words,
  setWords,
  said,
  video,
  picture,
}: PlayerProps & {
  clock: Clock
  /** «النص». */
  words: boolean
  setWords: (on: boolean) => void
  /** From the recording's own captions, where it brings any. */
  said?: string
  video?: React.RefObject<PhoneVideo | null>
  picture: React.ReactNode
}) {
  const all = explanation.steps ?? []
  const { position, duration, playing, at } = clock
  const saving = useSyncExternalStore(
    keeper.outbox.watch,
    () => keeper.outbox.state,
  )
  const online = useOnline()
  const stop = studyStop.use()
  const { tell, line } = useTell()
  const [dragging, setDragging] = useState(false)
  const ended = position >= duration - END_MS
  const step = currentStep(all, position)

  const save = useCallback(() => {
    keeper.save(at.current, currentStep(all, at.current).index)
  }, [keeper, all, at])

  // At every stop, and every few seconds before it.
  const played = useRef(playing)
  useEffect(() => {
    if (!playing) {
      if (played.current) save()
      return
    }
    played.current = true
    const timer = setInterval(save, SAVE_EVERY_MS)
    const leaving = () => {
      if (document.visibilityState !== "hidden") return
      clock.pause()
      save()
    }
    document.addEventListener("visibilitychange", leaving)
    return () => {
      clearInterval(timer)
      document.removeEventListener("visibilitychange", leaving)
    }
  }, [playing, save, clock.pause])
  // Closing while it plays is a stop too.
  useEffect(
    () => () => {
      if (played.current) save()
    },
    [save],
  )
  // D122, D228: nothing goes on past a place the server has not confirmed.
  const lost =
    !online || clock.broken || (saving === "failed" && !keeper.outbox.refused)
  const failed = saving === "failed" || !!stop || !online
  useEffect(() => {
    if (failed) clock.pause()
  }, [failed, clock.pause])
  // Back from MathLab: on from the very point he left it at.
  const seen = useRef(goOn)
  useEffect(() => {
    if (seen.current === goOn) return
    seen.current = goOn
    if (!ended && !failed) clock.play()
  }, [goOn, ended, failed, clock.play])

  const state: State =
    lost && !keeper.elsewhere && !stop
      ? "off"
      : dragging
        ? "drag"
        : playing
          ? "playing"
          : ended
            ? "done"
            : position > 0
              ? "paused"
              : "before"

  const room = useRef<HTMLDivElement>(null)
  const { full, toggleFull } = useFullScreen(room, video)
  const { idle, wake } = useIdle(state === "playing")

  const alone = () => {
    if (state === "off") return
    if (full) toggleFull()
    if (state === "done") return onAlone({ explanation, start: null })
    clock.pause()
    save()
    onAlone({
      explanation,
      start: {
        explanation_version: explanation.version ?? 1,
        position_ms: Math.round(at.current),
        step_index: currentStep(all, at.current).index,
      },
    })
  }
  const press = () => {
    if (stop) return
    if (state === "off") {
      if (clock.broken) clock.retry()
      keeper.outbox.retry()
      if (!online) tell("الشرح يحتاج إلى اتصال.")
    } else if (!playing) clock.play()
    else if (ON_PAUSE === "jump") alone()
    else clock.pause()
  }

  /** Goes to a moment, and then does what it was doing. */
  const was = useRef<State>("paused")
  const settle = () => {
    if (stop) return
    if (was.current === "playing" && at.current < duration - END_MS)
      clock.play()
    else {
      played.current = true
      save()
    }
  }
  const go = (to: number) => {
    if (state === "off") return
    was.current = state
    clock.seek(to)
    settle()
  }
  const goToStep = ({ start_ms }: ExplanationStep) => {
    // After its end, a step is asked for to be seen again.
    was.current = state === "done" ? "playing" : state
    clock.seek(start_ms)
    settle()
  }

  // The keys of a good player, unless something else has the keyboard.
  const keys = (event: KeyboardEvent) => {
    const { key, target, ctrlKey, metaKey, altKey } = event
    if (event.defaultPrevented || ctrlKey || metaKey || altKey) return
    const on = target as Element
    if (on.closest?.("input, textarea, [contenteditable=true]")) return
    const line = !!on.closest?.("[role=slider]")
    const moves: Record<string, () => void> = {
      ArrowRight: () => go(at.current + ARROW_MS),
      ArrowLeft: () => go(at.current - ARROW_MS),
      ...(line && {
        ArrowUp: () => go(at.current + ARROW_MS),
        ArrowDown: () => go(at.current - ARROW_MS),
        Home: () => go(0),
        End: () => go(duration),
      }),
      f: toggleFull,
      m: toggleSound,
    }
    // The Arabic keyboard has other letters on the same two keys.
    const named =
      event.code === "KeyF" ? "f" : event.code === "KeyM" ? "m" : key
    if (key === " ") {
      // On a key of the player the bar presses that key.
      if (on.closest?.("a, button")) return
      press()
    } else if (moves[named]) moves[named]()
    else return
    event.preventDefault()
    wake()
  }
  const toggleSound = () => {
    if (clock.sound) clock.sound.set(!clock.sound.on)
    else tell("هذا الشرح بلا صوت بعد.")
  }
  const pressed = useRef(keys)
  pressed.current = keys
  useEffect(() => {
    if (!active) return
    const listen = (event: KeyboardEvent) => pressed.current(event)
    document.addEventListener("keydown", listen)
    return () => document.removeEventListener("keydown", listen)
  }, [active])

  const play = useRef<HTMLButtonElement>(null)
  /** The key over the picture goes away when it is pressed. */
  const pressOver = () => {
    press()
    play.current?.focus({ preventScroll: true })
  }
  /** A finger first brings the hidden keys back, and then stops it. */
  const asleep = useRef(false)
  const dead = state === "off"
  const caption =
    !words || state === "before" || state === "done" || dead
      ? null
      : (said ?? captionOf(step))
  const sound = clock.sound?.on ?? false

  return (
    // biome-ignore lint/a11y/noStaticElementInteractions: any sign of him brings the keys back.
    <div
      ref={room}
      data-player={state}
      data-position={Math.round(position)}
      data-idle={idle || undefined}
      data-full={full || undefined}
      className="vf-room"
      onPointerMove={wake}
      onPointerDownCapture={() => {
        asleep.current = idle
        wake()
      }}
      onFocus={wake}
    >
      <div className="vf-turn">
        <section aria-label="الفيديو" className="vf-stage">
          <div className="vf-picture" hidden={dead}>
            {picture}
            {watermark}
          </div>
          {/* biome-ignore lint/a11y/noStaticElementInteractions: the key and the space bar do the same. */}
          {/* biome-ignore lint/a11y/useKeyWithClickEvents: as above. */}
          <div
            data-press
            className={cn(
              "vf-dim",
              state !== "playing" && state !== "drag" && "vf-dimmed",
            )}
            onClick={({ nativeEvent }) => {
              const { pointerType } = nativeEvent as PointerEvent
              if (pointerType === "touch" && asleep.current) return
              press()
            }}
          />
          {clock.waiting && !dead && (
            <p role="status" className="vf-waiting">
              جارٍ التحميل…
            </p>
          )}
          <Over state={state}>
            {state === "before" && (
              <>
                <button
                  type="button"
                  aria-label="شغّل الشرح"
                  className="vf-go"
                  onClick={pressOver}
                >
                  <Icon name="play" size={40} />
                </button>
                <p>
                  {stepsInWords(all.length)}. أوقف الشرح متى أردت وأكمل وحدك.
                </p>
              </>
            )}
            {state === "paused" && (
              <div className="vf-keys">
                <button
                  type="button"
                  className="app-key app-key-main vf-two"
                  onClick={alone}
                >
                  <span>كمّل الحل بنفسي</span>{" "}
                  <small>
                    في <bdi>MathLab</bdi>، من الخطوة {step.index}
                  </small>
                </button>
                <button type="button" className="app-key" onClick={pressOver}>
                  كمّل الفيديو
                </button>
              </div>
            )}
            {state === "done" && (
              <>
                <p className="vf-title">انتهى الشرح.</p>
                <div className="vf-keys">
                  <button
                    type="button"
                    className="app-key app-key-main"
                    onClick={() => tell("السؤال المشابه غير جاهز بعد.")}
                  >
                    جرّب سؤال مشابه
                  </button>
                  <button type="button" className="app-key" onClick={pressOver}>
                    أعد الفيديو
                  </button>
                  <button type="button" className="app-key" onClick={onClose}>
                    {backName}
                  </button>
                </div>
              </>
            )}
            {dead && (
              <>
                <h3 className="vf-title">
                  {online && clock.broken ? "لم يصل الفيديو" : "لا يوجد إنترنت"}
                </h3>
                <p>توقّف الشرح. نكمل من آخر موضع محفوظ عند عودة الاتصال.</p>
                <button
                  type="button"
                  className="app-key app-key-main"
                  onClick={press}
                >
                  حاول مرة ثانية
                </button>
              </>
            )}
          </Over>
          {caption && (
            <div data-caption className="vf-caption">
              <RichText text={caption} fallback={caption} />
            </div>
          )}
          <Notices
            stop={stop}
            changed={changed && state === "before"}
            refused={saving === "failed" && !lost}
            elsewhere={!!keeper.elsewhere}
            onTakeOver={() => {
              const place = keeper.takeOver()
              if (place !== undefined) clock.seek(place)
            }}
          />
        </section>

        <div className="vf-controls" inert={dead}>
          <Timeline
            steps={all}
            position={position}
            duration={duration}
            dragging={dragging}
            onGrab={() => {
              was.current = state === "before" ? "playing" : state
              if (state === "done") was.current = "playing"
              setDragging(true)
              clock.pause()
            }}
            onMove={clock.seek}
            onDrop={() => {
              setDragging(false)
              settle()
            }}
            onStep={goToStep}
          />
          {/* biome-ignore lint/a11y/useSemanticElements: keys, not a form. */}
          <div role="group" aria-label="أزرار الفيديو" className="vf-row-keys">
            <button
              ref={play}
              type="button"
              aria-label={
                playing ? "أوقف" : state === "done" ? "أعد الفيديو" : "شغّل"
              }
              aria-disabled={!!stop || undefined}
              className="vf-key"
              onClick={press}
            >
              <Shape name={playing ? "pause" : "play"} />
            </button>
            <button
              type="button"
              aria-label="ارجع 10 ثوانٍ"
              className="vf-key"
              onClick={() => go(at.current - BACK_MS)}
            >
              <Shape name="ten" />
            </button>
            <button
              type="button"
              aria-label="الصوت"
              aria-pressed={sound}
              data-silent={!clock.sound || undefined}
              className="vf-key"
              onClick={toggleSound}
            >
              <Shape name={sound ? "sound" : "mute"} />
            </button>
            <div className="vf-time">
              <bdi>
                {clockTime(position)} / {clockTime(duration)}
              </bdi>
              <div data-step-name className="vf-step">
                <RichText text={stepName(step)} fallback={null} />
              </div>
            </div>
            <button
              type="button"
              className="app-key vf-mine"
              aria-disabled={dead || undefined}
              onClick={alone}
            >
              <Icon name="pen" />
              {state === "done" ? "حلّ لحالك" : "كمّل بنفسي"}
            </button>
            <button
              type="button"
              aria-pressed={words}
              className="vf-key vf-word"
              onClick={() => setWords(!words)}
            >
              النص
            </button>
            <button
              type="button"
              aria-label={`السرعة ${clock.speed}`}
              className="vf-key vf-word"
              onClick={clock.nextSpeed}
            >
              <bdi dir="ltr">×{clock.speed}</bdi>
            </button>
            <button
              type="button"
              aria-label={full ? "اخرج من ملء الشاشة" : "ملء الشاشة"}
              className="vf-key"
              onClick={toggleFull}
            >
              <Shape name={full ? "small" : "full"} />
            </button>
          </div>
        </div>
        {line}
      </div>
      <Below tell={tell} />
    </div>
  )
}

/** Under the keys on a phone. On a wide screen it stands in the line above. */
function Below({ tell }: { tell: (text: string) => void }) {
  return (
    <div className="vf-below">
      <LessonIdea tell={tell} />
    </div>
  )
}

/** What he can do now, over the picture. */
function Over({
  state,
  children,
}: {
  state: string
  children: React.ReactNode
}) {
  return (
    <div key={state} data-over={state} className="vf-over">
      <div>{children}</div>
    </div>
  )
}

const SHAPES = {
  play: "M8 5.500l10.500 6.500-10.500 6.500z",
  pause: "M8.500 5.500v13M15.500 5.500v13",
  ten: "M4 12.500a8 8 0 1 0 2.600-5.900M7 2.500v4.300h4.300",
  sound:
    "M4 9.500v5h3.500L12 18.500v-13L7.500 9.500zM15 9.500a3.500 3.500 0 0 1 0 5M17.500 7a7 7 0 0 1 0 10",
  mute: "M4 9.500v5h3.500L12 18.500v-13L7.500 9.500zM15.500 9.500l5 5M20.500 9.500l-5 5",
  full: "M4 9V4h5M15 4h5v5M20 15v5h-5M9 20H4v-5",
  small: "M9 4v5H4M20 9h-5V4M15 20v-5h5M4 15h5v5",
}

function Shape({ name }: { name: keyof typeof SHAPES }) {
  return (
    <svg
      aria-hidden="true"
      data-shape={name}
      width="24"
      height="24"
      viewBox="0 0 24 24"
      className="vf-shape"
    >
      <path d={SHAPES[name]} />
      {name === "ten" && (
        <text x="12" y="16">
          10
        </text>
      )}
    </svg>
  )
}

/** The keys leave while it plays, and come back with any sign of him. */
function useIdle(playing: boolean) {
  const [idle, setIdle] = useState(false)
  const timer = useRef<number>(undefined)
  const wake = useCallback(() => {
    setIdle(false)
    clearTimeout(timer.current)
    timer.current = window.setTimeout(() => setIdle(true), IDLE_MS)
  }, [])
  // biome-ignore lint/correctness/useExhaustiveDependencies: counted anew when it starts and stops.
  useEffect(() => {
    wake()
    return () => clearTimeout(timer.current)
  }, [playing, wake])
  return { idle: idle && playing, wake }
}

/**
 * The browser's own full screen where it gives one to any element. An iPhone
 * gives it only to a `<video>`; for the written board there, the room covers the
 * page instead. On an upright phone the picture is turned (styles/film.css).
 */
function useFullScreen(
  room: React.RefObject<HTMLDivElement | null>,
  video?: React.RefObject<PhoneVideo | null>,
) {
  const [full, setFull] = useState(false)
  useEffect(() => {
    const changed = () => setFull(document.fullscreenElement === room.current)
    document.addEventListener("fullscreenchange", changed)
    return () => document.removeEventListener("fullscreenchange", changed)
  }, [room])
  // Where the room covers the page, Escape puts it back, and not the page out.
  useEffect(() => {
    if (!full || document.fullscreenElement) return
    const dialog = room.current?.closest("dialog")
    const back = (event: Event) => {
      event.preventDefault()
      event.stopImmediatePropagation()
      setFull(false)
    }
    dialog?.addEventListener("cancel", back, true)
    return () => dialog?.removeEventListener("cancel", back, true)
  }, [full, room])
  const toggleFull = () => {
    const node = room.current
    if (!node) return
    if (full) {
      if (document.fullscreenElement) document.exitFullscreen()
      else setFull(false)
    } else if (node.requestFullscreen)
      node.requestFullscreen().catch(() => setFull(true))
    else if (video?.current?.webkitEnterFullscreen)
      video.current.webkitEnterFullscreen()
    else setFull(true)
  }
  return { full, toggleFull }
}

/** «لا يوجد شرح بعد»: the question is there all the same, and a clean sheet. */
function NotPrepared({
  opened: { explanation },
  id,
  name,
  reading,
  backName,
  onAlone,
  onClose,
}: PlayerProps) {
  const { tell, line } = useTell()
  const example = reading.isExample(id)
  const solved = !!reading.get(id)?.element.solution
  const { data: hints } = useQuery({
    queryKey: ["hints", id],
    queryFn: () => getHints(id),
    enabled: !example,
  })
  const page = backName.replace("ارجع إلى ", "")
  const under = [
    hints?.prepared && (hints.prepared > 1 ? "التلميحان" : "التلميح"),
    solved && "الحل",
  ]
    .filter(Boolean)
    .join(" و")
  return (
    <div data-player="none" className="vf-room">
      <div className="vf-turn">
        <section aria-label="الفيديو" className="vf-stage">
          <div data-over="none" className="vf-over">
            <div data-not-prepared>
              <CutOut id={id} name={name} reading={reading} />
              <h3 className="vf-title">لا يوجد شرح بعد</h3>
              <p role="status">
                {example
                  ? "لم نُجهّز فيديو لهذا المثال."
                  : "لم نُجهّز فيديو لهذا السؤال."}{" "}
                {example
                  ? explanation.not_prepared_reason === "page_missing" &&
                    "حلّ المثال مطبوع في الكتاب."
                  : under && `${under} تحت السؤال في ${page}.`}
              </p>
              <div className="vf-keys">
                <button
                  type="button"
                  className="app-key app-key-main"
                  onClick={onClose}
                >
                  {backName}
                </button>
                <button
                  type="button"
                  className="app-key"
                  onClick={() => onAlone({ explanation, start: null })}
                >
                  حلّ لحالك
                </button>
              </div>
            </div>
          </div>
        </section>
      </div>
      <Below tell={tell} />
      {line}
    </div>
  )
}

function Notices({
  stop,
  changed,
  refused,
  elsewhere,
  onTakeOver,
}: {
  /** Study is on another device (D160). */
  stop?: StudyStop
  changed: boolean
  /** The server would not take the place, and a connection is not what lacks. */
  refused: boolean
  elsewhere: boolean
  onTakeOver: () => void
}) {
  return (
    <div role="status" className="vf-notice">
      {stop ? (
        <StudyNote stop={stop} />
      ) : elsewhere ? (
        <>
          <p>تابعت هذا الشرح من مكان ثانٍ، فتوقّف حفظ موضعك هون.</p>
          <button type="button" className="app-quiet" onClick={onTakeOver}>
            كمّل من آخر موضع
          </button>
        </>
      ) : refused ? (
        <p>لم يُحفظ موضعك.</p>
      ) : changed ? (
        <p>تغيّر هذا الشرح من آخر مرة، فبدأ من أوله.</p>
      ) : null}
    </div>
  )
}
