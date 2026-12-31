import { useQuery } from "@tanstack/react-query"
import type * as React from "react"
import {
  useEffect,
  useMemo,
  useRef,
  useState,
  useSyncExternalStore,
} from "react"
import { flushSync } from "react-dom"

import { Failed, type FromVideo, Loading } from "@/components/book/full-screen"
import { Hints } from "@/components/book/hints"
import { PrintedRegion } from "@/components/book/page-image"
import { CutOut } from "@/components/explain/cut-out"
import { Tool } from "@/components/explain/tool"
import { LockNote } from "@/components/locked"
import { SolutionSheet, type SolutionSheetProps } from "@/components/mathlab"
import { StudyNote } from "@/components/study-device"
import type { ArchivedSheet } from "@/lib/api"
import type { Reading } from "@/lib/library"
import { stopOf, studyStop } from "@/lib/notices"
import { lockOf } from "@/lib/plan"
import {
  linesAt,
  openSheet,
  questionOf,
  type SheetKeeper,
  type writtenSteps,
} from "@/lib/practice"
import { dayAndTime } from "@/lib/utils"
import { apiErrorMessage, refusedSheet } from "@/lib/validation"

/** MathLab on the whole screen, with the student's own saved work in it. */
export function SheetView({
  id,
  pageId,
  name,
  reading,
  from,
  place,
  swap,
  onClose,
}: {
  /** Where the activity starts: its sheet is kept under it. */
  id: string
  /** The activity as it stands on the open page. */
  pageId: string
  name: string
  reading: Reading
  from?: FromVideo
  /** «صفحة 105». */
  place: string
  /** The way to the explanation. `started`: the sheet goes on from it. */
  swap: (started: boolean) => React.ReactNode
  onClose: () => void
}) {
  const { data, error, refetch } = useQuery({
    queryKey: ["sheet", id],
    queryFn: async () => {
      const keeper = await openSheet(id)
      const clean = !!from && !from.start && (await keeper.startClean())
      return { keeper, clean }
    },
    // Asked for at every opening, never from memory.
    gcTime: 0,
    staleTime: Number.POSITIVE_INFINITY,
    structuralSharing: false,
  })
  if (error)
    return (
      <Failed
        title="لم تُفتح الورقة"
        locked="هذه الورقة مقفلة"
        error={error}
        onRetry={() => refetch()}
      />
    )
  if (!data) return <Loading />
  const question = from
    ? questionOf(from.explanation)
    : reading.questionText(pageId)
  const placed = reading.get(pageId)
  const example = reading.isExample(pageId)
  const printed = example && reading.hasSteps(pageId)
  const compare = printed
    ? {
        name: "قارن بحل الكتاب",
        where: `حل المثال مطبوع في ${place}.`,
        onPress: onClose,
      }
    : placed?.element.solution
      ? {
          name: "قارن بحلّ المنصة",
          where: `حلّ المنصة تحت السؤال في ${place}.`,
          onPress: onClose,
        }
      : undefined
  return (
    <OpenedSheet
      {...data}
      id={id}
      picture={<CutOut id={pageId} name={name} reading={reading} />}
      compare={compare}
      swap={swap}
      question={question || reading.questionText(pageId)}
      from={from}
      hints={
        placed &&
        !example && (
          <Hints
            id={pageId}
            original={
              <PrintedRegion page={placed.page} box={placed.element.bbox} />
            }
          />
        )
      }
    />
  )
}

function OpenedSheet({
  keeper,
  clean,
  id,
  question,
  from,
  hints,
  picture,
  compare,
  swap,
}: {
  keeper: SheetKeeper
  /** The student asked for a clean sheet, and this is it. */
  clean: boolean
  id: string
  question: string
  from?: FromVideo
  /** Here too, because this is where the student is trying (D93). */
  hints: React.ReactNode
  picture: React.ReactNode
  compare?: SolutionSheetProps["compare"]
  swap: (started: boolean) => React.ReactNode
}) {
  const { outbox } = keeper
  const state = useSyncExternalStore(outbox.watch, () => outbox.state)
  // Another sheet takes this one's place on the screen.
  const [{ turn, replaced }, setShown] = useState({ turn: 0, replaced: false })
  const [asked, setAsked] = useState<{
    busy: boolean
    leaving?: boolean
    error?: unknown
  }>({ busy: false })
  // The pause just made, or the clean sheet just asked for.
  const now = !replaced && (clean || from?.start) ? from : undefined

  // What the sheet goes on from: that pause, or the one it began at.
  const start = now ? now.start : (keeper.work?.started_from ?? null)
  // biome-ignore lint/correctness/useExhaustiveDependencies: the lines are fixed until another sheet takes its place.
  const prefill = useMemo(
    () => toLines(linesAt(from?.explanation ?? keeper.explanation, start)),
    [turn],
  )
  // biome-ignore lint/correctness/useExhaustiveDependencies: as above; what is written after is the sheet's own.
  const draft = useMemo(
    () =>
      keeper.work && {
        revision: keeper.revision,
        strokes: keeper.work.strokes,
        typed: keeper.work.typed,
      },
    [turn],
  )

  // Leaving with something unsaved is the one thing worth a browser warning.
  useEffect(() => {
    const warn = (event: BeforeUnloadEvent) => {
      if (keeper.pending) event.preventDefault()
    }
    window.addEventListener("beforeunload", warn)
    return () => window.removeEventListener("beforeunload", warn)
  }, [keeper])

  const replace = async (change: () => Promise<void>) => {
    if (asked.busy) return
    // The sheet leaves the screen first and hands over all that is on it.
    // Nobody reads or writes on a sheet that is about to be another one.
    flushSync(() => setAsked({ busy: true, leaving: true }))
    let error: unknown
    try {
      await change()
    } catch (reason) {
      error = reason
    }
    setShown({ turn: turn + 1, replaced: replaced || !error })
    setAsked({ busy: false, error })
  }

  const stop = studyStop.use()
  const lock = outbox.refused ? lockOf(outbox.error) : undefined
  const refusal =
    outbox.refused && !keeper.conflict ? refusedSheet(outbox.error) : undefined

  const left = keeper.pending && (
    <p>كل اللي كتبته باقي هون على الورقة، بس آخر تعديل ما انحفظ.</p>
  )
  const again = (
    <button
      type="button"
      className="app-quiet"
      disabled={state === "saving"}
      onClick={() => outbox.retry()}
    >
      حاول مرة ثانية
    </button>
  )
  const fresh = !draft && keeper.previous.length > 0
  const notes = (
    <>
      <div role="status" className="ex-notice">
        {stop ? (
          <StudyNote stop={stop}>{left}</StudyNote>
        ) : keeper.conflict ? (
          <div data-conflict>
            <p>
              في نسخة أحدث من هذه الورقة محفوظة من مكان ثانٍ. كتابتك هون باقية
              وما انمسح منها شي، وحفظها متوقف لحد ما تختار.
            </p>
            <button
              type="button"
              className="app-quiet"
              onClick={async () => {
                if (asked.busy) return
                setAsked({ busy: true })
                try {
                  await keeper.keepMine()
                  setAsked({ busy: false })
                } catch (error) {
                  setAsked({ busy: false, error })
                }
              }}
            >
              كمّل على كتابتي هون
            </button>
            <button
              type="button"
              className="app-quiet"
              onClick={() => replace(() => keeper.takeStored())}
            >
              افتح النسخة الثانية
            </button>
          </div>
        ) : lock ? (
          <div data-refused>
            <LockNote lock={lock}>
              {left}
              {again}
            </LockNote>
          </div>
        ) : refusal ? (
          <div data-refused>
            <p>{refusal.message}</p>
            {!refusal.tooMuch && again}
          </div>
        ) : (
          fresh && <p>ورقة جديدة. حلّك السابق محفوظ.</p>
        )}
      </div>
      {!!asked.error && !stopOf(asked.error) && (
        <p role="alert" className="ex-notice">
          {apiErrorMessage(asked.error)}
        </p>
      )}
    </>
  )

  return (
    <>
      {keeper.previous.length > 0 && !asked.leaving && !keeper.conflict && (
        <PreviousSheets
          key={`old ${turn}`}
          sheets={keeper.previous}
          onOpen={(id) => replace(() => keeper.backTo(id))}
        />
      )}
      {asked.leaving ? (
        <>
          {picture}
          <section className="ex-board">
            <p role="status" className="ex-gone">
              جارٍ التحميل…
            </p>
          </section>
        </>
      ) : (
        <SolutionSheet
          key={turn}
          activityId={id}
          question={question}
          prefill={prefill}
          draft={draft}
          onChange={({ strokes, typed }) =>
            keeper.save({ started_from: start, strokes, typed })
          }
          // Too much on the sheet: it must stay open for something to go.
          saveState={refusal?.tooMuch && state === "failed" ? "idle" : state}
          picture={picture}
          notes={notes}
          hints={hints}
          compare={compare}
        />
      )}
      {swap(!!start)}
    </>
  )
}

/** «ورقتك السابقة»: every sheet put away, the last one first (D180). */
function PreviousSheets({
  sheets,
  onOpen,
}: {
  sheets: ArchivedSheet[]
  onOpen: (id: string) => void
}) {
  const [listed, setListed] = useState(false)
  const button = useRef<HTMLButtonElement>(null)
  const names = sheetNames(sheets)
  return (
    // biome-ignore lint/a11y/noStaticElementInteractions: Escape puts the list away.
    <div
      className="ex-old"
      onKeyDown={(event) => {
        if (event.key !== "Escape" || !listed) return
        event.preventDefault()
        event.stopPropagation()
        setListed(false)
        button.current?.focus()
      }}
    >
      <Tool
        ref={button}
        sign="sheets"
        name="ورقتك السابقة"
        aria-expanded={listed}
        onClick={() => setListed(!listed)}
      />
      {listed && (
        <div className="ex-old-list">
          <p className="app-t14 app-soft">
            اختر ورقة لتفتحها. الورقة المفتوحة الآن تبقى محفوظة مع أوراقك.
          </p>
          <ul aria-label="أوراقك السابقة">
            {sheets.map(({ id }, index) => (
              <li key={id}>
                <button
                  type="button"
                  onClick={() => onOpen(id)}
                  className="app-menu-line"
                >
                  ورقة {names[index]}
                </button>
              </li>
            ))}
          </ul>
        </div>
      )}
    </div>
  )
}

/** By day and time. Those of one minute are numbered too, the oldest first. */
function sheetNames(sheets: ArchivedSheet[]) {
  const times = sheets.map(({ saved_at }) => dayAndTime(saved_at))
  return times.map((time, index) => {
    const same = sheets
      .filter((_, other) => times[other] === time)
      .sort((a, b) => Date.parse(a.saved_at) - Date.parse(b.saved_at))
    return same.length > 1
      ? `${time} (${same.indexOf(sheets[index]) + 1})`
      : time
  })
}

const toLines = (steps: ReturnType<typeof writtenSteps>) =>
  steps.map(({ id, text, reason }) => ({ id, text, reason }))
