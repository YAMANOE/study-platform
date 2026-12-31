import { useEffect, useState } from "react"

import { TitleRow } from "@/components/app/frame"
import { DRAWN, Drawn } from "@/components/subjects/drawn"
import "@/components/subjects/subjects.css"

/** The name of the screen, a word beside it, and one tool at the other end. */
export function Title({
  back,
  note,
  tool,
  children,
}: {
  back?: React.ReactNode
  note?: React.ReactNode
  tool?: React.ReactNode
  children: React.ReactNode
}) {
  return (
    <div className="sj-title">
      <TitleRow back={back}>{children}</TitleRow>
      {note && <p className="sj-note">{note}</p>}
      {tool}
    </div>
  )
}

const TOLD_MS = 3200

/** The search is not built yet (D137), so its key says so and opens nothing. */
export function Search({ children }: { children: string }) {
  const [told, setTold] = useState(false)
  useEffect(() => {
    if (!told) return
    const timer = setTimeout(() => setTold(false), TOLD_MS)
    return () => clearTimeout(timer)
  }, [told])
  return (
    <>
      <button type="button" onClick={() => setTold(true)} className="sj-find">
        <Drawn d={DRAWN.search} size={24} />
        <span>{children}</span>
      </button>
      <p role="status" className="app-tell">
        {told && "البحث غير جاهز بعد."}
      </p>
    </>
  )
}
