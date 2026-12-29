import { useQuery } from "@tanstack/react-query"
import type * as React from "react"
import { useEffect, useMemo, useState, useSyncExternalStore } from "react"
import { flushSync } from "react-dom"

import { Failed, type FromVideo, Loading } from "@/components/book/full-screen"
import { Hints } from "@/components/book/hints"
import { PrintedRegion } from "@/components/book/page-image"
import { LockNote } from "@/components/locked"
import { SolutionSheet } from "@/components/mathlab"
import { StudyNote } from "@/components/study-device"
import { Button } from "@/components/ui/button"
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
  reading,
  from,
}: {
  /** Where the activity starts: its sheet is kept under it. */
  id: string
  /** The activity as it stands on the open page. */
  pageId: string
  reading: Reading
  from?: FromVideo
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
  return (
    <>
      <Figures id={pageId} reading={reading} />
      <OpenedSheet
        {...data}
        id={id}
        question={question || reading.questionText(pageId)}
        from={from}
        hints={
          placed &&
          !reading.isExample(pageId) && (
            <Hints
              id={pageId}
              original={
                <PrintedRegion page={placed.page} box={placed.element.bbox} />
              }
            />
          )
        }
      />
    </>
  )
}

function OpenedSheet({
  keeper,
  clean,
  id,
  question,
  from,
  hints,
}: {
  keeper: SheetKeeper
  /** The student asked for a clean sheet, and this is it. */
  clean: boolean
  id: string
  question: string
  from?: FromVideo
  /** Here too, because this is where the student is trying (D93). */
  hints: React.ReactNode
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

  return (
    <>
      <div
        role="status"
        className="mx-auto w-full max-w-160 flex-none px-4 text-body empty:hidden"
      >
        {stop ? (
          <div className="my-2">
            <StudyNote stop={stop}>
              {keeper.pending && (
                <p className="text-body">
                  كل اللي كتبته باقي هون على الورقة، بس آخر تعديل ما انحفظ.
                </p>
              )}
            </StudyNote>
          </div>
        ) : keeper.conflict ? (
          <div
            data-conflict
            className="my-2 flex flex-col gap-1 rounded-task bg-warning-tint p-3.5"
          >
            <p>
              في نسخة أحدث من هذه الورقة محفوظة من مكان ثانٍ. كتابتك هون باقية
              وما انمسح منها شي، وحفظها متوقف لحد ما تختار.
            </p>
            <div className="flex flex-wrap gap-x-5">
              <Button
                variant="quiet"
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
              </Button>
              <Button
                variant="quiet"
                onClick={() => replace(() => keeper.takeStored())}
              >
                افتح النسخة الثانية
              </Button>
            </div>
          </div>
        ) : lock ? (
          <div data-refused className="my-2">
            <LockNote lock={lock}>
              <p className="text-body">
                كل اللي كتبته باقي هون على الورقة، بس آخر تعديل ما انحفظ.
              </p>
              <Button
                variant="quiet"
                disabled={state === "saving"}
                onClick={() => outbox.retry()}
              >
                حاول مرة ثانية
              </Button>
            </LockNote>
          </div>
        ) : refusal ? (
          <div
            data-refused
            className="my-2 flex flex-col gap-1 rounded-task bg-warning-tint p-3.5"
          >
            <p>{refusal.message}</p>
            {!refusal.tooMuch && (
              <Button
                variant="quiet"
                disabled={state === "saving"}
                onClick={() => outbox.retry()}
              >
                حاول مرة ثانية
              </Button>
            )}
          </div>
        ) : keeper.previous.length > 0 && !asked.leaving ? (
          <PreviousSheets
            key={turn}
            fresh={!draft}
            sheets={keeper.previous}
            onOpen={(id) => replace(() => keeper.backTo(id))}
          />
        ) : null}
        {!!asked.error && !stopOf(asked.error) && (
          <p role="alert">{apiErrorMessage(asked.error)}</p>
        )}
      </div>
      <div data-sheet className="min-h-0 flex-1 overflow-y-auto">
        {/* They scroll away with the question, and leave the paper its room. */}
        <div className="mx-auto w-full max-w-160 px-4 pt-2 empty:hidden">
          {hints}
        </div>
        {asked.leaving ? (
          <Loading />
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
          />
        )}
      </div>
    </>
  )
}

/** The last sheet put away in one tap, and all of them when there are more. */
function PreviousSheets({
  fresh,
  sheets,
  onOpen,
}: {
  /** The sheet on the screen is a clean one. */
  fresh: boolean
  sheets: ArchivedSheet[]
  onOpen: (id: string) => void
}) {
  const [listed, setListed] = useState(false)
  const names = sheetNames(sheets)
  return (
    <>
      <div className="flex flex-wrap items-center gap-x-3">
        <p>{fresh && "ورقة جديدة. "}حلّك السابق محفوظ.</p>
        <Button variant="quiet" onClick={() => onOpen(sheets[0].id)}>
          ارجع لحلّي السابق
        </Button>
        {sheets.length > 1 && (
          <Button
            variant="quiet"
            aria-expanded={listed}
            onClick={() => setListed(!listed)}
          >
            كل أوراقي السابقة
          </Button>
        )}
      </div>
      {listed && (
        <div className="pb-2">
          <p className="text-meta text-ink-secondary">
            اختر ورقة لتفتحها. الورقة المفتوحة الآن تبقى محفوظة مع أوراقك.
          </p>
          <ul
            aria-label="كل أوراقي السابقة"
            className="mt-1 flex max-h-[30dvh] flex-col gap-2 overflow-y-auto"
          >
            {sheets.map(({ id }, index) => (
              <li key={id}>
                <button
                  type="button"
                  onClick={() => onOpen(id)}
                  className="min-h-11 w-full rounded-task bg-brand-tint px-3.5 text-start text-body text-brand-link active:text-brand-pressed"
                >
                  ورقة {names[index]}
                </button>
              </li>
            ))}
          </ul>
        </div>
      )}
    </>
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

/** D180: the drawings of the question come with it. */
function Figures({ id, reading }: { id: string; reading: Reading }) {
  const figures = [
    ...reading.tables(id),
    ...reading.figures(id),
    // An option can be a drawing, and its letter is beside it on the page.
    ...reading
      .childrenOf(id, "option")
      .flatMap(({ element }) => reading.shownWith(element.id)),
  ]
  if (figures.length === 0) return null
  return (
    <div
      data-figures
      className="flex max-h-[30dvh] flex-none justify-center gap-2 overflow-auto border-b border-border p-2"
    >
      {figures.map(({ element, page }) => (
        <div key={element.id} className="w-60 flex-none">
          <PrintedRegion page={page} box={element.bbox} />
        </div>
      ))}
    </div>
  )
}
