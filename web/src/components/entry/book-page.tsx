import {
  type CSSProperties,
  type ReactNode,
  useLayoutEffect,
  useRef,
} from "react"

import { Ltr } from "@/components/entry/drawn-pages"

/**
 * The student's page of the book, number 105. It fills in with what is typed
 * in the forms. The words are the same everywhere; `head` and `title` are the
 * names of its two top parts in the styles.
 */
export function PageTop({
  head,
  title,
  name,
  grade,
}: {
  head: "band" | "lh"
  title: "t" | "lt"
  name: ReactNode
  grade?: ReactNode
}) {
  return (
    <div className={head}>
      <div className={title}>
        <span>
          الرياضيات: <span style={{ fontWeight: 500 }}>ميل المماس</span>
        </span>
        <i>105</i>
      </div>
      <div className="who">
        <span>الاسم</span>
        <u className="nm">{name}</u>
        <span>الصف</span>
        <u className="gr">{grade}</u>
      </div>
    </div>
  )
}

/** The drawing of the page. Its tangent is one stroke that can be drawn. */
export function Tangent() {
  return (
    <div className="art">
      <svg aria-hidden="true" viewBox="0 0 176 150">
        <path className="g" d="M8 65H170M36.2 6V146" />
        <path
          className="k"
          d="M28.1 21.5L36.2 46Q90.2 198 144.2 46L153.6 17.1"
        />
        <path className="v" pathLength={1} d="M88.8 142.9L171.2 27" />
        <path className="g" strokeDasharray="3 4" d="M117.2 65V103" />
        <circle className="n" cx="117.2" cy="103" r="5" />
      </svg>
    </div>
  )
}

/** The question. `fill` is how much of it is coloured, from 0 to 1. */
export function PageQuestion({ fill }: { fill?: number }) {
  const style =
    fill === undefined ? undefined : ({ "--h": fill } as CSSProperties)
  return (
    <div className="ask" style={style}>
      <span className="no">1</span>
      <span>
        إذا كان{" "}
        <Ltr>
          f(x) = x<sup>2</sup> − 4x + 1
        </Ltr>
        ، فجد ميل المماس عند <Ltr>x = 3</Ltr>
      </span>
    </div>
  )
}

export const PAGE_CAPTION = "صفحة مرسومة للتوضيح، وليست من كتاب."

/** The page lying on the desk of the code and log-in screens. */
export function Leaf({
  name,
  grade,
  ribbon,
}: {
  name: ReactNode
  grade?: ReactNode
  ribbon?: boolean
}) {
  return (
    <div className="leaf-w">
      {ribbon && (
        <svg
          className="ribbon"
          aria-hidden="true"
          width="40"
          height="94"
          viewBox="0 0 40 94"
        >
          <path d="M0 0H40V94L20 78L0 94Z" fill="#146EE2" />
          <path d="M0 0H7V88.400L0 94Z" fill="#0C4A9C" />
        </svg>
      )}
      <div className="leaf s-m">
        <PageTop head="lh" title="lt" name={name} grade={grade} />
        <Tangent />
        <PageQuestion />
        <div className="lines" />
        <p className="cap">{PAGE_CAPTION}</p>
        <div className="night" />
      </div>
    </div>
  )
}

/** Words that a first name does not end with: the next one belongs to it. */
const JOINED = /^(أبو|ابو|أبي|بن|ابن|عبد)$/

/**
 * A name on the dotted line, made smaller when it is long. With `words` a full
 * name keeps as many of its first words as stay readable.
 */
export function NameOnLine({
  name,
  room,
  least = 0,
  words = false,
}: {
  name: string
  /** What of the line is not for the name, in pixels. */
  room: number
  /** The smallest it may become. */
  least?: number
  words?: boolean
}) {
  const line = useRef<HTMLElement>(null)
  useLayoutEffect(() => {
    const element = line.current
    if (!element) return
    const fit = () => {
      const space = (element.parentElement?.clientWidth ?? 0) - room
      element.style.setProperty("--fit", "1")
      element.textContent = name
      let size = Math.min(1, space / Math.max(1, element.scrollWidth))
      if (words) {
        const parts = name.split(" ")
        const fewest = parts[0] === "عبد" ? 2 : 1
        for (let count = parts.length - 1; count >= fewest; count--) {
          const cut = JOINED.test(parts[count])
          if (size >= 0.62 && !cut) break
          element.textContent = parts.slice(0, count).join(" ")
          size = Math.min(1, space / Math.max(1, element.scrollWidth))
        }
      }
      element.style.setProperty("--fit", Math.max(least, size).toFixed(3))
    }
    fit()
    const watch = new ResizeObserver(fit)
    if (element.parentElement) watch.observe(element.parentElement)
    // The first measure may be of the font that was there before ours.
    document.fonts.addEventListener("loadingdone", fit)
    return () => {
      watch.disconnect()
      document.fonts.removeEventListener("loadingdone", fit)
    }
  }, [name, room, least, words])
  // Filled in by the effect alone.
  return <bdi ref={line} dir="auto" />
}
