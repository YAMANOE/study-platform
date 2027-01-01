import {
  useCallback,
  useEffect,
  useImperativeHandle,
  useLayoutEffect,
  useRef,
  useState,
} from "react"
import { flushSync } from "react-dom"

import {
  css,
  cutSize,
  fold,
  type Point,
  reach,
  type Sheet,
} from "@/components/reader/fold"
import { paper } from "@/components/reader/sound"

/** Which pages lie open: the right one of two, and the one the student is on. */
export type View = { right: number; page: number }

/** In an Arabic book the even page is at the right. */
export const rightOf = (page: number) => page - (page % 2)

export type Turner = {
  /** 1 is forward. False where the book ends, or is not prepared further. */
  step: (way: 1 | -1) => boolean
  next: (way: 1 | -1) => View | undefined
  view: View
}

const calm = () => matchMedia("(prefers-reduced-motion: reduce)").matches

const toTop = () => window.scrollTo({ top: 0, behavior: "instant" })

/** A turn by itself. One let go by the hand takes what is left of 560. */
const TURN_MS = 720
const FALL_MS = 560
/** A page that is still on its way is waited for so long, and no longer. */
const WAIT_MS = 500

type Turn = Sheet & {
  to: View
  /** Pulled to the left: the book goes back. */
  way: 1 | -1
  /** One page alone goes back by laying the page before down again. */
  laid: boolean
  /** One page alone, and not a pair. */
  single: boolean
  held: Point
  parts: HTMLElement[]
  lift: HTMLElement
  back: HTMLElement
  frame: number
  /** Let go: where it ends. */
  over?: boolean
  grip?: Point
}

/**
 * The open book, and the sheet in the student's hand (board J96, D267). Every
 * way to another page turns the same sheet: the hand, the keys at the side, the
 * keyboard, the number and the drawer. The pages around this one are drawn
 * already, beneath it, so a turn only moves them.
 */
export function Spread({
  ref,
  page,
  two,
  width,
  height,
  count,
  prepared,
  drag,
  wish,
  className,
  children,
  spine,
  onTurn,
  onView,
  onPull,
  onPress,
}: {
  ref: React.Ref<Turner>
  /** The one in the address. When it changes, the book turns to it. */
  page: number
  two: boolean
  /** Of one page. */
  width: number
  /** Until the pages have theirs. */
  height: number
  count: number
  prepared: (page: number) => boolean
  drag: boolean
  /** The right page for the next turn, where two parts of one thing should face each other. */
  wish: React.RefObject<View | undefined>
  className?: string
  children: (
    page: number,
    shown: boolean,
    onReady: (page: number) => void,
  ) => React.ReactNode
  /** What lies in the spine, over both pages. */
  spine?: (view: View) => React.ReactNode
  onTurn: (view: View) => void
  onView: (view: View) => void
  /** The sheet went over for the first time. */
  onPull: () => void
  onPress: (page: number, event: React.MouseEvent) => void
}) {
  const node = useRef<HTMLDivElement>(null)
  const [view, setView] = useState<View>({ right: rightOf(page), page })
  const [extra, setExtra] = useState<number[]>([])
  const [around, setAround] = useState<number[]>([])
  const [ready, setReady] = useState<number[]>([])
  const onReady = useCallback(
    (page: number) =>
      setReady((all) => (all.includes(page) ? all : [...all.slice(-40), page])),
    [],
  )
  const inBook = (one: number) => one >= 1 && one <= count
  const facing = ({ right, page }: View) =>
    (two ? [right, right + 1] : [page]).filter(inBook)
  const shown = facing(view)
  const mounted = [...new Set([...shown, ...extra, ...around])]
    .filter(inBook)
    .sort((a, b) => a - b)

  const sideOf = (one: number) =>
    (one - view.right) % 2 === 0 ? "right" : "left"
  /** The first and the last page of a book can stand without another. */
  const alone = two && shown.length === 1 ? sideOf(shown[0]) : undefined

  const turn = useRef<Turn>(undefined)
  const asked = useRef(0)
  /** Where it will turn to, as soon as those pages have come. */
  const waiting = useRef<View>(undefined)
  /** All that the listeners below need of this drawing. */
  const now = useRef({ view, two, width, count, prepared, drag, page })
  now.current = { view, two, width, count, prepared, drag, page }

  useLayoutEffect(() => onView(view), [view, onView])

  // The next and the last pages are fetched and drawn once these are here, and
  // not while he hurries through the book.
  const here = shown.every((one) => ready.includes(one))
  const { right, page: at } = view
  useEffect(() => {
    if (!here) return
    const timer = setTimeout(
      () =>
        setAround(
          two
            ? [right - 2, right - 1, right, right + 1, right + 2, right + 3]
            : [at - 1, at, at + 1],
        ),
      160,
    )
    return () => clearTimeout(timer)
  }, [here, two, right, at])

  /** Where a step leads. A gap in the book is never skipped over. */
  const next = (way: 1 | -1): View | undefined => {
    const { view, two, prepared } = now.current
    if (!two) {
      const page = view.page + way
      return inBook(page) && prepared(page)
        ? { page, right: rightOf(page) }
        : undefined
    }
    for (const by of [2, 1]) {
      const right = view.right + way * by
      const pages = [right, right + 1].filter((one) => inBook(one))
      const open = pages.filter(prepared)
      if (!inBook(way > 0 ? view.right + 1 : view.right)) continue
      if (open.length > 0)
        return { right, page: way > 0 ? open[0] : open[open.length - 1] }
    }
    return undefined
  }

  const sheetOf = (page: number) =>
    node.current?.querySelector<HTMLElement>(`[data-sheet="${page}"]`) ??
    undefined

  /* ---- the sheet ---- */
  const lay = (x: number, y: number) => {
    const { current: own } = turn
    const root = node.current
    if (!own || !root) return
    own.held = reach(own, [x, y])
    const drawn = fold(own, own.held)
    const cut = css(drawn.cut)
    const [liftCut, liftIn, backCut, backIn, light, shadow] = own.parts
    liftCut.style.transform = cut
    backCut.style.transform = cut
    liftIn.style.transform = css(drawn.page)
    backIn.style.transform = css(drawn.back)
    light.style.transform = css(drawn.light)
    shadow.style.transform = css(drawn.shadow)
    shadow.style.opacity = drawn.dark.toFixed(3)
    // One page alone has nothing to lie down on: it goes as it leaves.
    if (own.single)
      backIn.style.opacity = Math.max(
        0,
        1 - Math.max(0, own.held[0] / own.width - 1.35) / 0.6,
      ).toFixed(3)
  }

  const tidy = () => {
    const root = node.current
    if (!root) return
    for (const one of root.querySelectorAll<HTMLElement>("[data-turn]"))
      delete one.dataset.turn
    for (const one of root.querySelectorAll<HTMLElement>(
      ".rd-cut, .rd-in, .rd-light > i, .rd-shadow > i",
    )) {
      one.style.transform = ""
      one.style.opacity = ""
    }
    delete root.dataset.turning
    delete root.dataset.held
    root.style.setProperty("--tall", "0px")
  }

  /** Ends the turn under way, at the page it goes to or the one it came from. */
  const settle = (over = turn.current?.over ?? false) => {
    const { current: soon } = waiting
    if (soon) {
      waiting.current = undefined
      asked.current += 1
      flushSync(() => setView(soon))
    }
    const { current: own } = turn
    if (!own) return
    cancelAnimationFrame(own.frame)
    turn.current = undefined
    // The pages change places, and the sheet is put away, in one drawing.
    if (over) flushSync(() => setView(own.to))
    tidy()
  }

  const ensure = (pages: number[]) => {
    if (pages.every((one) => !inBook(one) || sheetOf(one))) return
    flushSync(() => setExtra(pages))
  }

  /**
   * Takes the sheet that leads to `to` at the height `y` of its outer edge.
   * False where there is none to take.
   */
  const take = (to: View, way: 1 | -1, y: number) => {
    settle()
    const root = node.current
    const { view, two, width } = now.current
    if (!root) return false
    const single = !two
    ensure(facing(to))
    const lift = sheetOf(
      single
        ? way > 0
          ? view.page
          : to.page
        : way > 0
          ? view.right + 1
          : view.right,
    )
    const under = sheetOf(
      single
        ? way > 0
          ? to.page
          : view.page
        : way > 0
          ? to.right + 1
          : to.right,
    )
    const blank = root.querySelector<HTMLElement>(".rd-blank-sheet")
    const back = single
      ? blank
      : (sheetOf(way > 0 ? to.right : to.right + 1) ?? blank)
    if (!lift || !back) return false
    const height = Math.max(
      ...[lift, under].map(
        (one) => one?.querySelector<HTMLElement>(".rd-leaf")?.offsetHeight ?? 0,
      ),
    )
    const own: Turn = {
      width,
      height,
      slot: single || way > 0 ? 0 : width,
      forward: single || way > 0,
      taken: [single || way > 0 ? 0 : width, Math.max(0, Math.min(height, y))],
      to,
      way,
      laid: single && way < 0,
      single,
      held: [0, 0],
      lift,
      back,
      frame: 0,
      parts: [
        ...[lift, back].flatMap((one) => [
          one.querySelector<HTMLElement>(".rd-cut") as HTMLElement,
          one.querySelector<HTMLElement>(".rd-in") as HTMLElement,
        ]),
        back.querySelector<HTMLElement>(".rd-light > i") as HTMLElement,
        root.querySelector<HTMLElement>(".rd-shadow > i") as HTMLElement,
      ],
    }
    turn.current = own
    root.style.setProperty("--cut", `${cutSize(own)}px`)
    root.style.setProperty("--tall", `${height}px`)
    root.style.setProperty("--slot", `${own.slot}px`)
    root.dataset.turning = way > 0 ? "on" : "back"
    lift.dataset.turn = "lift"
    back.dataset.turn = "back"
    if (under) under.dataset.turn = "under"
    lay(own.laid ? 2 * width : own.forward ? 1 : width - 1, own.taken[1])
    return true
  }

  /** Let go: over to the other side, or back down. */
  const fly = (over: boolean, ms: number, then?: () => void) => {
    const { current: own } = turn
    if (!own) return
    own.over = over
    if (over) onPull()
    const [x, y] = own.held
    const gone = own.forward ? 2 * own.width : -own.width
    const goal = over !== own.laid ? gone : own.taken[0]
    const down = own.taken[1] < own.height / 2 ? 1 : -1
    const hop =
      own.height *
      0.11 *
      Math.min(1, Math.abs(goal - x) / (1.4 * own.width)) *
      down
    const start = performance.now()
    const tick = (time: number) => {
      if (turn.current !== own) return
      const part = Math.max(0, Math.min(1, (time - start) / ms))
      const eased = part < 0.5 ? 2 * part * part : 1 - (2 - 2 * part) ** 2 / 2
      lay(
        x + (goal - x) * eased,
        y + (own.taken[1] - y) * eased + hop * Math.sin(Math.PI * eased),
      )
      if (part < 1) own.frame = requestAnimationFrame(tick)
      else {
        settle(over)
        then?.()
      }
    }
    cancelAnimationFrame(own.frame)
    own.frame = requestAnimationFrame(tick)
  }

  /** The book turns to a page by itself. */
  const go = async (to: View) => {
    const { view } = now.current
    settle()
    asked.current += 1
    const own = asked.current
    const way = (two ? to.right > view.right : to.page > view.page) ? 1 : -1
    if (calm()) {
      paper("tick")
      setView(to)
      toTop()
      return
    }
    // From 8 and 9 to 9 and 10 no sheet is turned: both move along by one.
    if (two && Math.abs(to.right - view.right) === 1) {
      flushSync(() => setView(to))
      toTop()
      paper("turn", 420)
      node.current?.animate(
        [
          { transform: `translateX(${-way * now.current.width}px)` },
          { transform: "none" },
        ],
        { duration: 420, easing: "cubic-bezier(.2,.8,.2,1)" },
      )
      onPull()
      return
    }
    waiting.current = to
    ensure(facing(to))
    await arrived(facing(to))
    if (asked.current !== own || !node.current) return
    waiting.current = undefined
    settle()
    toTop()
    const tall = node.current?.offsetHeight ?? 0
    if (!take(to, way, Math.min(tall, window.innerHeight))) {
      setView(to)
      paper("tick")
      return
    }
    paper("turn", TURN_MS)
    fly(true, TURN_MS)
  }

  /** The pictures of these pages, drawn: or a while has passed. */
  const arrived = (pages: number[]) =>
    new Promise<void>((done) => {
      const until = performance.now() + WAIT_MS
      const look = () => {
        const waiting = pages.some((one) => {
          const leaf = sheetOf(one)?.querySelector("[data-page]")
          return leaf && !leaf.hasAttribute("data-settled")
        })
        if (!waiting || performance.now() > until) done()
        else setTimeout(look, 16)
      }
      look()
    })

  /** The address names another page. */
  const follow = (page: number) => {
    const flight = turn.current
    if (flight?.over && flight.to.page === page) return
    if (waiting.current?.page === page) return
    const wanted = wish.current
    wish.current = undefined
    settle()
    const { view } = now.current
    if (view.page === page) return
    if (two && (page === view.right || page === view.right + 1)) {
      setView({ right: view.right, page })
      return
    }
    go(wanted?.page === page ? wanted : { right: rightOf(page), page })
  }
  const first = useRef(true)
  useLayoutEffect(() => {
    if (first.current) {
      first.current = false
      return
    }
    // After this drawing: the turn draws on its own.
    queueMicrotask(() => node.current && act.current.follow(page))
  }, [page])

  // A window made wider shows two pages again, and both must hold this one.
  // biome-ignore lint/correctness/useExhaustiveDependencies: when the shape of the book changes.
  useLayoutEffect(() => {
    const { current: flight } = turn
    if (flight) {
      cancelAnimationFrame(flight.frame)
      turn.current = undefined
      tidy()
    }
    setView((view) => {
      const last = flight?.over ? flight.to : view
      return !two || last.page === last.right || last.page === last.right + 1
        ? last
        : { ...last, right: rightOf(last.page) }
    })
  }, [two, width])

  const step = (way: 1 | -1) => {
    // Pressed again on the way: the sheet lies down, and the next one is taken.
    settle()
    const { current: soon } = wish
    if (soon) flushSync(() => setView(soon))
    const to = next(way)
    if (!to) return false
    wish.current = to
    onTurn(to)
    return true
  }
  useImperativeHandle(ref, () => ({ step, next, view }))

  /* ---- his hand: taken anywhere on a page, and pulled ---- */
  const tools = { take, lay, fly, next, onTurn, step, follow }
  const act = useRef(tools)
  act.current = tools
  /** A pull is not a press. */
  const pulled = useRef(false)

  useEffect(() => {
    const root = node.current
    if (!root) return
    type Hand = {
      id: number
      x: number
      y: number
      live: boolean
      /** How far from the outer edge he took it. */
      inside: number
      /** With less motion the page only changes when he lets go. */
      still?: View
      last: { x: number; time: number }
      speed: number
    }
    let hand: Hand | undefined
    let peeking = false

    const down = (event: PointerEvent) => {
      if (event.button || !event.isPrimary || !now.current.drag) return
      pulled.current = false
      const { current: own } = turn
      hand = {
        id: event.pointerId,
        x: event.clientX,
        y: event.clientY,
        live: false,
        inside: 0,
        last: { x: event.clientX, time: event.timeStamp },
        speed: 0,
      }
      if (peeking && own && own.over === undefined) {
        // The corner is up already: he has it.
        peeking = false
        hand.live = true
        cancelAnimationFrame(own.frame)
        own.grip = [event.clientX - own.held[0], event.clientY - own.held[1]]
      }
    }

    const begin = (own: Hand, dx: number) => {
      const { two, width } = now.current
      const way = dx > 0 ? 1 : -1
      const box = root.getBoundingClientRect()
      const x = own.x - box.left
      // The left page goes forward, and the right one back.
      if (two && way > 0 !== x < width) return false
      const to = act.current.next(way)
      if (!to) return false
      const across = two ? 2 * width : width
      own.inside = Math.max(0, way > 0 ? x : across - x)
      own.live = true
      pulled.current = true
      try {
        root.setPointerCapture(own.id)
      } catch {
        // The finger has left already.
      }
      if (calm()) {
        own.still = to
        return true
      }
      const y = own.y - box.top
      const tall = root.offsetHeight
      const corner =
        own.inside < 100
          ? y > tall * 0.66
            ? tall
            : y < tall * 0.25
              ? 0
              : y
          : y
      if (!act.current.take(to, way, corner)) return false
      root.dataset.held = ""
      paper("lift")
      return true
    }

    const move = (event: PointerEvent) => {
      if (!hand || event.pointerId !== hand.id) return
      const dx = event.clientX - hand.x
      const dy = event.clientY - hand.y
      if (!hand.live) {
        if (Math.abs(dx) < 7 || Math.abs(dx) < Math.abs(dy) * 0.8) {
          // Up and down he scrolls.
          if (Math.abs(dy) > 14 && Math.abs(dx) < 7) hand = undefined
          return
        }
        if (!begin(hand, dx)) {
          hand = undefined
          return
        }
      }
      const { last } = hand
      hand.speed =
        0.4 * hand.speed +
        (0.6 * (event.clientX - last.x)) /
          Math.max(1, event.timeStamp - last.time)
      hand.last = { x: event.clientX, time: event.timeStamp }
      pulled.current = true
      const { current: own } = turn
      if (!own || own.over !== undefined) return
      if (own.grip) {
        act.current.lay(
          event.clientX - own.grip[0],
          event.clientY - own.grip[1],
        )
        return
      }
      // The place he holds comes under his finger within the first pull.
      const far = own.way > 0 ? dx : -dx
      const caught = Math.min(1, Math.max(0, far) / 90)
      const on = Math.max(1, far + 2 * hand.inside * caught)
      const y = own.taken[1] + dy
      if (own.laid) act.current.lay(2 * own.width - on, y)
      else act.current.lay(own.forward ? on : own.width - on, y)
    }

    const up = (event: PointerEvent) => {
      if (!hand || event.pointerId !== hand.id) return
      const own = hand
      hand = undefined
      delete root.dataset.held
      if (!own.live) return
      const dx = event.clientX - own.x
      if (own.still) {
        const way = own.still.page > now.current.view.page ? 1 : -1
        if (dx * way > 80 && event.type !== "pointercancel")
          act.current.step(way)
        return
      }
      const { current: sheet } = turn
      if (!sheet || sheet.over !== undefined) return
      const far = sheet.way > 0 ? dx : -dx
      const fresh = event.timeStamp - own.last.time < 90
      const speed = fresh ? sheet.way * own.speed : 0
      // Past the spine it goes over. One page alone needs a third of its width.
      const past = sheet.single
        ? far > sheet.width * 0.3
        : sheet.forward
          ? sheet.held[0] > sheet.width
          : sheet.held[0] < 0
      const over = event.type !== "pointercancel" && (past || speed > 0.55)
      paper(over ? "land" : "lift")
      const gone = sheet.forward ? 2 * sheet.width : -sheet.width
      const goal = over !== sheet.laid ? gone : sheet.taken[0]
      const left = Math.abs(goal - sheet.held[0]) / (2 * sheet.width)
      act.current.fly(
        over,
        Math.max(180, FALL_MS * left),
        over ? toTop : undefined,
      )
      if (over) act.current.onTurn(sheet.to)
    }

    /* Under the mouse the corner lifts a little: here is where one takes it. */
    const unpeek = () => {
      if (!peeking) return
      peeking = false
      if (turn.current && turn.current.over === undefined)
        act.current.fly(false, 160)
    }
    const peek = (event: PointerEvent) => {
      if (event.pointerType !== "mouse" || hand || !now.current.drag) return
      const { two } = now.current
      const box = root.getBoundingClientRect()
      const x = event.clientX - box.left
      const y = event.clientY - box.top
      const way = x < box.width / 2 ? 1 : -1
      const inside = way > 0 ? x : box.width - x
      const low = Math.min(box.height, window.innerHeight - box.top)
      const corner =
        inside < 64 &&
        (y > low - 80 || y < 64) &&
        !(event.target as Element).closest("a, button") &&
        (two || way > 0) &&
        !document.querySelector("dialog[open]")
      root.toggleAttribute("data-edge", inside < 40)
      if (!corner) return unpeek()
      if (peeking || turn.current || calm()) return
      const to = act.current.next(way)
      if (!to || !act.current.take(to, way, y < 64 ? 0 : box.height)) return
      peeking = true
      const own = turn.current as unknown as Turn
      const from = own.forward ? 1 : own.width - 1
      const rise = own.taken[1] === 0 ? 1 : -1
      const start = performance.now()
      const tick = (time: number) => {
        if (turn.current !== own || !peeking) return
        const part = Math.min(1, Math.max(0, (time - start) / 180))
        act.current.lay(
          from + (own.forward ? 58 : -58) * part,
          own.taken[1] + rise * 44 * part,
        )
        if (part < 1) own.frame = requestAnimationFrame(tick)
      }
      own.frame = requestAnimationFrame(tick)
    }
    const press = (event: MouseEvent) => {
      if (!pulled.current) return
      pulled.current = false
      event.preventDefault()
      event.stopPropagation()
    }
    const away = () => !hand && unpeek()
    const stay = (event: Event) => event.preventDefault()

    root.addEventListener("pointerdown", down)
    root.addEventListener("pointermove", peek)
    root.addEventListener("pointerleave", away)
    root.addEventListener("dragstart", stay)
    root.addEventListener("click", press, true)
    window.addEventListener("pointermove", move)
    window.addEventListener("pointerup", up)
    window.addEventListener("pointercancel", up)
    return () => {
      root.removeEventListener("pointerdown", down)
      root.removeEventListener("pointermove", peek)
      root.removeEventListener("pointerleave", away)
      root.removeEventListener("dragstart", stay)
      root.removeEventListener("click", press, true)
      window.removeEventListener("pointermove", move)
      window.removeEventListener("pointerup", up)
      window.removeEventListener("pointercancel", up)
      if (turn.current) cancelAnimationFrame(turn.current.frame)
    }
  }, [])

  return (
    // biome-ignore lint/a11y/noStaticElementInteractions: a press on the paper is a short way to «تكبير», which has a key of its own.
    // biome-ignore lint/a11y/useKeyWithClickEvents: the same.
    <div
      ref={node}
      data-spread={two ? "two" : "one"}
      data-open-pages={shown.join()}
      data-alone={alone}
      className={className}
      style={
        {
          "--least": `${height}px`,
          width: two ? 2 * width : width,
        } as React.CSSProperties
      }
      onClick={(event) => {
        const target = event.target as Element
        if (target.closest("button, a, .rd-keys, .rd-row")) return
        const leaf = target.closest<HTMLElement>("[data-page]")
        if (leaf) onPress(Number(leaf.dataset.page), event)
      }}
    >
      {/* As tall as the pages that are open; the rest is cut off at it. */}
      <div className="rd-sheets">
        {mounted.map((one) => {
          const open = shown.includes(one)
          return (
            <Paper
              key={one}
              data-sheet={one}
              data-shown={open || undefined}
              inert={!open}
              aria-hidden={!open || undefined}
              data-bare={
                (!open && alone !== undefined && alone !== sideOf(one)) ||
                undefined
              }
              left={two && sideOf(one) === "right" ? width : 0}
              width={width}
            >
              {children(one, open, onReady)}
            </Paper>
          )
        })}
        {/* The back of a page that stands alone, and of the last one. */}
        <Paper
          aria-hidden="true"
          className="rd-blank-sheet"
          left={0}
          width={width}
        >
          <div className="rd-back" style={{ width }} />
        </Paper>
        <div aria-hidden="true" className="rd-shadow" style={{ width }}>
          <i />
        </div>
      </div>
      {spine?.(view)}
    </div>
  )
}

/** A sheet: what cuts it along the fold, what moves it, and the light on it. */
function Paper({
  left,
  width,
  className = "",
  children,
  ...props
}: React.ComponentProps<"div"> & {
  left: number
  width: number
  "data-sheet"?: number
  "data-shown"?: boolean
  "data-bare"?: boolean
}) {
  return (
    <div
      {...props}
      className={`rd-sheet ${className}`}
      style={{ "--left": `${left}px`, width } as React.CSSProperties}
    >
      <div className="rd-cut">
        <div className="rd-in" style={{ width }}>
          {children}
          <div aria-hidden="true" className="rd-light">
            <i />
          </div>
        </div>
      </div>
    </div>
  )
}
