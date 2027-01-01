import { useQuery, useSuspenseQuery } from "@tanstack/react-query"
import { Link, useRouter } from "@tanstack/react-router"
import {
  useCallback,
  useEffect,
  useLayoutEffect,
  useMemo,
  useRef,
  useState,
  useSyncExternalStore,
} from "react"

import { AppSheet, Assistant } from "@/components/app/frame"
import { type ICONS, Icon } from "@/components/app/icon"
import { useSmall } from "@/components/app/small"
import { BookElsewhere } from "@/components/book/book-error"
import { FullScreen } from "@/components/book/full-screen"
import type { Asked } from "@/components/book/leaf-context"
import { figureOf } from "@/components/book/leaf-flow"
import { Box } from "@/components/reader/box"
import { Drawer, partsOfBook } from "@/components/reader/drawer"
import { type Actions, Legend } from "@/components/reader/keys"
import { type Covers, type Form, Leaf } from "@/components/reader/leaf"
import { listen, setSound, useSound } from "@/components/reader/sound"
import {
  rightOf,
  Spread,
  type Turner,
  type View,
} from "@/components/reader/spread"
import { usePage } from "@/components/reader/use-page"
import "@/styles/reader.css"
import type { RunningExam } from "@/lib/api"
import { assistantWindow, pointed, standing } from "@/lib/assistant"
import {
  activitiesOf,
  BOOK_KIND,
  booksQuery,
  elementKey,
  lessonAt,
  lessonsQuery,
  otherPartsQuery,
  pagesQuery,
  partTitle,
  printedNumber,
  spoken,
} from "@/lib/library"
import { setLook, useDark } from "@/lib/look"
import { studyStop } from "@/lib/notices"
import {
  askForSolutions,
  flushPlaces,
  placesQuery,
  revealed,
  savePlace,
} from "@/lib/practice"
import { type Example, sheetOf } from "@/lib/reader-page"
import { meQuery } from "@/lib/student"
import { usePageTitle } from "@/lib/use-page-title"
import { cn } from "@/lib/utils"

/** What the address says is open. Each is an element's key on the open page. */
export type ReaderSearch = {
  /** A question, its branches, or a part of a figure. */
  open?: string
  /** One page, and larger. */
  view?: "larger"
  /** The activity whose explanation, or whose MathLab, fills the screen. */
  video?: string
  mathlab?: string
}
export type Move = (to: {
  page?: number
  search?: Partial<Record<keyof ReaderSearch, string | undefined>>
  replace?: boolean
}) => void

/** Two pages side by side from here on. Narrower, the print would be too small. */
const TWO_FROM = 1240
const NOTE_MS = 2600
const UNDO_MS = 6000
const LIT_MS = 1400
/** One with `.as-win` of styles/assistant.css: its width, and its margins. */
const ASSISTANT = 440

const size = () =>
  `${document.documentElement.clientWidth} ${window.innerHeight}`
const watchSize = (changed: () => void) => {
  window.addEventListener("resize", changed)
  return () => window.removeEventListener("resize", changed)
}
const useWindow = () =>
  useSyncExternalStore(watchSize, size).split(" ").map(Number)

const PULLED = "page-pulled"
const pulledBefore = () => {
  try {
    return localStorage.getItem(PULLED) !== null
  } catch {
    return false
  }
}

/** The open book (board J96, D267): the whole screen, and the book in it. */
export function Reader({
  bookId,
  page,
  search,
  move,
}: {
  bookId: string
  page: number
  search: ReaderSearch
  move: Move
}) {
  const { open, video, mathlab } = search
  const router = useRouter()
  const { data: books } = useSuspenseQuery(booksQuery)
  const { data: lessons } = useSuspenseQuery(lessonsQuery(bookId))
  const { data: others } = useSuspenseQuery(otherPartsQuery(bookId))
  const { data: prepared } = useSuspenseQuery(pagesQuery(bookId))
  const { data: places = [] } = useQuery(placesQuery)
  const { data: me } = useQuery(meQuery)
  const { data, reading, model, waiting } = usePage(bookId, page)
  const stop = studyStop.use()
  const small = useSmall()
  const [wide, high] = useWindow()
  // The assistant's window takes its side of a wide screen, and lies on no page.
  const beside = assistantWindow.use()
  const taken = !beside || small ? 0 : beside.large ? wide / 2 : ASSISTANT
  const across = wide - taken

  const book = books.find(({ id }) => id === bookId)
  const kind = book ? BOOK_KIND[book.kind] : ""
  const count = Math.max(
    book?.page_count ?? 0,
    prepared.at(-1)?.page ?? 0,
    page,
  )
  const ready = useMemo(
    () => new Map(prepared.map((one) => [one.page, printedNumber(one)])),
    [prepared],
  )
  const isPrepared = useCallback((one: number) => ready.has(one), [ready])
  /** A page that is not prepared is counted on from one that is. */
  const numberOf = useCallback(
    (one: number) => {
      const own = ready.get(one)
      if (own) return own
      const near = prepared
        .filter(
          ({ page, printed_page_number }) =>
            page < one && Number(printed_page_number) > 0,
        )
        .at(-1)
      return String(near ? Number(printedNumber(near)) + one - near.page : one)
    },
    [ready, prepared],
  )
  const number = numberOf(page)

  /* ---- the name of the page ---- */
  const lesson = lessonAt(lessons, page)
  const part = lessonAt(others, page)
  const title =
    data?.lesson?.lesson_name ||
    lesson?.lesson_name ||
    (part && partTitle(part)) ||
    book?.title ||
    "الكتاب"
  usePageTitle(`${title}، صفحة ${number}`)

  /* ---- what is open, and where he stopped ---- */
  const activities = useMemo(
    () => (reading ? activitiesOf(reading) : []),
    [reading],
  )
  const idOf = (key: string) =>
    `${data?.elements[0]?.id.replace(/[^/]+$/, "") ?? ""}${key}`
  const openedKey = open ? open.split(",").map(idOf).join() : ""
  const opened = openedKey ? openedKey.split(",") : []
  /** An example by its whole stands for the first of its parts on the page. */
  const unitOf = (id: string) =>
    model?.units.find((one) => one.id === id) ??
    model?.units.find((one) => one.id.startsWith(`${id}.`))

  const [saved] = useState(() => places.find((one) => one.book_id === bookId))
  const [stopped] = useState(() =>
    saved?.page === page ? (saved.activity_id ?? undefined) : undefined,
  )
  const [staying, setStaying] = useState(!!stopped)
  const stopId = stopped && sheetOf(stopped) === page && unitOf(stopped)?.id
  const stayId = staying && stopId ? stopId : undefined
  const [here, setHere] = useState<{ page: number; id: string }>()
  const active = video ?? mathlab
  const last = active
    ? idOf(active)
    : (opened[0] ?? (here?.page === page ? here.id : undefined) ?? stayId)
  const at = last ? activities.find(({ id }) => id === last) : undefined
  const placeId = at ? at.id : null
  // D54, D121: where the book opens next time, with what is open on the page.
  useEffect(() => {
    if (!data) return
    savePlace({
      book_id: bookId,
      page,
      activity_id: placeId,
      view: !placeId
        ? null
        : video
          ? "explanation"
          : mathlab
            ? "sheet"
            : "question",
    })
  }, [bookId, page, placeId, video, mathlab, data])
  useEffect(() => flushPlaces, [])
  // What the assistant is told of it, when he asks.
  const bookTitle = book?.title ?? ""
  const atName = at?.name
  const atSolved = at?.kind === "example"
  useEffect(() => {
    standing.set({
      place: {
        book_id: bookId,
        page,
        activity_id: placeId,
        view: !placeId
          ? "page"
          : video
            ? "explanation"
            : mathlab
              ? "sheet"
              : "question",
      },
      book: bookTitle,
      kind,
      number,
      lesson: title,
      activity: atName ? { name: atName, solved: atSolved } : undefined,
    })
  }, [
    bookId,
    page,
    placeId,
    video,
    mathlab,
    bookTitle,
    kind,
    number,
    title,
    atName,
    atSolved,
  ])
  useEffect(() => () => standing.set(undefined), [])
  useEffect(() => {
    if (placeId && placeId !== stayId) setHere({ page, id: placeId })
  }, [placeId, stayId, page])
  /** «مكاني»: the last page he worked on, or where he opened the book. */
  const [home, setHome] = useState(page)

  /* ---- the full screen ---- */
  const entered = useRef(false)
  const [goOn, setGoOn] = useState(false)
  const enter = (id: string, what: "video" | "mathlab") => {
    entered.current = true
    setHome(sheetOf(id))
    setStaying(false)
    move({ page: sheetOf(id), search: { [what]: elementKey(id) } })
  }
  // MathLab and the explanation take each other's place: one step back closes both.
  const toVideo = () => {
    setGoOn(true)
    move({ search: { video: mathlab, mathlab: undefined }, replace: true })
  }
  const leave = () => {
    if (entered.current) router.history.back()
    else
      move({ search: { video: undefined, mathlab: undefined }, replace: true })
  }
  const activity = active
    ? activities.find(({ id }) => id === idOf(active))
    : undefined
  // The key that opened it takes the focus back.
  const lastActive = useRef<string>(undefined)
  useEffect(() => {
    if (active) {
      const unit = unitOf(idOf(active))?.id ?? idOf(active)
      lastActive.current = `[data-shown] [data-pair="${unit}"] [data-open=${video ? "video" : "sheet"}]`
      return
    }
    if (!lastActive.current) return
    entered.current = false
    setGoOn(false)
    document
      .querySelector<HTMLElement>(lastActive.current)
      ?.focus({ preventScroll: true })
    lastActive.current = undefined
  })

  /* ---- the shape of the book ---- */
  const larger = search.view === "larger" && (small || across >= TWO_FROM)
  const two = !small && !larger && across >= TWO_FROM
  const ratio = data ? data.height / data.width : 4 / 3
  const [textFrom, textTo] = model?.text ?? [0, 0.7]
  const zoom = Math.max(1.5, Math.min(1.6, 1 / (textTo - textFrom)))
  const width = small
    ? larger
      ? Math.round(across * zoom)
      : across
    : two
      ? Math.floor(
          Math.min(across - 132, Math.max(1108, ((high - 60) * 2) / ratio)) / 2,
        )
      : Math.min(larger ? 1040 : 880, across - (larger ? 380 : 132))
  const form: Form = small ? "phone" : two ? "open" : "large"

  const turner = useRef<Turner>(null)
  const wish = useRef<View | undefined>(undefined)
  const [view, setView] = useState<View>({ right: rightOf(page), page })
  const shown = (two ? [view.right, view.right + 1] : [view.page]).filter(
    (one) => one >= 1 && one <= count,
  )

  const other = shown.find((one) => one !== page) ?? 0
  const facing = usePage(bookId, other, isPrepared(other))
  const units = [...(model?.units ?? []), ...(facing.model?.units ?? [])]

  /* ---- short messages ---- */
  const [note, setNote] = useState<string>()
  useEffect(() => {
    if (!note) return
    const timer = setTimeout(() => setNote(undefined), NOTE_MS)
    return () => clearTimeout(timer)
  }, [note])
  const [hint, setHint] = useState(() => !pulledBefore())
  const onPull = useCallback(() => {
    setHint(false)
    try {
      localStorage.setItem(PULLED, "1")
    } catch {
      // It is then said again next time.
    }
  }, [])

  /* ---- hints and solutions ---- */
  const [asked, setAsked] = useState<{ id: string; what: Asked }>()
  const [exam, setExam] = useState<RunningExam>()
  const show = async (ids: string[]) => {
    const running = await askForSolutions(ids)
    if (running) setExam(running)
    else revealed.add(ids)
  }
  const openAt = (ids: string[]) => {
    if (ids.length > 0) setHome(sheetOf(ids[0]))
    setStaying(false)
    move({
      page: ids.length > 0 ? sheetOf(ids[0]) : undefined,
      search: { open: ids.map(elementKey).join() || undefined },
      replace: true,
    })
  }
  const close = () => {
    const from = opened[0]
    const what = asked?.what === "solution" ? "data-show" : "data-more"
    setAsked(undefined)
    openAt([])
    if (!from) return
    document
      .querySelector<HTMLElement>(
        `[data-shown] [data-rest="${from}"] [${what}], [data-shown] [data-spot="${from}"]`,
      )
      ?.focus({ preventScroll: true })
  }

  /* ---- something on a page is pointed at for a moment ---- */
  const [lit, setLit] = useState("")
  useEffect(() => {
    if (!lit) return
    // It is brought into sight once its page lies there, and then let be.
    let timer: ReturnType<typeof setTimeout>
    const until = performance.now() + 4000
    const look = () => {
      const zones = [
        ...document.querySelectorAll<HTMLElement>(
          `[data-shown] [data-zone="${lit}"], [data-shown] [data-line="${lit}"]`,
        ),
      ].filter(({ offsetWidth }) => offsetWidth > 0)
      const turning = document.querySelector("[data-turning]")
      if (zones.length === 0 || turning) {
        if (performance.now() < until) timer = setTimeout(look, 60)
        else setLit("")
        return
      }
      const { top, bottom } = zones[0].getBoundingClientRect()
      if (top < 72 || bottom > window.innerHeight - 96)
        window.scrollTo({
          top: Math.max(0, window.scrollY + top - 160),
          behavior: "instant",
        })
      // What is open beside it keeps the focus.
      if (!document.querySelector("[data-box]"))
        document
          .querySelector<HTMLElement>(
            `[data-shown] [data-pair="${lit}"] [data-open]`,
          )
          ?.focus({ preventScroll: true })
      timer = setTimeout(() => setLit(""), LIT_MS)
    }
    timer = setTimeout(look, 30)
    return () => clearTimeout(timer)
  }, [lit])

  /* ---- a place the assistant names, once its page lies there ---- */
  const named = pointed.use()
  const cited = named?.book_id === bookId ? named : undefined
  useEffect(() => {
    if (!cited) return
    let timer: ReturnType<typeof setTimeout>
    const until = performance.now() + 4000
    const look = () => {
      const place = document.querySelector("[data-shown] [data-cited]")
      if (!place || document.querySelector("[data-turning]")) {
        if (performance.now() < until) timer = setTimeout(look, 60)
        return
      }
      const { top, height } = place.getBoundingClientRect()
      // On a phone only the top third is free over the sheet.
      const free = window.innerHeight * (small ? 0.34 : 1)
      window.scrollTo({
        top: window.scrollY + top - Math.max(60, (free + 48 - height) / 2),
        behavior: "instant",
      })
    }
    timer = setTimeout(look, 30)
    return () => clearTimeout(timer)
  }, [cited, small])

  /* ---- an example studied alone: its printed steps are covered ---- */
  const [covers, setCovers] = useState<Covers>({})
  const [undo, setUndo] = useState<string>()
  useEffect(() => {
    if (!undo) return
    const timer = setTimeout(() => setUndo(undefined), UNDO_MS)
    return () => clearTimeout(timer)
  }, [undo])

  /** It was made larger on this page, so one step back makes it whole. */
  const grown = useRef(false)
  const goTo = (to: number, right?: number) => {
    if (right !== undefined) wish.current = { page: to, right }
    // One step back is now the page before, and no longer the whole page.
    grown.current = false
    move({
      page: to,
      search: { open: undefined, video: undefined, mathlab: undefined },
    })
  }
  const say = (to: number) => setNote(`صفحة ${numberOf(to)} غير مجهّزة بعد.`)

  // What the keys of a page do. The pages keep the same one while he reads.
  const doing: Actions = {
    onVideo: (id) => enter(id, "video"),
    onSheet: (id) => enter(id, "mathlab"),
    onAsk: (id, what) => {
      if (asked?.id === id && asked.what === what && opened.includes(id))
        return close()
      setAsked({ id, what })
      if (!opened.includes(id)) openAt([id])
      if (what === "solution") show([id])
    },
    onFigure: (id) => {
      setAsked(undefined)
      openAt(opened.some((one) => one.startsWith(id)) ? [] : [id])
    },
    onCover: ({ root, units, from }: Example) => {
      if (covers[root] !== undefined) {
        setCovers({ ...covers, [root]: undefined })
        setUndo(undefined)
        return
      }
      setCovers({ ...covers, [root]: 0 })
      setUndo(root)
      if (from && !shown.includes(from.page)) doing.onGo(from, "after")
      else if (!from) setLit(units[0].id)
    },
    onUncover: (root) => {
      const open = (covers[root] ?? 0) + 1
      // The last one of them: nothing of it is covered any more.
      const more = document.querySelector(
        `[data-shown] [data-covered="${open}"]`,
      )
      setCovers({ ...covers, [root]: more ? open : undefined })
      requestAnimationFrame(() =>
        document
          .querySelector<HTMLElement>("[data-shown] [data-next]")
          ?.focus({ preventScroll: true }),
      )
    },
    onGo: ({ id, page: to }, beside) => {
      if (!isPrepared(to)) return say(to)
      if (!shown.includes(to))
        // The two pages of an example face each other.
        goTo(
          to,
          two && beside ? (beside === "before" ? to - 1 : to) : undefined,
        )
      else if (opened.length > 0) openAt([])
      setLit(id)
    },
    onStep: () => step(1),
    numberOf,
  }
  const latest = useRef(doing)
  latest.current = doing
  const actions = useMemo<Actions>(
    () => ({
      onVideo: (id) => latest.current.onVideo(id),
      onSheet: (id) => latest.current.onSheet(id),
      onAsk: (id, what) => latest.current.onAsk(id, what),
      onFigure: (id) => latest.current.onFigure(id),
      onCover: (example) => latest.current.onCover(example),
      onUncover: (root) => latest.current.onUncover(root),
      onGo: (to, beside) => latest.current.onGo(to, beside),
      onStep: () => latest.current.onStep(),
      numberOf,
    }),
    [numberOf],
  )

  /* ---- from page to page ---- */
  const step = (way: 1 | -1) => {
    if (turner.current?.step(way)) return
    const edge = way > 0 ? Math.max(...shown) : Math.min(...shown)
    if (edge + way >= 1 && edge + way <= count)
      setNote(
        way > 0
          ? "الصفحة التالية غير مجهّزة بعد."
          : "الصفحة السابقة غير مجهّزة بعد.",
      )
  }
  const stepping = useRef(step)
  stepping.current = step
  useEffect(() => listen(), [])
  useEffect(() => {
    const press = (event: KeyboardEvent) => {
      const { key, target, altKey, ctrlKey, metaKey, shiftKey } = event
      if (altKey || ctrlKey || metaKey || shiftKey || event.defaultPrevented)
        return
      if (key !== "ArrowLeft" && key !== "ArrowRight") return
      const field =
        target instanceof Element &&
        target.closest(
          "input, select, textarea, math-field, [contenteditable], [data-box], .rd-drawer, .as-win",
        )
      if (field || document.querySelector("dialog[open]")) return
      event.preventDefault()
      // The book is read to the left.
      stepping.current(key === "ArrowLeft" ? 1 : -1)
    }
    document.addEventListener("keydown", press)
    return () => document.removeEventListener("keydown", press)
  }, [])
  const onTurn = useCallback((to: View) => moving.current(to), [])
  const moving = useRef((_: View) => {})
  moving.current = ({ page: to }) => goTo(to)

  /* ---- larger ---- */
  const spot = useRef<{ page: number; x: number; y: number; at: DOMRect }>(
    undefined,
  )
  const pageBox = (one: number) =>
    document
      .querySelector(`[data-shown] [data-page="${one}"]`)
      ?.getBoundingClientRect()
  const zoomAt = (one: number, clientX?: number, clientY?: number) => {
    const box = pageBox(one)
    if (box) {
      const x = clientX ?? box.left + (small ? 0 : box.width / 2)
      const y = clientY ?? Math.max(box.top, 56)
      spot.current = {
        page: one,
        x: (x - box.left) / box.width,
        y: (y - box.top) / box.height,
        at: box,
      }
    }
    setHint(false)
    if (!larger) {
      grown.current = true
      move({ page: one, search: { view: "larger" } })
    } else if (grown.current) {
      grown.current = false
      router.history.back()
    } else
      move({
        page: one,
        search: { view: undefined, open: undefined },
        replace: true,
      })
  }
  const scroller = useRef<HTMLDivElement>(null)
  // The spot he pressed stays under his finger, and the page grows from it.
  // biome-ignore lint/correctness/useExhaustiveDependencies: when the page is shown larger, or whole again.
  useLayoutEffect(() => {
    const { current: from } = spot
    spot.current = undefined
    const view = scroller.current
    if (view && small) {
      const words = Math.max(0, textFrom * width - 8)
      const pressed = from ? from.x * width : 0
      view.scrollLeft = !larger
        ? 0
        : pressed > words + across - 48
          ? width - across
          : words
    }
    const to = from && pageBox(from.page)
    if (!from || !to) return
    window.scrollTo({
      top:
        window.scrollY +
        to.top +
        from.y * to.height -
        (from.at.top + from.y * from.at.height),
      behavior: "instant",
    })
    if (matchMedia("(prefers-reduced-motion: reduce)").matches) return
    const now = pageBox(from.page) as DOMRect
    document.querySelector(`[data-sheet="${from.page}"] .rd-in`)?.animate(
      [
        {
          transformOrigin: "0 0",
          transform: `translate(${from.at.left - now.left}px, ${from.at.top - now.top}px) scale(${from.at.width / now.width})`,
        },
        { transformOrigin: "0 0", transform: "none" },
      ],
      { duration: 320, easing: "cubic-bezier(.2,.8,.2,1)" },
    )
  }, [larger])

  const [listed, setListed] = useState(false)
  const pagesKey = useRef<HTMLButtonElement>(null)
  const dark = useDark()
  const sound = useSound()

  // Opened by its address, or by coming back to it: it is brought into sight.
  const arrived = useRef(false)
  useEffect(() => {
    if (arrived.current || !model) return
    arrived.current = true
    const first = opened[0] ?? stayId
    const unit = first && unitOf(first)
    if (unit) setLit(unit.id)
  })

  // Study moved to another device. What is written on an open sheet stays on
  // the screen until the student closes it.
  if (stop && !activity)
    return (
      <AppSheet className="app-sheet-plain">
        <BookElsewhere stop={stop} />
      </AppSheet>
    )

  const spotId = opened[0]
  const isFigure =
    !!spotId && !!reading?.get(spotId)?.element.type.startsWith("figure")
  const questions = opened.flatMap((id) => {
    const unit = unitOf(id)
    return unit?.solved ? [unit] : []
  })
  const group = model?.groups.find((one) =>
    one.some(({ id }) => id === questions[0]?.id),
  )
  const past = () => {
    const units = model?.units.filter(({ tail }) => !tail) ?? []
    const last = units.findIndex(({ id }) => id === opened.at(-1))
    const next = units[last + 1]
    openAt([])
    if (next) setLit(next.id)
    else step(1)
  }

  const ended = lessons.find(({ last_page }) => shown.includes(last_page))
  const away = !shown.includes(home)
  const slot = (
    <>
      {away && (
        <button
          type="button"
          data-home
          onClick={() => goTo(home)}
          className="rd-tool"
        >
          <Icon name="here" />
          ارجع إلى مكاني
        </button>
      )}
      {ended && (
        <Link
          to="/book/$bookId/lesson/$first"
          params={{ bookId, first: String(ended.first_page) }}
          className="rd-tool"
        >
          ختام الدرس
        </Link>
      )}
    </>
  )
  const canStep = (way: 1 | -1) => {
    const edge = way > 0 ? Math.max(...shown) : Math.min(...shown)
    return edge + way >= 1 && edge + way <= count
  }
  const turnKey = (way: 1 | -1, icon: keyof typeof ICONS) => (
    <button
      type="button"
      data-step={way > 0 ? "next" : "previous"}
      aria-label={way > 0 ? "الصفحة التالية" : "الصفحة السابقة"}
      aria-disabled={!canStep(way) || undefined}
      onClick={() => step(way)}
      className={small ? "app-square" : "rd-step"}
    >
      <Icon name={icon} size={small ? 20 : 24} />
    </button>
  )
  const field = (
    <PageField
      key={page}
      number={number}
      total={numberOf(count)}
      onGo={(wanted) => {
        const found = prepared.find((one) => printedNumber(one) === wanted)
        if (found) {
          goTo(found.page)
          return true
        }
        const inBook = Array.from({ length: count }, (_, at) => at + 1).find(
          (one) => numberOf(one) === wanted,
        )
        if (inBook) say(inBook)
        else setNote(`الكتاب من صفحة ${numberOf(1)} إلى ${numberOf(count)}.`)
        return false
      }}
    />
  )
  const pages = (
    <button
      ref={pagesKey}
      type="button"
      data-pages
      aria-expanded={listed}
      aria-controls="reader-pages"
      aria-label={small ? "الصفحات" : undefined}
      onClick={() => setListed(!listed)}
      className={small ? "app-square" : "rd-tool"}
    >
      <Icon name="pages" size={20} />
      {!small && "الصفحات"}
    </button>
  )
  const near = (small || across >= TWO_FROM) && (
    <button
      type="button"
      data-zoom
      aria-pressed={larger}
      aria-label={small ? (larger ? "الصفحة كاملة" : "تكبير") : undefined}
      onClick={() => zoomAt(page)}
      className={small ? "app-square" : "rd-tool"}
    >
      <Icon name="enlarge" size={20} />
      {!small && (larger ? "صفحتان" : "تكبير")}
    </button>
  )
  const sky = cn("rd-root", small && "rd-small", larger && "rd-larger")

  return (
    // biome-ignore lint/a11y/noStaticElementInteractions: Escape closes what is open, as its own key does.
    <div
      className={sky}
      data-reader={form}
      style={{ "--beside": `${taken}px` } as React.CSSProperties}
      onKeyDown={(event) => {
        if (event.key !== "Escape" || event.defaultPrevented) return
        if (listed) {
          setListed(false)
          pagesKey.current?.focus()
        } else if (opened.length > 0) close()
        else if (larger) zoomAt(page)
      }}
    >
      {activity && reading && (
        <FullScreen
          key={`${video ? "video" : "sheet"} ${activity.id}`}
          view={video ? "video" : "sheet"}
          id={activity.id}
          name={activity.name}
          short={activity.short}
          reading={reading}
          waiting={waiting}
          watermark={me?.watermark_code}
          goOn={goOn}
          onVideo={toVideo}
          onClose={leave}
        />
      )}
      <header className="rd-top">
        <div className="rd-title">
          <Link
            to="/book/$bookId"
            params={{ bookId }}
            aria-label={`رجوع إلى فهرس ${kind}`}
            className={small ? "app-square" : "rd-tool"}
          >
            <Icon name="back" size={20} />
            {!small && "رجوع"}
          </Link>
          <h1 tabIndex={-1}>{title}</h1>
        </div>
        {!small && (
          <div className="rd-middle">
            {field}
            {slot}
          </div>
        )}
        <div className="rd-tools">
          {!small && pages}
          {near}
          <button
            type="button"
            role="switch"
            data-sound
            aria-checked={sound}
            aria-label="صوت قلب الصفحة"
            title="صوت قلب الصفحة"
            onClick={() => setSound(!sound)}
            className="app-square"
          >
            <Icon name={sound ? "sound" : "mute"} size={20} />
          </button>
          <button
            type="button"
            role="switch"
            data-theme-key
            aria-checked={dark}
            aria-label="الوضع الداكن"
            title="الوضع الداكن"
            onClick={() => setLook(dark ? "light" : "dark")}
            className="app-square"
          >
            <Icon name={dark ? "sun" : "moon"} size={20} />
          </button>
        </div>
      </header>
      {((small && !larger) || two) && units.length > 0 && (
        <Legend help={!small && units.some(({ solved }) => solved)} />
      )}
      <main className="rd-stage">
        <div ref={scroller} className="rd-scroll">
          <Spread
            ref={turner}
            page={page}
            two={two}
            width={width}
            height={Math.round(width * ratio)}
            count={count}
            prepared={isPrepared}
            drag={!(small && larger)}
            wish={wish}
            className="rd-spread"
            onTurn={onTurn}
            onView={setView}
            onPull={onPull}
            onPress={(one, event) => {
              if (opened.length > 0) close()
              else if (listed) setListed(false)
              else if (near) zoomAt(one, event.clientX, event.clientY)
            }}
            spine={
              two
                ? ({ right }) => (
                    <Spine
                      key={right}
                      bookId={bookId}
                      right={right}
                      ready={isPrepared}
                      lit={lit}
                    />
                  )
                : undefined
            }
          >
            {(one, isShown, onReady) => (
              <Leaf
                bookId={bookId}
                page={one}
                number={numberOf(one)}
                kind={kind}
                width={width}
                ratio={ratio}
                form={form}
                near={small && larger}
                shown={isShown}
                main={one === page}
                prepared={isPrepared(one)}
                marked={[
                  ...opened.filter((id) => sheetOf(id) === one),
                  ...(sheetOf(lit) === one ? [lit] : []),
                  ...(stayId && sheetOf(stayId) === one ? [stayId] : []),
                ].join()}
                asked={asked && sheetOf(asked.id) === one ? asked : undefined}
                examRuns={!!exam}
                stay={stopped && sheetOf(stopped) === one ? stopped : undefined}
                staying={staying}
                covers={covers}
                cited={cited?.page === one ? cited.picture?.region : undefined}
                watermark={me?.watermark_code}
                actions={actions}
                onReady={onReady}
              />
            )}
          </Spread>
        </div>
        {reading && (isFigure || questions.length > 0) && (
          <Box
            open={isFigure ? [] : questions}
            figure={
              isFigure
                ? { id: figureOf(reading, spotId) ?? spotId, spot: spotId }
                : undefined
            }
            reading={reading}
            shared={{
              reading,
              asked,
              exam,
              ask: (id, what) => {
                setAsked({ id, what })
                if (what === "solution") show([id])
              },
              onOpen: openAt,
            }}
            group={group}
            small={small}
            place={`${width} ${view.right} ${view.page}`}
            onAll={(units) => {
              const ids = units.map(({ id }) => id)
              setAsked(undefined)
              openAt(ids)
              show(ids)
            }}
            onPast={past}
            onClose={close}
          />
        )}
      </main>
      {small ? (
        <>
          <div className="rd-float">{slot}</div>
          <nav aria-label="صفحات الكتاب" className="rd-foot">
            {pages}
            {turnKey(-1, "previous")}
            {field}
            {turnKey(1, "next")}
            <Assistant where="line" />
          </nav>
        </>
      ) : (
        <nav aria-label="صفحات الكتاب" className="contents">
          {turnKey(-1, "previous")}
          {turnKey(1, "next")}
        </nav>
      )}
      {listed && (
        <Drawer
          book={book}
          bookId={bookId}
          parts={partsOfBook(lessons, others, count, numberOf)}
          page={page}
          shown={shown}
          home={home}
          prepared={prepared}
          imageOf={(one) =>
            data?.image_url.replace(/\/\d+\/image$/, `/${one}/image`)
          }
          numberOf={numberOf}
          lessonEnd={lesson?.first_page}
          unreviewed={data?.review_status === "unreviewed"}
          saved={at ? `مكانك محفوظ عند ${spoken(at.short)}` : undefined}
          onGo={(to) => {
            setListed(false)
            pagesKey.current?.focus({ preventScroll: true })
            goTo(to)
          }}
          onClose={() => {
            setListed(false)
            pagesKey.current?.focus()
          }}
        />
      )}
      {hint && !listed && opened.length === 0 && (
        <p data-pull className="rd-pill rd-pull">
          <Icon name="hand" size={20} />
          اسحب طرف الصفحة لتقلبها
        </p>
      )}
      <div role="status">
        {undo ? (
          <div className="rd-pill rd-undo">
            <span>غطّينا خطوات الحل. جرّب، ثم اكشفها خطوة خطوة.</span>
            <button
              type="button"
              onClick={() => {
                setCovers({ ...covers, [undo]: undefined })
                setUndo(undefined)
              }}
            >
              تراجع
            </button>
          </div>
        ) : (
          note && <p className="rd-pill">{note}</p>
        )}
        <span className="sr-only">صفحة {number}</span>
      </div>
    </div>
  )
}

/** «صفحة 107 من 198»: a number written there opens its page. */
function PageField({
  number,
  total,
  onGo,
}: {
  number: string
  total: string
  onGo: (number: string) => boolean
}) {
  const [value, setValue] = useState(number)
  const go = (input: HTMLInputElement) => {
    // Arabic digits are written by some keyboards.
    const wanted = value
      .trim()
      .replace(/[٠-٩]/g, (digit) => String("٠١٢٣٤٥٦٧٨٩".indexOf(digit)))
      .replace(/^0+(?=\d)/, "")
    if (wanted === number || !wanted || !onGo(wanted)) setValue(number)
    input.blur()
  }
  return (
    <form
      className="rd-field"
      onSubmit={(event) => {
        event.preventDefault()
        go(event.currentTarget.elements[0] as HTMLInputElement)
      }}
    >
      <label>
        صفحة
        <input
          type="text"
          inputMode="numeric"
          autoComplete="off"
          maxLength={5}
          aria-label="رقم الصفحة"
          value={value}
          onChange={(event) => setValue(event.target.value)}
          onFocus={(event) => event.target.select()}
          onBlur={() => setValue(number)}
          onKeyDown={(event) => {
            if (event.key !== "Escape") return
            event.stopPropagation()
            event.currentTarget.blur()
          }}
        />
      </label>
      <span>من {total}</span>
    </form>
  )
}

/** An example whose two pages face each other is held by one line in the spine. */
function Spine({
  bookId,
  right,
  ready,
  lit,
}: {
  bookId: string
  right: number
  ready: (page: number) => boolean
  lit: string
}) {
  const both = ready(right) && ready(right + 1)
  const first = usePage(bookId, right, both)
  const second = usePage(bookId, right + 1, both)
  const from = first.model?.examples.find(({ to }) => to)
  const to = second.model?.examples.find(({ root }) => root === from?.root)
  if (!from || !to) return null
  const top = Math.min(...from.units.map(({ box }) => box[1]))
  const bottom = Math.max(
    ...from.units.map(({ box }) => box[3]),
    ...to.units.map(({ box }) => box[3]),
  )
  return (
    <i
      aria-hidden="true"
      data-spine={from.root}
      data-on={lit === from.root || lit === to.id || undefined}
      className="rd-spine"
      style={{
        top: `${100 * top}%`,
        height: `${100 * (bottom - top)}%`,
      }}
    />
  )
}
