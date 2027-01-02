import { useQuery } from "@tanstack/react-query"
import type * as React from "react"
import { useEffect, useMemo, useState, useSyncExternalStore } from "react"
import { flushSync } from "react-dom"

import {
  Failed,
  type FromVideo,
  type Head,
  Loading,
} from "@/components/book/full-screen"
import { Hints } from "@/components/book/hints"
import { PrintedRegion } from "@/components/book/page-image"
import { PrintedTable } from "@/components/book/printed-table"
import { CutOut } from "@/components/explain/cut-out"
import { LockNote } from "@/components/locked"
import { SolutionSheet, type SolutionSheetProps } from "@/components/mathlab"
import { StudyNote } from "@/components/study-device"
import { ApiError, type ArchivedSheet, correctSheet, getHints } from "@/lib/api"
import { booksQuery, type Reading } from "@/lib/library"
import { stopOf, studyStop } from "@/lib/notices"
import { lockOf } from "@/lib/plan"
import {
  askForSolutions,
  linesAt,
  openSheet,
  questionOf,
  revealed,
  type SheetKeeper,
  type writtenSteps,
} from "@/lib/practice"
import { dayAndTime } from "@/lib/utils"
import { apiErrorMessage, refusedSheet } from "@/lib/validation"
// By their files: the tests put a double in the place of the board alone.
import { SheetName } from "../mathlab/name"
import { canTypeset } from "../mathlab/question"

/** The name over an empty place, while the sheet is on its way or did not come. */
export function SheetFrame({
  head,
  children,
}: {
  head: Head
  children: React.ReactNode
}) {
  return (
    <div className="ml-page">
      <header className="ml-top">
        <SheetName {...head} />
      </header>
      {children}
    </div>
  )
}

/** Books whose questions may hold a verse or a hadith: shown as printed (D258). */
const AS_PRINTED = /الإسلامية|العربية/

/** MathLab on the whole screen, with the student's own saved work in it. */
export function SheetView({
  id,
  pageId,
  name,
  reading,
  from,
  head,
  watermark,
  assistant,
  onVideo,
}: {
  /** Where the activity starts: its sheet is kept under it. */
  id: string
  /** The activity as it stands on the open page. */
  pageId: string
  name: string
  reading: Reading
  from?: FromVideo
  head: Head
  watermark?: React.ReactNode
  assistant: boolean
  /** The way to the explanation, and back to where he stopped it. */
  onVideo: () => void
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
  const { data: books } = useQuery(booksQuery)
  const example = reading.isExample(pageId)
  const { data: prepared } = useQuery({
    queryKey: ["hints", pageId],
    queryFn: () => getHints(pageId),
    enabled: !example,
  })
  if (error)
    return (
      <SheetFrame head={head}>
        <Failed
          title="لم تُفتح الورقة"
          locked="هذه الورقة مقفلة"
          error={error}
          onRetry={() => refetch()}
        />
      </SheetFrame>
    )
  if (!data)
    return (
      <SheetFrame head={head}>
        <Loading />
      </SheetFrame>
    )
  const placed = reading.get(pageId)
  const printed = example && reading.hasSteps(pageId)
  const solution = placed?.element.solution ?? undefined
  const question =
    (from && questionOf(from.explanation)) || reading.questionText(pageId)

  // Set in type where that can be trusted, and cut from its page where not:
  // another subject's sacred text, a reading nobody settled, drawn choices.
  const title = books?.find((one) => one.id === reading.page.book_id)?.title
  const doubtful = [
    ...reading.statement(pageId),
    ...reading.questions(pageId),
  ].some(({ element }) => element.unresolved)
  const drawnChoices = reading
    .childrenOf(pageId, "option")
    .some(({ element }) => reading.shownWith(element.id).length > 0)
  const cut =
    AS_PRINTED.test(title ?? "") ||
    doubtful ||
    drawnChoices ||
    !canTypeset(question)
  const drawn = [...reading.tables(pageId), ...reading.figures(pageId)]

  return (
    <OpenedSheet
      {...data}
      id={id}
      head={head}
      watermark={watermark}
      assistant={assistant}
      onVideo={onVideo}
      picture={
        cut ? <CutOut id={pageId} name={name} reading={reading} /> : undefined
      }
      drawings={
        !cut && drawn.length > 0 ? (
          <div className="ml-drawings">
            {drawn.map((one) =>
              one.element.type === "table" ? (
                <PrintedTable key={one.element.id} placed={one} />
              ) : (
                <PrintedRegion
                  key={one.element.id}
                  page={one.page}
                  box={one.element.bbox}
                />
              ),
            )}
          </div>
        ) : undefined
      }
      compare={
        printed
          ? { name: "قارن بحل الكتاب", onPress: head.onClose }
          : solution && {
              name:
                solution.source === "teacher_guide"
                  ? "قارن بجواب دليل المعلّم"
                  : "قارن بحلّ المنصة",
              solution,
              // As under the question: the server is told, and may refuse.
              ask: async () => {
                const exam = await askForSolutions([pageId])
                if (!exam) revealed.add([pageId])
                return exam?.message
              },
            }
      }
      question={question}
      from={from}
      hints={
        // No key that would lead to nothing. What did not come says so itself.
        placed &&
        !example &&
        prepared?.prepared !== 0 && (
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
  from,
  head,
  onVideo,
  ...shown
}: {
  keeper: SheetKeeper
  /** The student asked for a clean sheet, and this is it. */
  clean: boolean
  id: string
  from?: FromVideo
  head: Head
  onVideo: () => void
} & Pick<
  SolutionSheetProps,
  | "question"
  | "picture"
  | "drawings"
  | "hints"
  | "compare"
  | "watermark"
  | "assistant"
>) {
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
          fresh && <p className="ml-fresh">ورقة جديدة. حلّك السابق محفوظ.</p>
        )}
      </div>
      {!!asked.error && !stopOf(asked.error) && (
        <p role="alert" className="ex-notice">
          {apiErrorMessage(asked.error)}
        </p>
      )}
    </>
  )

  const steps = (from?.explanation ?? keeper.explanation)?.steps
  if (asked.leaving)
    return (
      <SheetFrame head={head}>
        <Loading />
      </SheetFrame>
    )
  return (
    <SolutionSheet
      key={turn}
      {...shown}
      activityId={id}
      kind={head.kind}
      place={head.place}
      backName={head.backName}
      onClose={head.onClose}
      prefill={prefill}
      stopped={
        start && steps?.length
          ? { step: start.step_index, of: steps.length }
          : undefined
      }
      onVideo={onVideo}
      draft={draft}
      onChange={({ strokes, typed }) =>
        keeper.save({ started_from: start, strokes, typed })
      }
      // Too much on the sheet: it must stay open for something to go.
      saveState={refusal?.tooMuch && state === "failed" ? "idle" : state}
      notes={notes}
      previous={keeper.conflict ? [] : sheetNames(keeper.previous)}
      onPrevious={(id) => replace(() => keeper.backTo(id))}
      onCorrect={async (signal) => {
        // What is corrected is what the server has, so it has all of it first.
        await outbox.settled()
        if (keeper.pending) throw outbox.error ?? new ApiError(0)
        return correctSheet(id, keeper.revision, signal)
      }}
    />
  )
}

/** By day and time. Those of one minute are numbered too, the oldest first. */
function sheetNames(sheets: ArchivedSheet[]) {
  const times = sheets.map(({ saved_at }) => dayAndTime(saved_at))
  return times.map((time, index) => {
    const same = sheets
      .filter((_, other) => times[other] === time)
      .sort((a, b) => Date.parse(a.saved_at) - Date.parse(b.saved_at))
    const nth = same.length > 1 ? ` (${same.indexOf(sheets[index]) + 1})` : ""
    return { id: sheets[index].id, name: `${time}${nth}` }
  })
}

const toLines = (steps: ReturnType<typeof writtenSteps>) =>
  steps.map(({ id, text, reason }) => ({ id, text, reason }))
