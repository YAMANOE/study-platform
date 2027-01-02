import { createContext, useContext } from "react"

import type { Box, PageLayout, RunningExam } from "@/lib/api"
import type { Activity, Reading } from "@/lib/library"

/** What the key that opened a question asked for. */
export type Asked = "hint" | "solution"

export type LeafProps = {
  reading: Reading
  alt: string
  small: boolean
  /** On a phone: its pieces larger, one under the other, and not the whole page. */
  larger: boolean
  watermark?: string | null
  /** What is open in its place. Several are the branches of one question. */
  open: string[]
  /** Where the student stopped last time, until they press something. */
  stay?: string
  /** Questions with work of the student's on them, said over their hints. */
  tried?: ReadonlySet<string>
  onOpen: (ids: string[]) => void
  onLarger: (larger: boolean) => void
  onVideo: (id: string) => void
  onSheet: (id: string) => void
  /** The page may have been closed to the student since it was read. */
  onImageFailed: () => void
}

export type Shared = LeafProps & {
  /** Of the picture, which every slice is a view of. */
  id: string
  height: number
  layout: PageLayout
  units: Map<string, Activity>
  figures: Map<string, Activity>
  asked?: { id: string; what: Asked }
  exam?: RunningExam
  /** The branches with one key for all of them, by the last one. */
  groups: Map<string, Activity[]>
  press: (id: string) => void
  ask: (id: string, what: Asked) => void
  showAll: (group: Activity[]) => void
  goTo: (part: number) => void
}

export const LeafContext = createContext<Shared | null>(null)
export const useLeaf = () => useContext(LeafContext) as Shared

/** What opens for a question or a figure, on the page or in a box beside it. */
export type PanelShared = Pick<
  Shared,
  "reading" | "asked" | "exam" | "ask" | "tried" | "onOpen"
>
export const PanelContext = createContext<PanelShared | null>(null)
export const usePanel = () => useContext(PanelContext) as PanelShared

/** The page's width in the units its slices are drawn in. */
export const WIDTH = 1000

/** A part of the picture, `box` in fractions of the page. */
export function View({
  box: [left, top, right, bottom],
  className = "bk-slice",
  style,
  stretched = false,
}: {
  box: Box
  className?: string
  style?: React.CSSProperties
  /** One row of it, as tall as there is room. */
  stretched?: boolean
}) {
  const { id, height } = useLeaf()
  const rows = stretched ? 0.6 : (bottom - top) * height
  const view = [left * WIDTH, top * height, (right - left) * WIDTH, rows]
  return (
    <svg
      aria-hidden="true"
      viewBox={view.map((one) => +one.toFixed(2)).join(" ")}
      // A thin slice is a fraction of a pixel off its shape: it fills its place
      // all the same, or the side of a frame would jump there.
      preserveAspectRatio="none"
      className={className}
      style={style}
    >
      <use href={`#${id}`} />
    </svg>
  )
}
