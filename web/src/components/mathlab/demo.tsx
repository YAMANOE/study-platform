import { useEffect, useMemo, useState } from "react"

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
 * `demo-save` sets the save state, `demo-draft` in the session is restored.
 */
export default function MathLabDemo() {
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

  return (
    <div className="flex h-dvh flex-col bg-surface text-ink">
      <h1 className="border-b border-border px-4 py-2.5 text-section">
        MathLab · مثال مصنوع
      </h1>
      <div data-scroller className="min-h-0 flex-1 overflow-y-auto">
        <SolutionSheet
          activityId="DEMO/p001/ex1"
          question="أوجد مشتقة الاقتران $f(x)=(5x-2)^3$ عند $x=1$."
          prefill={location.search.includes("prefill") ? PREFILL : []}
          draft={draft}
          onChange={(next) => setCalls((before) => [...before, next])}
          saveState={saveState}
        />
      </div>
      <output hidden data-calls={calls.length}>
        {JSON.stringify(calls.at(-1) ?? null)}
      </output>
    </div>
  )
}
