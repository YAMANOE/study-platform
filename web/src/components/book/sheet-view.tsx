import { useQuery } from "@tanstack/react-query"
import { useEffect, useMemo, useState, useSyncExternalStore } from "react"

import { Failed, type FromVideo, Loading } from "@/components/book/full-screen"
import { PrintedRegion } from "@/components/book/page-image"
import { SolutionSheet } from "@/components/mathlab"
import { Button } from "@/components/ui/button"
import type { Reading } from "@/lib/library"
import {
  linesAt,
  type OpenSheet,
  openSheet,
  questionOf,
  writtenSteps,
} from "@/lib/practice"
import { apiErrorMessage } from "@/lib/validation"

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
      const opened = await openSheet(id)
      if (from && !from.start) await opened.keeper.startClean()
      return opened
    },
    // Asked for at every opening, never from memory.
    gcTime: 0,
    staleTime: Number.POSITIVE_INFINITY,
    structuralSharing: false,
  })
  if (error)
    return (
      <Failed title="لم تُفتح الورقة" error={error} onRetry={() => refetch()} />
    )
  if (!data) return <Loading />
  const question = from
    ? questionOf(from.explanation)
    : reading.questionText(pageId)
  return (
    <>
      <Figures id={pageId} reading={reading} />
      <OpenedSheet
        opened={data}
        id={id}
        question={question || reading.questionText(pageId)}
        from={from}
      />
    </>
  )
}

function OpenedSheet({
  opened: { keeper, explanation },
  id,
  question,
  from,
}: {
  opened: OpenSheet
  id: string
  question: string
  from?: FromVideo
}) {
  const { outbox } = keeper
  const state = useSyncExternalStore(outbox.watch, () => outbox.state)
  // Another sheet took this one's place on the screen.
  const [turn, setTurn] = useState(0)
  const [asked, setAsked] = useState<{ busy: boolean; error?: unknown }>({
    busy: false,
  })

  // What the sheet goes on from: the pause just made, or the one it began at.
  const start =
    turn === 0 && from ? from.start : (keeper.work?.started_from ?? null)
  // biome-ignore lint/correctness/useExhaustiveDependencies: the lines are fixed until another sheet takes its place.
  const prefill = useMemo(() => {
    if (turn === 0 && from)
      return from.start
        ? toLines(
            writtenSteps(from.explanation.steps ?? [], from.start.position_ms),
          )
        : []
    return toLines(linesAt(explanation ?? from?.explanation ?? null, start))
  }, [turn])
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
      if (outbox.pending) event.preventDefault()
    }
    window.addEventListener("beforeunload", warn)
    return () => window.removeEventListener("beforeunload", warn)
  }, [outbox])

  const replace = async (change: () => void | Promise<void>) => {
    if (asked.busy) return
    setAsked({ busy: true })
    try {
      await change()
      setTurn((value) => value + 1)
      setAsked({ busy: false })
    } catch (error) {
      setAsked({ busy: false, error })
    }
  }

  return (
    <>
      <div
        role="status"
        className="mx-auto w-full max-w-160 flex-none px-4 text-body empty:hidden"
      >
        {keeper.conflict ? (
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
        ) : keeper.previous ? (
          <p className="flex flex-wrap items-center gap-x-3">
            ورقة جديدة. حلّك السابق محفوظ.
            <Button
              variant="quiet"
              onClick={() => replace(() => keeper.backToPrevious())}
            >
              ارجع لحلّي السابق
            </Button>
          </p>
        ) : null}
        {!!asked.error && <p role="alert">{apiErrorMessage(asked.error)}</p>}
      </div>
      <div data-sheet className="min-h-0 flex-1 overflow-y-auto">
        <SolutionSheet
          key={turn}
          activityId={id}
          question={question}
          prefill={prefill}
          draft={draft}
          onChange={({ strokes, typed }) =>
            keeper.save({ started_from: start, strokes, typed })
          }
          saveState={state}
        />
      </div>
    </>
  )
}

const toLines = (steps: ReturnType<typeof writtenSteps>) =>
  steps.map(({ id, text, reason }) => ({ id, text, reason }))

/** D180: the drawings of the question come with it. */
function Figures({ id, reading }: { id: string; reading: Reading }) {
  const figures = reading.figures(id)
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
