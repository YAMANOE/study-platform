import { useEffect, useMemo, useState } from "react"

import "@/styles/exams.css"
import "@/styles/explain.css"
import "@/styles/film.css"
import { ApiError, type Correction } from "@/lib/api"
import { useInside } from "@/lib/look"
import { type SheetDraft, SolutionSheet, type SolutionSheetProps } from "."

const PREFILL = [
  { id: "s1", text: "$f(x)=(5x-2)^3$", reason: "الاقتران المعطى" },
  { id: "s2", text: "نفرض $u=5x-2$", reason: null },
  {
    id: "s3",
    text: "$f'(x)=3(5x-2)^2\\cdot\\frac{d}{dx}(5x-2)$",
    reason: "قاعدة القوة مع مشتقة الداخل",
  },
]

/**
 * The sheet on its own, for tests: `?prefill` shows a board, the event
 * `demo-save` sets the save state, `demo-draft` in the session is restored, and
 * `demo-result` there is what a correction answers.
 */
export default function MathLabDemo() {
  useInside()
  const [saveState, setSaveState] =
    useState<SolutionSheetProps["saveState"]>("idle")
  const [calls, setCalls] = useState<SheetDraft[]>([])
  const draft = useMemo<SheetDraft | null>(
    () => JSON.parse(sessionStorage.getItem("demo-draft") ?? "null"),
    [],
  )
  useEffect(() => {
    const set = (event: Event) => setSaveState((event as CustomEvent).detail)
    window.addEventListener("demo-save", set)
    return () => window.removeEventListener("demo-save", set)
  }, [])
  const prefill = location.search.includes("prefill") ? PREFILL : []

  return (
    <main className="app-root ex-full">
      <SolutionSheet
        activityId="DEMO/p001/ex1"
        kind="مثال 1"
        place="مثال مصنوع"
        backName="ارجع إلى صفحة 1"
        onClose={() => {}}
        question={"أجد مشتقة الاقتران الآتي عند $x=1$:\n$f(x)=(5x-2)^3$"}
        prefill={prefill}
        stopped={prefill.length ? { step: 3, of: 4 } : undefined}
        onVideo={() => {}}
        draft={draft}
        onChange={(next) => setCalls((before) => [...before, next])}
        saveState={saveState}
        onCorrect={async () => {
          const kept = sessionStorage.getItem("demo-result")
          await new Promise((done) => setTimeout(done, 300))
          if (!kept) throw new ApiError(503, "correction_unavailable")
          return JSON.parse(kept) as Correction
        }}
        compare={{
          name: "قارن بحلّ المنصة",
          solution: {
            source: "platform",
            steps: [
              { index: 1, text: "$u=5x-2$", reason: "الداخل" },
              { index: 2, text: "$f'(x)=3u^2\\times 5$", reason: "السلسلة" },
              { index: 3, text: "$f'(1)=135$", reason: null },
            ],
          },
        }}
      />
      <output hidden data-calls={calls.length}>
        {JSON.stringify(calls.at(-1) ?? null)}
      </output>
    </main>
  )
}
