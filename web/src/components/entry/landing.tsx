import { Link } from "@tanstack/react-router"
import {
  type RefObject,
  useEffect,
  useLayoutEffect,
  useRef,
  useState,
} from "react"

import {
  Drawing,
  Ltr,
  PAGES,
  type PageId,
  SUBJECTS,
} from "@/components/entry/drawn-pages"
import { calm, usePointerLean } from "@/components/entry/motion"
import { SIGNS } from "@/components/entry/pen-signs"
import { useAsFirstScreen } from "@/components/entry/stage"
import { usePageTitle } from "@/lib/use-page-title"

/** Stays until the owner decides the name. */
const PLATFORM = "[اسم المنصة]"

/** `/` for a visitor: short, and one question to press (docs/plan/31). */
export function Landing() {
  usePageTitle("الصفحة الرئيسية")
  useAsFirstScreen()
  return (
    <div className="entry at-landing">
      <Hero />
      <main>
        <Trial />
      </main>
      <Evening />
    </div>
  )
}

/** Loops rest while the part is off the screen. */
function useSeen(part: RefObject<HTMLElement | null>) {
  const [seen, setSeen] = useState(true)
  useEffect(() => {
    if (!part.current) return
    const watch = new IntersectionObserver(([entry]) =>
      setSeen(entry.isIntersecting),
    )
    watch.observe(part.current)
    return () => watch.disconnect()
  }, [part])
  return seen
}

/** Waits folded when it is below the first screen, and opens when it is reached. */
function useArrival(part: RefObject<HTMLElement | null>) {
  const [folded, setFolded] = useState(false)
  useLayoutEffect(() => {
    const element = part.current
    if (!element || calm()) return
    if (element.getBoundingClientRect().top < innerHeight * 0.78) return
    setFolded(true)
    const watch = new IntersectionObserver(
      ([entry]) => {
        // Also when a jump went past it.
        if (!entry.isIntersecting && entry.boundingClientRect.top > 0) return
        setFolded(false)
        watch.disconnect()
      },
      { rootMargin: "0px 0px -22% 0px" },
    )
    watch.observe(element)
    return () => watch.disconnect()
  }, [part])
  return folded
}

const COLUMNS: PageId[][] = [
  ["m1", "h1", "e1", "c1"],
  ["a1", "p2", "d2", "i2"],
  ["b1", "m1", "d1", "c1"],
  ["a2", "c2", "i1", "h2"],
  ["p1", "b2", "e2", "m2"],
]
const MIDDLE = 2
/** The phone shows one column, which moves up and down by a page. */
const PAGE_STEP = 352
const oneColumn = () => innerWidth <= 1000

function Hero() {
  const hero = useRef<HTMLElement>(null)
  const library = useRef<HTMLDivElement>(null)
  const seen = useSeen(hero)
  usePointerLean(hero, (x, y) => {
    if (library.current)
      library.current.style.transform = `rotateZ(-3deg) rotateX(${(-y * 3).toFixed(3)}deg) rotateY(${(x * 5).toFixed(3)}deg)`
  })
  const { awake, wake } = useWakingPages(hero, seen)
  const [column, row] = awake.split("-").map(Number)
  const feed =
    column === MIDDLE && oneColumn()
      ? { transform: `translateY(${532 - row * PAGE_STEP}px)` }
      : undefined

  return (
    <section ref={hero} className={seen ? "hero nite" : "hero nite off"}>
      <div className="wall" aria-hidden="true">
        <div className="cyl" ref={library}>
          <div className="sway">
            {COLUMNS.map((pages, index) => (
              <div key={index} className={`col c${index + 1}`}>
                <div
                  className="run"
                  style={index === MIDDLE ? feed : undefined}
                >
                  {pages.map((id, at) => (
                    <WallPage
                      key={id}
                      id={id}
                      place={`${index}-${at}`}
                      awake={awake === `${index}-${at}`}
                      onPress={() => wake(`${index}-${at}`, 7000)}
                    />
                  ))}
                </div>
              </div>
            ))}
          </div>
        </div>
      </div>
      <div className="veil" />
      <div className="cloud" />
      <header className="wrap head">
        <span className="brand">{PLATFORM}</span>
        <div className="doors">
          <Link className="lnk ul" to="/login">
            تسجيل دخول
          </Link>
          <Link className="lnk hbtn" to="/signup">
            إنشاء حساب
          </Link>
        </div>
      </header>
      <div className="copy">
        <h1>
          <span>هذا كتابك.</span> <span>اضغط على أي{"\u00a0"}سؤال.</span>
        </h1>
        <p className="promise">
          صفحات الكتاب الأصلية للصف الحادي عشر والثاني عشر في الأردن، وعلى كل
          سؤال تلميحان وحل.
        </p>
        <div className="calls">
          <SignupKey>أنشئ حسابًا</SignupKey>
          <a className="lnk ul" href="#try">
            جرّب سؤالًا
          </a>
        </div>
      </div>
    </section>
  )
}

/** The blue key always means one thing: create an account. */
function SignupKey({ children }: { children: string }) {
  return (
    <span className="key">
      <span className="halo" aria-hidden="true" />
      <Link className="go" to="/signup">
        {children}
      </Link>
    </span>
  )
}

function WallPage({
  id,
  place,
  awake,
  onPress,
}: {
  id: PageId
  place: string
  awake: boolean
  onPress: () => void
}) {
  const { subject, number, question, hint, answer } = PAGES[id]
  return (
    // biome-ignore lint/a11y/noStaticElementInteractions: the wall is a drawing, and the question under it can be pressed by everyone
    // biome-ignore lint/a11y/useKeyWithClickEvents: as above
    <div
      className={`pg s-${subject}${awake ? " on" : ""}`}
      data-place={place}
      onClick={onPress}
    >
      <div className="hd" data-n={number}>
        {SUBJECTS[subject]}
      </div>
      <Drawing id={id} />
      <div className="q">{question}</div>
      <div className="h">{hint}</div>
      <div className="a">{answer}</div>
    </div>
  )
}

const AWAKE_MS = 4600

/** One page of the wall wakes, answers and sleeps, then another one. */
function useWakingPages(hero: RefObject<HTMLElement | null>, seen: boolean) {
  const [awake, setAwake] = useState(() =>
    oneColumn() ? `${MIDDLE}-2` : "4-1",
  )
  const visible = useRef(seen)
  visible.current = seen
  const press = useRef<(place: string, hold: number) => void>(() => {})

  useEffect(() => {
    const element = hero.current
    if (!element) return
    let now = oneColumn() ? `${MIDDLE}-2` : "4-1"
    let side = 1
    let direction = 1
    let timer = 0
    const later = (ms: number, work: () => void) => {
      clearTimeout(timer)
      timer = window.setTimeout(work, ms)
    }
    const wake = (place: string, hold: number) => {
      // On a wide screen the words of the page stand over the middle column.
      if (!oneColumn() && place.startsWith(`${MIDDLE}-`)) return
      now = place
      setAwake(place)
      if (!calm()) later(hold, next)
    }
    const next = () => {
      if (calm()) return
      if (!visible.current || document.hidden) return later(500, next)
      if (oneColumn()) {
        const [column, row] = now.split("-").map(Number)
        const from = column === MIDDLE ? row : 2
        if (from + direction > 3 || from + direction < 1) direction = -direction
        return wake(`${MIDDLE}-${from + direction}`, AWAKE_MS)
      }
      const best = bestPage(element, now, side)
      side = -side
      if (best) wake(best, AWAKE_MS)
      else later(700, next)
    }
    press.current = wake
    if (!calm()) later(oneColumn() ? AWAKE_MS : 3200, next)
    const motion = matchMedia("(prefers-reduced-motion: reduce)")
    motion.addEventListener("change", next)
    return () => {
      clearTimeout(timer)
      motion.removeEventListener("change", next)
    }
  }, [hero])

  return {
    awake,
    wake: (place: string, hold: number) => press.current(place, hold),
  }
}

/** The page nearest the middle of the height, whole, and beside the words. */
function bestPage(hero: HTMLElement, now: string, side: number) {
  const area = hero.getBoundingClientRect()
  const middle = area.width / 2
  let best: string | undefined
  let score = Number.POSITIVE_INFINITY
  for (const page of hero.querySelectorAll<HTMLElement>(".pg")) {
    const box = page.getBoundingClientRect()
    const place = page.dataset.place
    if (!box.width || !place || place === now) continue
    const x = box.left + box.width / 2 - area.left - middle
    const y = (box.top + box.height / 2 - area.top) / area.height
    const hidden = Math.abs(x) < Math.min(390, middle * 0.6)
    const cut = Math.abs(x) + box.width * 0.36 > middle
    const off = Math.abs(y - 0.5)
    if (hidden || cut || off >= 0.26) continue
    const mark = off + (Math.sign(x) !== side ? 0.16 : 0)
    if (mark < score) {
      score = mark
      best = place
    }
  }
  return best
}

/** The solution as one stroke a line. It is drawn out of focus on purpose. */
const SOLUTION = ["f'(x) = 2x - 4", "f'(3) = 2(3) - 4", "f'(3) = 2"].map(
  (text, index) => {
    let at = 0
    let line = ""
    for (const sign of text) {
      const [advance, path] = SIGNS[sign]
      line += path.replace(
        /(-?[\d.]+) (-?[\d.]+)/g,
        (_, x, y) =>
          `${(at + Number(x)).toFixed(1)} ${(2 + index * 40 + Number(y)).toFixed(1)}`,
      )
      at += advance
    }
    return line
  },
)

function Chalk({ near }: { near?: boolean }) {
  return (
    <svg
      className={near ? "chalk near" : "chalk"}
      aria-hidden="true"
      viewBox="0 0 330 116"
    >
      {SOLUTION.map((line) => (
        <path key={line} d={line} />
      ))}
    </svg>
  )
}

/** Not asked yet, the first hint, and the gate by the button that opened it. */
type Asked = "0" | "1" | "g2" | "g3"

/** One question to press. The first hint is free, and the next thing is the gate. */
function Trial() {
  const part = useRef<HTMLElement>(null)
  const book = useRef<HTMLDivElement>(null)
  const solution = useRef<HTMLDivElement>(null)
  const gate = useRef<HTMLHeadingElement>(null)
  const tangent = useRef<SVGPathElement>(null)
  const seen = useSeen(part)
  const folded = useArrival(book)
  const [asked, setAsked] = useState<Asked>("0")
  const open = asked.startsWith("g")

  const showSolution = () => {
    const bottom = solution.current?.getBoundingClientRect().bottom ?? 0
    const over = bottom + 16 - innerHeight
    if (over > 0)
      window.scrollBy({ top: over, behavior: calm() ? "auto" : "smooth" })
  }
  const askQuestion = () => {
    setAsked("1")
    if (asked !== "0") return
    showSolution()
    if (!calm())
      tangent.current?.animate(
        [{ strokeDashoffset: 1.04 }, { strokeDashoffset: 0 }],
        { duration: 900, easing: "cubic-bezier(.4,.1,.3,1)" },
      )
  }
  const openGate = (which: "g2" | "g3") => () => setAsked(which)
  // The gate can take the focus only once it is there to be seen.
  // biome-ignore lint/correctness/useExhaustiveDependencies: when the gate opens
  useEffect(() => {
    if (!open) return
    gate.current?.focus({ preventScroll: true })
    showSolution()
  }, [open])

  return (
    <section
      ref={part}
      id="try"
      className={["play s-m", open && "open", !seen && "off"]
        .filter(Boolean)
        .join(" ")}
    >
      <div className="wrap">
        <h2>جرّب هذا السؤال. أول تلميح علينا.</h2>
        <div className="book" ref={book} data-step={asked}>
          <div className="spread">
            <div className="leaf lr">
              <div className="hd" data-n="104">
                الرياضيات: ميل المماس
              </div>
              <p className="tale">
                المماس يلامس المنحنى عند نقطة واحدة قريبة منها، وميله يخبرنا كم
                يتغيّر الاقتران هناك.
              </p>
              <svg
                className="graph"
                role="img"
                aria-label="منحنى ومماسه عند نقطة"
                viewBox="0 0 176 150"
              >
                <path className="g" d="M8 65H170M36.2 6V146" />
                <path
                  className="k"
                  d="M28.1 21.5L36.2 46Q90.2 198 144.2 46L153.6 17.1"
                />
                <path
                  ref={tangent}
                  className="v tan"
                  pathLength={1}
                  d="M88.8 142.9L171.2 27"
                />
                <path className="g" strokeDasharray="3 4" d="M117.2 65V103" />
                <circle className="n" cx="117.2" cy="103" r="5" />
              </svg>
              <p className="cap">الصفحة مرسومة للتوضيح، وليست من كتاب.</p>
            </div>
            <div className={folded ? "leaf lq arm" : "leaf lq"}>
              <div className="hd" data-n="105">
                أسئلة الدرس
              </div>
              <button
                type="button"
                className="ask"
                aria-expanded={asked !== "0"}
                onClick={askQuestion}
              >
                <span className="no" aria-hidden="true">
                  2
                </span>
                <span>
                  إذا كان{" "}
                  <Ltr>
                    f(x) = x<sup>2</sup> − 4x + 1
                  </Ltr>
                  ، فجد ميل المماس عند <Ltr>x = 3</Ltr>
                </span>
              </button>
              <div className="hint" aria-live="polite">
                <p className="h0">اضغط على السؤال، ويفتح التلميح هنا.</p>
                <p className="h1">
                  <b>تلميح 1</b>ميل المماس هو المشتقة عند النقطة. ابدأ باشتقاق{" "}
                  <Ltr>f(x)</Ltr>
                </p>
              </div>
              <div className="sol" ref={solution}>
                <Chalk />
                <Chalk near />
                <div className="rest">
                  <b>الحل</b>
                  <button
                    type="button"
                    className="soft"
                    onClick={openGate("g2")}
                  >
                    أعطني التلميح الثاني
                  </button>
                  <button
                    type="button"
                    className="soft"
                    onClick={openGate("g3")}
                  >
                    إظهار الحل
                  </button>
                </div>
                <div className="gate nite">
                  <h3 ref={gate} tabIndex={-1}>
                    <span className="w3">
                      <span>الحل قدّامك.</span> <span>خطوة وحدة ويوضح.</span>
                    </span>
                    <span className="w2">التلميح الثاني جاهز، والحل بعده.</span>
                  </h3>
                  <p>حساب مجاني يفتح لك التلميح الثاني والحل وفيديو شرحه.</p>
                  <div className="do">
                    <SignupKey>أنشئ حسابًا وشوف الحل</SignupKey>
                    <Link className="lnk ul" to="/login">
                      عندي حساب
                    </Link>
                  </div>
                </div>
              </div>
            </div>
          </div>
        </div>
      </div>
    </section>
  )
}

const FOOTER = [
  ["plans", "الباقات"],
  ["guardian", "لولي الأمر"],
  ["school", "للمدارس"],
  ["privacy", "سياسة الخصوصية"],
  ["terms", "الشروط"],
] as const

function Evening() {
  const shelf = useRef<HTMLDivElement>(null)
  const folded = useArrival(shelf)
  return (
    <div className="eve nite">
      <section className="wrap end">
        <div className="say">
          <h2>أول سؤال بانتظارك.</h2>
          <p className="promise">كل مواد صفك هنا، وكل مادة بكتابها.</p>
          <div className="calls">
            <Link className="go" to="/signup">
              أنشئ حسابًا
            </Link>
            <div className="doors">
              <Link className="lnk ul" to="/login">
                عندي حساب
              </Link>
              <Link className="lnk" to="/soon/$door" params={{ door: "code" }}>
                معي رمز تفعيل
              </Link>
            </div>
          </div>
        </div>
        <div
          className={folded ? "shelf arm" : "shelf"}
          ref={shelf}
          aria-hidden="true"
        >
          {Object.entries(SUBJECTS).map(([key, name]) => (
            <span key={key} className={`sp s-${key}`}>
              {name}
            </span>
          ))}
        </div>
      </section>
      <footer className="foot">
        <div className="wrap">
          <span className="brand">{PLATFORM}</span>
          <nav aria-label="روابط الصفحة">
            {FOOTER.map(([door, name]) => (
              <Link
                key={door}
                className="lnk"
                to="/soon/$door"
                params={{ door }}
              >
                {name}
              </Link>
            ))}
          </nav>
        </div>
      </footer>
    </div>
  )
}
