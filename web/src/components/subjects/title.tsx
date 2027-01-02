import { useEffect, useState } from "react"

import { DRAWN, Drawn } from "@/components/subjects/drawn"
import { cn } from "@/lib/utils"
import "@/components/subjects/subjects.css"

/**
 * A screen with no card between the panel and what it is about (D271): its top
 * line, then the content from the edge of the panel to the other edge.
 */
export function Solo({
  top,
  assistant = true,
  children,
}: {
  top: React.ReactNode
  /** Its round key has a strip of its own beside the content. */
  assistant?: boolean
  children: React.ReactNode
}) {
  return (
    <div className={cn("sj-solo", assistant && "sj-beside-key")}>
      {top}
      <main>{children}</main>
    </div>
  )
}

/**
 * The top line: the name of the screen, one quiet line of facts under it, and
 * its keys at the other end. On a phone they stand one under the other.
 */
export function Title({
  back,
  facts,
  corner,
  tool,
  children,
}: {
  back?: React.ReactNode
  /** Two lines on a phone. */
  facts?: [React.ReactNode, React.ReactNode]
  /** On a phone: one small key that stays beside the name. */
  corner?: React.ReactNode
  tool?: React.ReactNode
  children: React.ReactNode
}) {
  return (
    <div className="app-title sj-top">
      {back}
      <h1 tabIndex={-1}>{children}</h1>
      {corner && <div className="sj-corner">{corner}</div>}
      {facts && (
        <p className="sj-facts">
          <span>{facts[0]}</span>
          <span className="sj-between"> · </span>
          <span>{facts[1]}</span>
        </p>
      )}
      {tool && <div className="sj-tool">{tool}</div>}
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
      <button
        type="button"
        onClick={() => setTold(true)}
        className="app-quiet sj-find"
      >
        <Drawn d={DRAWN.search} />
        <span>{children}</span>
      </button>
      <p role="status" className="app-tell">
        {told && "البحث غير جاهز بعد."}
      </p>
    </>
  )
}
