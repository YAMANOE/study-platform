import { useQuery } from "@tanstack/react-query"
import {
  memo,
  useCallback,
  useEffect,
  useRef,
  useState,
  useSyncExternalStore,
} from "react"

import { Icon } from "@/components/app/icon"
import type { FromVideo } from "@/components/book/full-screen"
import { ShownWith, Unsettled } from "@/components/book/printed"
import { Sign } from "@/components/exam/icon"
import { CutOut } from "@/components/explain/cut-out"
import { Row, StepPicture, Writing } from "@/components/explain/row"
import { Tool } from "@/components/explain/tool"
import { RichText } from "@/components/rich-text"
import { StudyNote } from "@/components/study-device"
import { type ExplanationStep, getHints } from "@/lib/api"
import type { Reading } from "@/lib/library"
import { type StudyStop, studyStop } from "@/lib/notices"
import {
  currentStep,
  type OpenExplanation,
  writtenAt,
  writtenShare,
} from "@/lib/practice"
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

const steps = (count: number) =>
  count === 1
    ? "خطوة واحدة"
    : count === 2
      ? "خطوتان"
      : `${count} ${count % 100 >= 3 && count % 100 <= 10 ? "خطوات" : "خطوة"}`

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

type State = "before" | "playing" | "paused" | "done" | "off"

/**
 * «فيديو الشرح» on the approved board (J54): the question at the right, every
 * step in its row, and the one key that plays. There is no recorded video yet,
 * so the steps written in the book are written here again, one after another.
 */
export function Player({
  opened: { explanation, position: from, changed, keeper },
  id,
  name,
  reading,
  active,
  goOn,
  backName,
  onAlone,
  onClose,
  tell,
}: {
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
  tell: (text: string) => void
}) {
  const all = explanation.steps ?? []
  const duration = explanation.duration_ms ?? 0
  const clock = usePlayback(duration, from ?? 0, goOn > 0 && duration > 0)
  const { position, playing, at } = clock
  const [words, setWords] = useState(true)
  const saving = useSyncExternalStore(
    keeper.outbox.watch,
    () => keeper.outbox.state,
  )
  const online = useOnline()
  const stop = studyStop.use()
  const ended = position >= duration
  const step = all.length > 0 ? currentStep(all, position) : undefined

  const save = useCallback(() => {
    if (all.length === 0) return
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
  const lost = !online || (saving === "failed" && !keeper.outbox.refused)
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
      : playing
        ? "playing"
        : ended
          ? "done"
          : position > 0
            ? "paused"
            : "before"
  const press = () => {
    if (stop) return
    if (state === "off") {
      keeper.outbox.retry()
      tell("الشرح يحتاج إلى اتصال.")
    } else if (playing) clock.pause()
    else clock.play()
  }
  // The space bar plays and stops, unless something else has the keyboard.
  const pressed = useRef(press)
  pressed.current = press
  const none = !step
  useEffect(() => {
    if (!active || none) return
    const space = (event: KeyboardEvent) => {
      if (event.key !== " " || event.defaultPrevented) return
      if ((event.target as Element).closest?.("a, button, input, textarea"))
        return
      event.preventDefault()
      pressed.current()
    }
    document.addEventListener("keydown", space)
    return () => document.removeEventListener("keydown", space)
  }, [active, none])

  if (!step)
    return (
      <NotPrepared
        {...{ explanation, id, name, reading, backName, onClose }}
        onAlone={() => onAlone({ explanation, start: null })}
      />
    )

  const alone = () => {
    if (state === "off") return
    if (state === "done") return onAlone({ explanation, start: null })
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
  const goTo = (one: ExplanationStep) => {
    if (stop) return
    // Once it has all been seen, one step is looked at again by itself.
    if (ended) clock.replay(one.start_ms, one.end_ms)
    else {
      clock.seek(one.start_ms)
      clock.play()
    }
  }
  const back = () => {
    const index = Math.max(0, step.index - 1 - (state === "done" ? 0 : 1))
    const one = all[index]
    if (playing) return clock.seek(one.start_ms)
    // Stopped, it stands there written in full.
    clock.seek(writtenAt(one))
    played.current = true
    save()
  }

  return (
    <div
      data-player={state}
      data-position={Math.round(position)}
      className="contents"
    >
      <CutOut id={id} name={name} reading={reading} hidden={state === "off"} />
      {state === "off" ? (
        <Gone title="لا يوجد إنترنت" label="سبورة الشرح">
          توقّف الشرح. نكمل من آخر موضع محفوظ عند عودة الاتصال.
        </Gone>
      ) : (
        <Board
          steps={all}
          position={position}
          explanation={explanation}
          reading={reading}
          onPress={goTo}
        />
      )}
      <section aria-label="كلام الشرح" className="ex-slot">
        <Notices
          stop={stop}
          changed={changed}
          refused={saving === "failed" && !lost}
          elsewhere={!!keeper.elsewhere}
          onTakeOver={() => {
            const place = keeper.takeOver()
            if (place !== undefined) clock.seek(place)
          }}
        />
        {state === "before" && (
          <>
            <p className="ex-say">
              {steps(all.length)}. أوقف الشرح متى أردت وأكمل وحدك.
            </p>
            <Later
              name="شوف فكرة الدرس"
              onPress={() => tell("مقدمة الدرس غير جاهزة بعد.")}
            />
          </>
        )}
        {(state === "playing" || state === "paused") && words && (
          <>
            <p className="app-t14 app-soft">
              الخطوة {step.index} من {all.length}
            </p>
            {step.reason && !step.unresolved && (
              <RichText text={step.reason} fallback={null} className="ex-say" />
            )}
          </>
        )}
        {state === "done" && (
          <>
            <p className="ex-say">انتهى الشرح. اضغط أي خطوة لتعيدها.</p>
            <Later
              name="جرّب سؤال مشابه"
              onPress={() => tell("السؤال المشابه غير جاهز بعد.")}
            />
          </>
        )}
        {state === "off" ? (
          <p className="ex-say">الشرح يحتاج إلى اتصال.</p>
        ) : (
          <p className="app-t14 app-soft ex-draft">
            سبورة تجريبية، بدون صوت المدرّس.
          </p>
        )}
      </section>
      {/* biome-ignore lint/a11y/useSemanticElements: tools, not a form. */}
      <div role="group" aria-label="أدوات الشرح" className="ex-tools">
        <Tool
          sign="rewind"
          name="الخطوة السابقة"
          disabled={state === "off" || state === "before" || !!stop}
          onClick={back}
        />
        <Tool
          name="السرعة"
          aria-label={`السرعة ${clock.speed}`}
          disabled={state === "off"}
          onClick={clock.nextSpeed}
        >
          <bdi dir="ltr" className="ex-speed">
            {clock.speed}×
          </bdi>
        </Tool>
        <Tool
          sign="words"
          name="النص"
          aria-label="نص الخطوة"
          aria-pressed={words}
          disabled={state === "off"}
          onClick={() => setWords(!words)}
        />
      </div>
      <div className="ex-swap">
        <button
          type="button"
          aria-disabled={state === "off"}
          className="app-key"
          onClick={alone}
        >
          {state === "done" ? "حلّ لحالك" : "بدي أكمّل لحالي"}
        </button>
      </div>
      <div className="ex-main">
        {state === "done" ? (
          <button
            type="button"
            className="app-key app-key-main"
            onClick={onClose}
          >
            {backName}
          </button>
        ) : (
          <button
            type="button"
            aria-disabled={!!stop}
            className="app-key app-key-main"
            onClick={press}
          >
            {state !== "off" && (
              <Sign
                name={playing ? "pause" : "play"}
                size={24}
                className="ex-solid"
              />
            )}
            {
              {
                off: "حاول مرة ثانية",
                playing: "أوقف",
                paused: "متابعة",
                before: "شغّل الشرح",
              }[state]
            }
          </button>
        )}
      </div>
    </div>
  )
}

/** Something of the plan that is not built yet. */
function Later({ name, onPress }: { name: string; onPress: () => void }) {
  return (
    <button type="button" className="app-act" onClick={onPress}>
      <Icon name="next" />
      {name}
    </button>
  )
}

/** In place of the board. */
export function Gone({
  title,
  label,
  children,
  ...rest
}: { title: string; label: string } & React.ComponentProps<"section">) {
  return (
    <section aria-label={label} className="ex-board" {...rest}>
      <div role="status" className="ex-gone">
        <h3 className="app-t28">{title}</h3>
        <p>{children}</p>
      </div>
    </section>
  )
}

/** «لا يوجد شرح بعد»: the question is there all the same, and a clean sheet. */
function NotPrepared({
  explanation,
  id,
  name,
  reading,
  backName,
  onAlone,
  onClose,
}: {
  explanation: OpenExplanation["explanation"]
  id: string
  name: string
  reading: Reading
  backName: string
  onAlone: () => void
  onClose: () => void
}) {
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
    <div data-player="none" className="contents">
      <CutOut id={id} name={name} reading={reading} />
      <Gone title="لا يوجد شرح بعد" label="سبورة الشرح" data-not-prepared>
        {example ? "لم نُجهّز فيديو لهذا المثال." : "لم نُجهّز فيديو لهذا السؤال."}
      </Gone>
      <section aria-label="كلام الشرح" className="ex-slot">
        {example
          ? explanation.not_prepared_reason === "page_missing" && (
              <p className="ex-say">حلّ المثال مطبوع في الكتاب.</p>
            )
          : under && (
              <p className="ex-say">
                {under} تحت السؤال في {page}.
              </p>
            )}
      </section>
      <div className="ex-tools" />
      <div className="ex-swap">
        <button type="button" className="app-key" onClick={onAlone}>
          حلّ لحالك
        </button>
      </div>
      <div className="ex-main">
        <button
          type="button"
          className="app-key app-key-main"
          onClick={onClose}
        >
          {backName}
        </button>
      </div>
    </div>
  )
}

const bare = (text: string) => text.replace(/[$\s]/g, "")

function Board({
  steps,
  position,
  explanation,
  reading,
  onPress,
}: {
  steps: ExplanationStep[]
  position: number
  explanation: OpenExplanation["explanation"]
  reading: Reading
  onPress: (step: ExplanationStep) => void
}) {
  const board = useRef<HTMLElement>(null)
  const [stillness] = useState(calm)
  const now = position > 0 ? currentStep(steps, position).index : 0

  // On a low screen the board follows the pen, with the line before it.
  useEffect(() => {
    const node = board.current
    const row = node?.querySelector<HTMLElement>(`[data-step="${now}"]`)
    if (!node || !row) return
    const end = row.offsetTop + row.offsetHeight + 8 - node.clientHeight
    if (end > node.scrollTop || row.offsetTop < node.scrollTop)
      node.scrollTo({
        top: Math.max(0, end),
        behavior: calm() ? "instant" : "smooth",
      })
  }, [now])

  const several = (explanation.questions?.length ?? 0) > 1
  const ended = position >= (steps.at(-1)?.end_ms ?? 0)
  return (
    <section
      ref={board}
      data-board
      aria-label="سبورة الشرح"
      className="ex-board"
    >
      <ol
        className="ex-rows"
        style={{ "--rows": Math.min(Math.max(steps.length, 3), 4) } as object}
      >
        {steps.map((step, index) => {
          const { id, start_ms, end_ms, question_id } = step
          const share = writtenShare(step, position)
          const branch = explanation.questions?.find(
            (one) => one.id === question_id,
          )
          const first = steps[index - 1]?.question_id !== question_id
          const last = steps[index + 1]?.question_id !== question_id
          const result = branch ? branch.result : explanation.result
          const begun = position > start_ms || (index === 0 && position > 0)
          return (
            <Row
              key={id}
              data-step={step.index}
              data-written={share === 1}
              number={step.index}
              reason={step.unresolved ? null : step.reason}
              over={
                several && first && branch?.number
                  ? `السؤال ${branch.number}`
                  : undefined
              }
              passed={Math.min(
                Math.max((position - start_ms) / (end_ms - start_ms), 0),
                1,
              )}
              current={!ended && now === step.index}
              begun={begun}
              onPress={() => onPress(step)}
            >
              <Writing share={share < 1 && stillness ? 0 : share}>
                <Line step={step} reading={reading} />
              </Writing>
              {share === 1 && <ShownWith id={id} reading={reading} />}
              {share === 1 &&
                last &&
                result &&
                !bare(step.text).endsWith(bare(result)) && (
                  <div data-result className="ex-result">
                    <b className="app-strong">الناتج</b>
                    <RichText
                      text={result}
                      fallback={<StepPicture id={id} reading={reading} />}
                    />
                  </div>
                )}
            </Row>
          )
        })}
      </ol>
    </section>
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
    <div role="status" className={cn("ex-notice", stop && "ex-notice-plain")}>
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
