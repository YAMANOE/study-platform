import type { ReactNode, RefObject } from "react"

import {
  PAGE_CAPTION,
  PageQuestion,
  PageTop,
  Tangent,
} from "@/components/entry/book-page"
import { useLean } from "@/components/entry/motion"

/** The page beside the first two steps. It wakes up as the fields fill. */
export function WaitingPage({
  area,
  name,
  fill,
}: {
  /** The mouse leans the page while it is over this. */
  area: RefObject<HTMLElement | null>
  name: ReactNode
  fill?: number
}) {
  const tilt = useLean(area, 3.5, 2.5)
  return (
    <aside className="wt" aria-hidden="true">
      <div className="dawn" />
      <p className="line">أول سؤال بانتظارك.</p>
      <div className="eyeg">
        <div className="tilt" ref={tilt}>
          <div className="bob">
            <div className="sheet s-m">
              <PageTop head="band" title="t" name={name} />
              <Tangent />
              <PageQuestion fill={fill} />
              <div className="lines" />
              <p className="cap">{PAGE_CAPTION}</p>
              <div className="night" />
            </div>
          </div>
        </div>
      </div>
    </aside>
  )
}
