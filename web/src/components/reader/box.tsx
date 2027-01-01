import { useEffect, useLayoutEffect, useRef } from "react"

import { Icon } from "@/components/app/icon"
import { FigurePanel } from "@/components/book/figure-panel"
import { PanelContext, type PanelShared } from "@/components/book/leaf-context"
import { QuestionPanel } from "@/components/book/question-panel"
import {
  type Activity,
  FIGURE_PARTS,
  type Reading,
  spoken,
} from "@/lib/library"
import { revealed } from "@/lib/practice"
import type { Unit } from "@/lib/reader-page"

/** Under the line at the top, and over what is at the foot of a phone. */
const TOP = 48
const AIR = 8

/** What is open beside the page, which stays where it is (board J96). */
export function Box({
  open,
  figure,
  reading,
  shared,
  group,
  small,
  place,
  onAll,
  onPast,
  onClose,
}: {
  /** A question, or the branches of one. */
  open: Activity[]
  /** Or a figure, with the part of it that was chosen. */
  figure?: { id: string; spot: string }
  reading: Reading
  shared: PanelShared
  /** The branches with it that have a solution too (D18). */
  group?: Unit[]
  small: boolean
  /** Changes when the page moves under it. */
  place: string
  onAll: (group: Unit[]) => void
  onPast: () => void
  onClose: () => void
}) {
  const node = useRef<HTMLDivElement>(null)
  const title = useRef<HTMLHeadingElement>(null)
  const [first] = open
  const id = figure?.id ?? first?.id
  const shown = revealed.use()

  // biome-ignore lint/correctness/useExhaustiveDependencies: wherever it opens.
  useLayoutEffect(() => {
    title.current?.focus({ preventScroll: true })
  }, [id])

  // biome-ignore lint/correctness/useExhaustiveDependencies: when it, or the page under it, changes its size or place.
  useEffect(() => {
    const box = node.current
    if (!box || !id) return
    let timer = 0
    // Opened by its address, it waits for the page that it belongs to.
    const put = () => {
      clearTimeout(timer)
      if (!seat(box, id, small)) timer = window.setTimeout(put, 50)
    }
    put()
    const observer = new ResizeObserver(put)
    for (const one of box.children) observer.observe(one)
    window.addEventListener("resize", put)
    return () => {
      clearTimeout(timer)
      observer.disconnect()
      window.removeEventListener("resize", put)
    }
  }, [id, small, place, open.length])

  const name = figure
    ? [FIGURE_PARTS, reading.get(figure.id)?.element.title]
        .filter(Boolean)
        .join("، ")
    : open.length > 1
      ? (first?.name.split("، ")[0] ?? "")
      : (first?.name ?? "")
  const all = group?.every(({ id }) => open.some((one) => one.id === id))
  const branches =
    { 2: "الفرعين", 3: "الفروع الثلاثة" }[group?.length ?? 0] ?? "الفروع"
  const solved = open.length > 0 && open.every(({ id }) => shown.has(id))

  return (
    <div
      ref={node}
      role="dialog"
      aria-labelledby="reader-box"
      data-box={id}
      className="rd-box"
    >
      <div className="rd-box-in">
        <div className="rd-box-head">
          <h2 id="reader-box" ref={title} tabIndex={-1}>
            {spoken(name)}
          </h2>
          <button
            type="button"
            aria-label="إغلاق"
            onClick={onClose}
            className="app-square"
          >
            <Icon name="close" size={20} />
          </button>
        </div>
        <PanelContext value={shared}>
          {figure ? (
            <FigurePanel spot={figure.spot} figureId={figure.id} />
          ) : (
            open.map((unit) => (
              <QuestionPanel
                key={unit.id}
                unit={unit}
                named={open.length > 1}
              />
            ))
          )}
        </PanelContext>
        {!figure && !shared.exam && (solved || group) && (
          <div className="app-keys">
            {group && !all && (
              <button
                type="button"
                data-all
                onClick={() => onAll(group)}
                className="app-key"
              >
                إظهار حل {branches}
              </button>
            )}
            {solved && (
              <button type="button" onClick={onPast} className="app-quiet">
                كمّل الدرس
              </button>
            )}
          </div>
        )}
      </div>
    </div>
  )
}

/** The screen shows both the print it belongs to and the box. False while the print is not there. */
function seat(box: HTMLElement, id: string, small: boolean) {
  const stage = box.offsetParent
  const own = `="${CSS.escape(id)}"`
  const page = [...document.querySelectorAll<HTMLElement>("[data-shown]")]
  const find = (query: string) => {
    for (const one of page) {
      const found = [...one.querySelectorAll<HTMLElement>(query)]
      const boxes = found
        .map((each) => each.getBoundingClientRect())
        .filter(({ width }) => width > 0)
      if (boxes.length > 0) return boxes
    }
    return []
  }
  const around = [
    ...find(`[data-zone${own}]`),
    ...find(`[data-rest${own}] > button, [data-spot${own}]`),
  ]
  if (!stage || around.length === 0) return false
  const from = stage.getBoundingClientRect()
  const left = Math.min(...around.map((one) => one.left))
  const top = Math.min(...around.map((one) => one.top))
  const bottom = Math.max(...around.map((one) => one.bottom))

  box.style.maxHeight = ""
  const width = box.offsetWidth
  const tall = box.scrollHeight
  const foot = document.querySelector(".rd-foot")?.getBoundingClientRect()
  const upper = TOP + AIR
  const lower = (small && foot ? foot.top : window.innerHeight) - AIR
  let x = 12
  let y = bottom + AIR
  let most = 0
  const fits = (at: number) => at >= upper && at + tall <= lower
  if (small) {
    const below = lower - bottom - AIR
    const above = top - AIR - upper
    if (tall <= below || below >= above) {
      if (tall > below) most = Math.max(200, below)
      if (most > below) y = lower - most
    } else {
      most = tall > above ? above : 0
      y = top - AIR - Math.min(tall, above)
    }
  } else {
    const wide = window.innerWidth
    const under = Math.max(12, Math.min(wide - width - 12, left - 4))
    // The key of the assistant stands at the left of the foot.
    const mark = (at: number) => (at < 84 ? 84 : 0)
    const leaf =
      page.find((one) =>
        one.querySelector(`[data-zone${own}], [data-spot${own}]`),
      ) ?? page[0]
    /** Beside one large page there can be room for it. */
    const free = leaf.getBoundingClientRect().left - width - 16
    if (page.length === 1 && free >= 8) {
      x = free
      y = Math.max(upper, Math.min(lower - mark(x) - tall, top - 12))
    } else if (fits(bottom + AIR) && bottom + AIR + tall <= lower - mark(under))
      x = under
    else if (fits(top - AIR - tall)) {
      x = under
      y = top - AIR - tall
    } else {
      // Over the page beside it, so that its own stays in sight.
      const edge = leaf.getBoundingClientRect()
      const facing =
        edge.left > from.width * 0.4 ? edge.left - width - 12 : edge.right + 12
      x = page.length > 1 ? facing : under
      y = Math.max(upper, Math.min(lower - mark(x) - tall, top - 12))
    }
    const room = lower - upper - mark(x)
    if (tall > room) {
      most = room
      y = upper
    }
  }
  box.style.maxHeight = most ? `${most}px` : ""
  box.style.left = small ? "" : `${x - from.left}px`
  box.style.top = `${y - from.top}px`
  box.dataset.placed = ""
  return true
}
