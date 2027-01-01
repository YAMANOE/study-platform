import {
  useEffect,
  useId,
  useLayoutEffect,
  useMemo,
  useRef,
  useState,
} from "react"

import {
  type Asked,
  LeafContext,
  type LeafProps,
  PanelContext,
  type Shared,
  useLeaf,
  WIDTH,
} from "@/components/book/leaf-context"
import { Flow, WholePage } from "@/components/book/leaf-flow"
import { Parts } from "@/components/book/leaf-parts"
import { usePageImage } from "@/components/book/page-image"
import { TooFast } from "@/components/book/too-fast"
import { PageMark } from "@/components/book/watermark"
import { imageWait, type PageLayout, type RunningExam } from "@/lib/api"
import {
  type Activity,
  activitiesOf,
  FIGURE_PARTS,
  type Reading,
} from "@/lib/library"
import { flatRows, WHOLE } from "@/lib/page-layout"
import { askForSolutions, revealed } from "@/lib/practice"
import { cn } from "@/lib/utils"

/** Under a phone's bar, and a little below the top of a window. */
const TOP = { bar: 64, small: 124, wide: 160 }

const EMPTY: PageLayout = { rows: [], parts: [], figures: [] }

/**
 * A real page of the book (D255) with the slim layer of D257: the picture cut
 * at its blank rows, and in the openings the two buttons of every example part
 * and question, and under a question its solution, blurred.
 */
export function Leaf(props: LeafProps) {
  const { reading, alt, small, larger, open, onOpen, onLarger } = props
  const { page } = reading
  const id = useId()
  const height = (WIDTH * page.height) / page.width
  const layout = page.layout ?? EMPTY
  const node = useRef<HTMLDivElement>(null)
  const held = useRef<{ id: string; top: number }>(undefined)
  const [asked, setAsked] = useState<Shared["asked"]>()
  const [exam, setExam] = useState<RunningExam>()
  const [aim, setAim] = useState<{ part: number }>()

  const { units, figures, groups } = useMemo(() => {
    const all = new Map(activitiesOf(reading).map((one) => [one.id, one]))
    const units = new Map(
      flatRows(layout.rows)
        .flatMap((row) => row.units)
        .flatMap((unit) => {
          const found = all.get(unit)
          return found ? [[unit, found] as const] : []
        }),
    )
    const figures = new Map(
      layout.figures.flatMap(({ id: figure }) => {
        const element = reading.get(figure)?.element
        if (!element) return []
        const name = [FIGURE_PARTS, element.title].filter(Boolean).join("، ")
        const box = element.bbox
        return [[figure, { id: figure, name, short: name, box } as Activity]]
      }),
    )
    return { units, figures, groups: groupsOf(reading, units) }
  }, [reading, layout])

  const hitOf = (unit: string) =>
    node.current?.querySelector<HTMLElement>(
      `[data-spot="${CSS.escape(unit)}"]`,
    )

  /** What was pressed stays under the finger, whatever opens or closes above. */
  const hold = (unit: string) => {
    const top = hitOf(unit)?.getBoundingClientRect().top
    held.current = top === undefined ? undefined : { id: unit, top }
  }
  const key = open.join()
  // biome-ignore lint/correctness/useExhaustiveDependencies: only when something opens or closes.
  useLayoutEffect(() => {
    const { current } = held
    held.current = undefined
    const top = current && hitOf(current.id)?.getBoundingClientRect().top
    if (current && top !== undefined && Math.abs(top - current.top) > 1)
      window.scrollBy({ top: top - current.top, behavior: "instant" })
  }, [key])

  const press = (unit: string) => {
    setAsked(undefined)
    hold(unit)
    onOpen(open.includes(unit) ? [] : [unit])
  }
  const show = async (ids: string[]) => {
    const running = await askForSolutions(ids)
    if (running) setExam(running)
    else revealed.add(ids)
  }
  const ask = (unit: string, what: Asked) => {
    hold(unit)
    setAsked({ id: unit, what })
    if (!open.includes(unit)) onOpen([unit])
    if (what === "solution") show([unit])
  }
  const shown = revealed.use()
  const showAll = (group: Activity[]) => {
    const ids = group.map((one) => one.id)
    setAsked(undefined)
    if (ids.every((one) => open.includes(one) && shown.has(one))) {
      const last = ids[ids.length - 1]
      hold(last)
      onOpen([])
      return
    }
    onOpen(ids)
    show(ids)
    requestAnimationFrame(() => {
      hitOf(ids[0])?.scrollIntoView({ block: "center", behavior: "instant" })
      hitOf(ids[0])?.focus({ preventScroll: true })
    })
  }

  const goTo = (part: number) => {
    setAim({ part })
    onLarger(true)
  }
  // The larger pieces are drawn first, and then the pressed one is brought up.
  useLayoutEffect(() => {
    if (!aim || !larger) return
    const target = node.current?.querySelector<HTMLElement>(
      `[data-part-of-page="${aim.part}"]`,
    )
    if (!target) return
    const top = target.getBoundingClientRect().top - TOP.bar
    window.scrollBy({ top, behavior: "instant" })
    const first =
      target.querySelector<HTMLElement>("[data-spot]") ??
      target.querySelector<HTMLElement>("[data-open]")
    first?.focus({ preventScroll: true })
    setAim(undefined)
  }, [aim, larger])

  // Opened by its address, or by coming back to it: it is brought into sight.
  const arrived = useRef(false)
  // biome-ignore lint/correctness/useExhaustiveDependencies: once, when the page is drawn.
  useLayoutEffect(() => {
    if (arrived.current) return
    arrived.current = true
    const target = open[0]
      ? hitOf(open[0])
      : node.current?.querySelector<HTMLElement>("[data-stay]")
    if (!target) return
    const { top, bottom } = target.getBoundingClientRect()
    const from = small ? TOP.small : TOP.wide
    if (open[0] ? top > from || top < 0 : bottom > window.innerHeight - 88)
      window.scrollBy({ top: top - from, behavior: "instant" })
  }, [])

  const shared: Shared = {
    ...props,
    id,
    height,
    layout,
    units,
    figures,
    groups,
    asked,
    exam,
    press,
    ask,
    showAll,
    goTo,
  }

  return (
    <LeafContext value={shared}>
      <PanelContext value={shared}>
        {/* biome-ignore lint/a11y/noStaticElementInteractions: Escape closes what is open; pressing the question again does the same. */}
        <div
          ref={node}
          data-leaf={small ? (larger ? "larger" : "whole") : "wide"}
          className={cn("bk-leaf", !small && "bk-wide")}
          onKeyDown={(event) => {
            if (event.key !== "Escape" || open.length === 0) return
            event.stopPropagation()
            const [first] = open
            hold(first)
            onOpen([])
            hitOf(first)?.focus({ preventScroll: true })
          }}
        >
          <Source alt={alt} />
          {!small ? (
            <Flow rows={layout.rows} side={WHOLE} from={0} to={1} />
          ) : larger ? (
            <Parts />
          ) : (
            <WholePage />
          )}
          {props.watermark && <PageMark code={props.watermark} />}
        </div>
      </PanelContext>
    </LeafContext>
  )
}

/** The branches of one question, when several of them have a solution (D18). */
function groupsOf(reading: Reading, units: Map<string, Activity>) {
  const byParent = new Map<string, Activity[]>()
  for (const unit of units.values()) {
    const element = reading.get(unit.id)?.element
    const letter = /^\p{L}$/u.test(unit.number ?? "")
    if (!element?.solution || !element.parent_id || !letter) continue
    const group = byParent.get(element.parent_id) ?? []
    byParent.set(element.parent_id, [...group, unit])
  }
  return new Map(
    [...byParent.values()]
      .filter((group) => group.length > 1)
      .map((group) => [group[group.length - 1].id, group]),
  )
}

/** The picture, once. Every slice and piece of the page is a view of it. */
function Source({ alt }: { alt: string }) {
  const { reading, id, height, small, larger, onImageFailed } = useLeaf()
  const { page } = reading
  const node = useRef<HTMLDivElement>(null)
  const [width, setWidth] = useState(0)
  useLayoutEffect(() => {
    const leaf = node.current?.parentElement
    if (!leaf) return
    const measure = () => setWidth(leaf.clientWidth)
    measure()
    const observer = new ResizeObserver(measure)
    observer.observe(leaf)
    return () => observer.disconnect()
  }, [])
  const across = small && larger ? Math.min(860, (width - 16) / 0.64) : width
  const src = usePageImage(page, across)
  const [attempt, setAttempt] = useState(0)
  const [failed, setFailed] = useState(false)
  const [refused, setRefused] = useState(false)
  const image = useRef<{ again?: boolean; timer?: number }>({})
  useEffect(() => {
    const { current } = image
    return () => clearTimeout(current.timer)
  }, [])

  const imageFailed = async () => {
    const { current } = image
    const wait = await imageWait(src)
    if (wait === undefined || (wait === 0 && current.again)) {
      setFailed(true)
      onImageFailed()
      return
    }
    current.again = true
    setRefused(wait > 0)
    clearTimeout(current.timer)
    current.timer = window.setTimeout(() => {
      setRefused(false)
      setAttempt((count) => count + 1)
    }, wait * 1000)
  }

  return (
    <div ref={node}>
      {refused && <TooFast />}
      {failed && (
        <div role="alert" className="grid justify-items-start gap-2 p-4">
          <p>لم تصل صورة الصفحة. تأكّد من اتصالك بالإنترنت.</p>
          <button
            type="button"
            onClick={() => {
              setFailed(false)
              setAttempt(attempt + 1)
            }}
            className="app-key"
          >
            حاول مرة ثانية
          </button>
        </div>
      )}
      {width > 0 && (
        <svg
          role="img"
          aria-label={alt}
          className="bk-source"
          width="1"
          height="1"
        >
          <defs>
            <image
              key={attempt}
              id={id}
              data-page-image
              href={src}
              width={WIDTH}
              height={height}
              preserveAspectRatio="none"
              onLoad={() => {
                image.current.again = false
              }}
              onError={imageFailed}
            />
          </defs>
        </svg>
      )}
    </div>
  )
}
