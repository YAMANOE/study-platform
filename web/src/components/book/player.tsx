import {
  memo,
  useCallback,
  useEffect,
  useLayoutEffect,
  useRef,
  useState,
  useSyncExternalStore,
} from "react"

import type { FromVideo } from "@/components/book/full-screen"
import { PrintedRegion } from "@/components/book/page-image"
import { ShownWith, Statement, Unsettled } from "@/components/book/printed"
import { RichText } from "@/components/rich-text"
import { StepBlock } from "@/components/step-block"
import { StudyNote } from "@/components/study-device"
import { Button } from "@/components/ui/button"
import type { ExplanationStep } from "@/lib/api"
import type { Reading } from "@/lib/library"
import { type StudyStop, studyStop } from "@/lib/notices"
import { currentStep, type OpenExplanation, writtenShare } from "@/lib/practice"
import { cn } from "@/lib/utils"

const SPEEDS = [1, 1.25, 1.5, 0.75]
/** While it plays, the place is saved this often, and at every stop. */
const SAVE_EVERY_MS = 5000

const calm = () => matchMedia("(prefers-reduced-motion: reduce)").matches

/** The clock of an explanation. Speed changes its pace and not its times. */
function usePlayback(duration: number, from: number, autoplay: boolean) {
  const [position, setPosition] = useState(from)
  const [playing, setPlaying] = useState(autoplay)
  const [speed, setSpeed] = useState(1)
  const at = useRef(from)
  const stopAt = useRef(duration)

  const seek = useCallback(
    (to: number) => {
      at.current = Math.min(Math.max(to, 0), duration)
      stopAt.current = duration
      setPosition(at.current)
    },
    [duration],
  )

  useEffect(() => {
    if (!playing) return
    let last = performance.now()
    let frame = requestAnimationFrame(function tick(now) {
      // A page that was out of sight does not jump ahead by the time away.
      const passed = Math.min(Math.max(now - last, 0), 250)
      last = now
      at.current = Math.min(at.current + passed * speed, stopAt.current)
      setPosition(at.current)
      if (at.current >= stopAt.current) setPlaying(false)
      else frame = requestAnimationFrame(tick)
    })
    return () => cancelAnimationFrame(frame)
  }, [playing, speed])

  return {
    position,
    playing,
    speed,
    at,
    seek,
    pause: useCallback(() => setPlaying(false), []),
    play: () => {
      if (at.current >= duration) seek(0)
      stopAt.current = duration
      setPlaying(true)
    },
    /** Plays one part again and stops at its end. */
    replay: (start: number, end: number) => {
      seek(start)
      stopAt.current = end
      setPlaying(true)
    },
    nextSpeed: () =>
      setSpeed(SPEEDS[(SPEEDS.indexOf(speed) + 1) % SPEEDS.length]),
  }
}

export function Player({
  opened: { explanation, position: from, changed, keeper },
  id,
  reading,
  onAlone,
}: {
  opened: OpenExplanation
  id: string
  reading: Reading
  onAlone: (from: FromVideo) => void
}) {
  const steps = explanation.steps ?? []
  const duration = explanation.duration_ms ?? 0
  const clock = usePlayback(duration, from ?? 0, from === null && duration > 0)
  const { position, playing, at } = clock
  const [choosing, setChoosing] = useState(false)
  const saving = useSyncExternalStore(
    keeper.outbox.watch,
    () => keeper.outbox.state,
  )
  const stop = studyStop.use()
  const ended = position >= duration
  const step = steps.length > 0 ? currentStep(steps, position) : undefined

  const save = useCallback(() => {
    if (steps.length === 0) return
    keeper.save(at.current, currentStep(steps, at.current).index)
  }, [keeper, steps, at])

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
  useEffect(() => {
    if (saving === "failed" || stop) clock.pause()
  }, [saving, stop, clock.pause])

  if (steps.length === 0 || !step)
    return (
      <div className="h-full overflow-y-auto">
        <div className="mx-auto flex max-w-160 flex-col gap-4 p-4">
          <Statement id={id} reading={reading} />
          <p
            data-not-prepared
            className="rounded-task bg-info-tint p-3.5 text-body"
          >
            لم يُجهَّز شرح هذا السؤال بعد.
          </p>
          <Button onClick={() => onAlone({ explanation, start: null })}>
            حلّ لحالك
          </Button>
        </div>
      </div>
    )

  const alone = () => {
    clock.pause()
    save()
    onAlone({
      explanation,
      start: {
        explanation_version: explanation.version ?? 1,
        position_ms: Math.round(at.current),
        step_index: step.index,
      },
    })
  }

  return (
    <div className="flex h-full flex-col">
      <Question opened={explanation} step={step} id={id} reading={reading} />
      <Board
        steps={steps}
        position={position}
        explanation={explanation}
        id={id}
        reading={reading}
      />
      <div className="flex-none border-t border-border pb-[max(10px,env(safe-area-inset-bottom))]">
        <div className="mx-auto flex max-w-224 flex-col px-4 pt-1.5">
          <Notices
            stop={stop}
            changed={changed}
            failed={saving === "failed"}
            elsewhere={!!keeper.elsewhere}
            onTakeOver={() => {
              const place = keeper.takeOver()
              if (place !== undefined) clock.seek(place)
            }}
          />
          <Scrubber
            steps={steps}
            duration={duration}
            position={position}
            step={step}
            onSeek={(to) => {
              clock.seek(to)
              played.current = true
              if (!playing) save()
            }}
          />
          <div className="flex items-center gap-3">
            <button
              type="button"
              onClick={playing ? clock.pause : clock.play}
              disabled={!!stop}
              className="flex min-h-13 flex-none items-center gap-1.5 rounded-button bg-brand-tint ps-3 pe-4 text-section text-brand-link active:text-brand-pressed"
            >
              <svg
                aria-hidden="true"
                width="24"
                height="24"
                viewBox="0 0 24 24"
                fill="currentColor"
              >
                <path
                  d={
                    playing
                      ? "M7 5h3.500v14H7zM13.500 5H17v14h-3.500z"
                      : "M8 5v14l11-7z"
                  }
                />
              </svg>
              {playing
                ? "إيقاف"
                : ended
                  ? "من الأول"
                  : position > 0
                    ? "متابعة"
                    : "تشغيل"}
            </button>
            {playing ? (
              <span className="flex-1" />
            ) : (
              <Button className="min-h-13 flex-1 px-3" onClick={alone}>
                بدي أكمّل لحالي
              </Button>
            )}
            <button
              type="button"
              aria-label={`سرعة التشغيل ${clock.speed}`}
              onClick={clock.nextSpeed}
              className="min-h-13 min-w-13 flex-none rounded-chip text-section text-brand-link active:text-brand-pressed"
            >
              <bdi dir="ltr">{clock.speed}×</bdi>
            </button>
          </div>
          {ended && !playing && (
            <div className="flex flex-wrap gap-x-5">
              <Button
                variant="quiet"
                onClick={() => onAlone({ explanation, start: null })}
              >
                حلّ لحالك
              </Button>
              <Button
                variant="quiet"
                aria-expanded={choosing}
                onClick={() => setChoosing(!choosing)}
              >
                راجع خطوة
              </Button>
            </div>
          )}
          {ended && !playing && choosing && (
            <ul
              aria-label="راجع خطوة"
              className="flex gap-2 overflow-x-auto px-1 py-1"
            >
              {steps.map(({ id: key, index, start_ms, end_ms }) => (
                <li key={key} className="flex-none">
                  <button
                    type="button"
                    aria-label={`الخطوة ${index}`}
                    onClick={() => {
                      setChoosing(false)
                      clock.replay(start_ms, end_ms)
                    }}
                    className="size-11 rounded-chip bg-brand-tint text-section text-brand-link active:text-brand-pressed"
                  >
                    {index}
                  </button>
                </li>
              ))}
            </ul>
          )}
        </div>
      </div>
    </div>
  )
}

/** D180: the question stays in sight, with the branch being solved now. */
const Question = memo(function Question({
  opened: { question, questions },
  step,
  id,
  reading,
}: {
  opened: OpenExplanation["explanation"]
  step: ExplanationStep
  id: string
  reading: Reading
}) {
  const branch = questions?.find((one) => one.id === step.question_id)
  const picture = (of: string) => {
    const placed = reading.get(of)
    return placed ? (
      <PrintedRegion page={placed.page} box={placed.element.bbox} />
    ) : null
  }
  return (
    <div
      data-question
      className="max-h-[32dvh] flex-none overflow-y-auto border-b border-border bg-brand-tint"
    >
      <div className="mx-auto max-w-224 px-4 py-2">
        <p className="text-meta text-ink-secondary">
          سبورة تجريبية، بدون صوت المدرّس.
        </p>
        {question && (
          <RichText
            text={question}
            fallback={picture(id)}
            className="text-body font-medium"
          />
        )}
        {branch && branch.text !== question && (
          <div data-branch className="flex items-center gap-2">
            {branch.number && (
              <span className="flex-none text-section text-brand-link">
                السؤال {branch.number}
              </span>
            )}
            <RichText
              text={branch.text}
              fallback={picture(branch.id)}
              className="min-w-0 text-question"
            />
          </div>
        )}
      </div>
    </div>
  )
})

function Board({
  steps,
  position,
  explanation,
  id,
  reading,
}: {
  steps: ExplanationStep[]
  position: number
  explanation: OpenExplanation["explanation"]
  id: string
  reading: Reading
}) {
  const board = useRef<HTMLDivElement>(null)
  const begun = steps.filter(({ start_ms }) => start_ms <= position)
  const [stillness] = useState(calm)
  const last = begun.length
  const finished = writtenShare(steps[steps.length - 1], position) === 1
  const figures = reading.figures(id)
  const above = figures.map(({ element }) => element)

  // The board follows the pen.
  // biome-ignore lint/correctness/useExhaustiveDependencies: when a line begins, and when the result comes.
  useEffect(() => {
    board.current?.scrollTo({
      top: board.current.scrollHeight,
      behavior: calm() ? "instant" : "smooth",
    })
  }, [last, finished])
  // The controls grow at the end, and must not push the result out of sight.
  useEffect(() => {
    const node = board.current
    if (!node) return
    const observer = new ResizeObserver(() =>
      node.scrollTo({ top: node.scrollHeight, behavior: "instant" }),
    )
    observer.observe(node)
    return () => observer.disconnect()
  }, [])

  return (
    <div
      ref={board}
      data-board
      className="min-h-0 flex-1 overflow-y-auto overscroll-contain bg-squares"
    >
      <div className="mx-auto flex max-w-224 flex-col px-4 pb-4">
        {figures.map(({ element, page }) => (
          <PrintedRegion key={element.id} page={page} box={element.bbox} />
        ))}
        <ol className="flex flex-col gap-4 pt-3">
          {begun.map((step, index) => {
            const share = writtenShare(step, position)
            const branch = explanation.questions?.find(
              (one) => one.id === step.question_id,
            )
            const ends = steps[step.index]?.question_id !== step.question_id
            const several = (explanation.questions?.length ?? 0) > 1
            return (
              <li key={step.id}>
                {several &&
                  branch?.number &&
                  begun[index - 1]?.question_id !== step.question_id && (
                    <h3 className="pb-2 text-section text-brand-link">
                      السؤال {branch.number}
                    </h3>
                  )}
                <StepBlock
                  data-step={step.index}
                  data-written={share === 1}
                  // A reading in doubt is shown by its picture alone.
                  reason={step.unresolved ? null : step.reason}
                  fallback={<StepPicture id={step.id} reading={reading} />}
                >
                  <Writing share={share < 1 && stillness ? 0 : share}>
                    <Line step={step} reading={reading} />
                  </Writing>
                  {share === 1 && (
                    <ShownWith id={step.id} reading={reading} except={above} />
                  )}
                </StepBlock>
                {share === 1 && ends && (
                  <Result
                    text={branch ? branch.result : explanation.result}
                    step={step}
                    reading={reading}
                  />
                )}
              </li>
            )
          })}
        </ol>
      </div>
    </div>
  )
}

/**
 * Shows a line up to where the pen is. A formula appears piece after piece as
 * KaTeX splits it, sign after sign, in the order it is read even over two lines;
 * a line of words comes up as a whole.
 */
function Writing({
  share,
  children,
}: {
  share: number
  children: React.ReactNode
}) {
  const line = useRef<HTMLDivElement>(null)
  const [words, setWords] = useState(true)
  useLayoutEffect(() => {
    const formula = line.current?.querySelector<HTMLElement>("[data-formula]")
    setWords(!formula)
    const pieces =
      formula?.querySelectorAll<HTMLElement>(
        ".katex-base > :not(.katex-strut)",
      ) ?? []
    // The last piece comes with the end: a line that looks whole is whole.
    const shown = Math.floor(share * pieces.length)
    for (const [index, piece] of pieces.entries())
      piece.style.visibility = index < shown ? "" : "hidden"
  }, [share])
  return (
    <div
      ref={line}
      className="min-w-0 text-question"
      // Pale until it is whole: «r = 6» of «r = 6 + x» reads like a full line.
      style={{ opacity: share === 1 ? undefined : words ? share / 2 : 0.5 }}
    >
      {children}
    </div>
  )
}

/** The step's own place on the page, when its text is not to be relied on. */
function StepPicture({ id, reading }: { id: string; reading: Reading }) {
  const placed = reading.get(id)
  return placed ? (
    <PrintedRegion page={placed.page} box={placed.element.bbox} />
  ) : (
    <Unsettled />
  )
}

const Line = memo(function Line({
  step,
  reading,
}: {
  step: ExplanationStep
  reading: Reading
}) {
  const picture = <StepPicture id={step.id} reading={reading} />
  if (!step.unresolved) return <RichText text={step.text} fallback={picture} />
  return (
    <>
      {picture}
      <Unsettled />
    </>
  )
})

const Result = memo(function Result({
  text,
  step,
  reading,
}: {
  text: string | null | undefined
  step: ExplanationStep
  reading: Reading
}) {
  if (!text) return null
  return (
    <div
      data-result
      className="mt-3 flex flex-wrap items-center gap-x-4 rounded-task bg-correct-tint px-3.5 py-2"
    >
      <span className="text-section text-correct">الناتج</span>
      <RichText
        text={text}
        fallback={<StepPicture id={step.id} reading={reading} />}
        className="min-w-0 text-question"
      />
    </div>
  )
})

function Notices({
  stop,
  changed,
  failed,
  elsewhere,
  onTakeOver,
}: {
  /** Study is on another device (D160). */
  stop?: StudyStop
  changed: boolean
  failed: boolean
  elsewhere: boolean
  onTakeOver: () => void
}) {
  return (
    <div role="status" className="text-meta">
      {stop ? (
        <StudyNote stop={stop} />
      ) : elsewhere ? (
        <div className="flex flex-wrap items-center gap-x-3">
          <p>تابعت هذا الشرح من مكان ثانٍ، فتوقّف حفظ موضعك هون.</p>
          <Button variant="quiet" onClick={onTakeOver}>
            كمّل من آخر موضع
          </Button>
        </div>
      ) : failed ? (
        <p>لم يُحفظ موضعك. تأكّد من اتصالك بالإنترنت.</p>
      ) : changed ? (
        <p>تغيّر هذا الشرح من آخر مرة، فبدأ من أوله.</p>
      ) : null}
    </div>
  )
}

const clockTime = (ms: number) => {
  const seconds = Math.floor(ms / 1000)
  return `${Math.floor(seconds / 60)}:${String(seconds % 60).padStart(2, "0")}`
}

function Scrubber({
  steps,
  duration,
  position,
  step,
  onSeek,
}: {
  steps: ExplanationStep[]
  duration: number
  position: number
  step: ExplanationStep
  onSeek: (to: number) => void
}) {
  const share = (ms: number) => `${(100 * ms) / duration}%`
  return (
    <div className="flex items-center gap-3">
      <div className="relative h-11 flex-1">
        <span
          aria-hidden="true"
          className="absolute inset-x-0 top-1/2 h-1.5 -translate-y-1/2 overflow-hidden rounded-full bg-brand-line"
        >
          <span
            className="block h-full bg-progress"
            style={{ width: share(position) }}
          />
        </span>
        {steps.slice(1).map(({ id, start_ms }) => (
          <span
            key={id}
            aria-hidden="true"
            data-mark
            className="absolute top-1/2 h-3 w-0.5 -translate-y-1/2 bg-brand-link"
            style={{ insetInlineStart: share(start_ms) }}
          />
        ))}
        <input
          type="range"
          aria-label="موضع الشرح"
          aria-valuetext={`${clockTime(position)} من ${clockTime(duration)}، الخطوة ${step.index}`}
          min={0}
          // Its last stop is the end, whatever the end is a fraction of.
          max={Math.ceil(duration / 100) * 100}
          step={100}
          value={position}
          onChange={(event) => onSeek(Number(event.target.value))}
          className={cn(
            "absolute inset-0 size-full cursor-pointer appearance-none bg-transparent",
            "[&::-webkit-slider-thumb]:size-5 [&::-webkit-slider-thumb]:appearance-none [&::-webkit-slider-thumb]:rounded-full [&::-webkit-slider-thumb]:bg-brand",
            "[&::-moz-range-thumb]:size-5 [&::-moz-range-thumb]:rounded-full [&::-moz-range-thumb]:border-0 [&::-moz-range-thumb]:bg-brand",
          )}
        />
      </div>
      <bdi dir="ltr" className="flex-none text-meta whitespace-nowrap">
        {clockTime(position)} / {clockTime(duration)}
      </bdi>
    </div>
  )
}
