import {
  type CSSProperties,
  type ReactNode,
  type RefObject,
  useEffect,
  useRef,
  useState,
} from "react"

import {
  NameOnLine,
  PageQuestion,
  PageTop,
  Tangent,
} from "@/components/entry/book-page"
import { Ltr, SUBJECTS, type SubjectKey } from "@/components/entry/drawn-pages"
import { calm, useLean, useTimers } from "@/components/entry/motion"

/** The subjects every student shares: `[subject, height, width]`. */
const BOOKS: [SubjectKey, number, number][] = [
  ["m", 252, 64],
  ["a", 228, 58],
  ["i", 264, 62],
  ["h", 236, 58],
  ["e", 246, 60],
]

/**
 * What the last three books carry between them: one picture and one title. It
 * names a field and never a subject, because the study plan decides those.
 */
type Face = "health" | "stem" | "human" | "business" | "g11" | "open"
const FACES: Record<Face, { title: ReactNode; art: ReactNode }> = {
  health: {
    title: "الحقل الصحي",
    art: <path d="M0 60H46L58 60L68 32L84 92L98 14L112 76L122 60H190" />,
  },
  stem: {
    title: "العلوم والتكنولوجيا والهندسة",
    art: (
      <>
        <circle
          cx="95"
          cy="58"
          r="42"
          strokeWidth="13"
          strokeDasharray="16.490 16.490"
        />
        <circle cx="95" cy="58" r="33" />
        <circle cx="95" cy="58" r="11" />
        <path d="M0 58H40M150 58H190" />
      </>
    ),
  },
  human: {
    title: "العلوم الإنسانية والاجتماعية",
    art: (
      <path d="M0 106H190M0 18H190M12 106V58a20 20 0 0 1 40 0V106M75 106V58a20 20 0 0 1 40 0V106M138 106V58a20 20 0 0 1 40 0V106" />
    ),
  },
  business: {
    title: "حقل الأعمال",
    art: (
      <>
        <path d="M18 106V34H46V106M81 106V56H109V106M144 106V78H172V106M0 106H190" />
        <path d="M158 56L95 34L32 10M50 8L31 9L40 26" />
      </>
    ),
  },
  g11: {
    title: (
      <>
        باقي مواد
        <br />
        الحادي عشر
      </>
    ),
    art: (
      <path d="M95 34C70 16 36 16 10 26V98C36 88 70 88 95 106C120 88 154 88 180 98V26C154 16 120 16 95 34V106" />
    ),
  },
  open: {
    title: "كتب حقلك",
    art: (
      <>
        <circle cx="95" cy="60" r="38" strokeDasharray="3 9" />
        <path d="M95 44V76M79 60H111" />
      </>
    ),
  },
}

const STUDY_PLAN = (
  <>
    نسخة الخطة الدراسية: <Ltr>2026/2027</Ltr>
  </>
)

export function StudyPlanEdition({ className }: { className: string }) {
  return (
    <span className={`plan ${className}`}>
      <span>{STUDY_PLAN}</span>
    </span>
  )
}

/** The student's shelf: the page first, then the books of the grade fall on it. */
export function Shelf({
  area,
  name,
  grade,
  field,
}: {
  area: RefObject<HTMLElement | null>
  name: string
  grade: "" | "11" | "12"
  field: string
}) {
  // A field that has no picture yet keeps the open one.
  const face =
    grade === "12" ? (field in FACES ? (field as Face) : "open") : "g11"
  const tilt = useLean(area, 2.5, 1.5)
  return (
    <aside className="rf">
      <div className="dawn" aria-hidden="true" />
      <p className="line" aria-live="polite">
        <span className="l0">رفّك بانتظار صفّك.</span>
        <span className="l1">باقي كتب حقلك.</span>
        <span className="l2">وصلت كتبك.</span>
        <span className="l3">رفّك جاهز.</span>
      </p>
      <p className="cap">رسم للتوضيح. موادك تأتي حسب خطتك الدراسية.</p>
      <div className="stage">
        <div className="tilt" aria-hidden="true" ref={tilt}>
          <div className="sheet s-m">
            <PageTop
              head="band"
              title="t"
              name={<NameOnLine name={name} room={12} least={0.42} words />}
              grade={
                <>
                  <bdi className="w11">الحادي عشر</bdi>
                  <bdi className="w12">الثاني عشر</bdi>
                </>
              }
            />
            <Tangent />
            <PageQuestion />
            <div className="lines" />
          </div>
          <div className="row">
            {BOOKS.map(([subject, height, width], index) => (
              <div
                key={subject}
                className={`bk s-${subject}`}
                style={
                  { "--i": index, "--h": height, "--w": width } as CSSProperties
                }
              >
                <div className="hp">
                  <span>{SUBJECTS[subject]}</span>
                </div>
              </div>
            ))}
            <div className="set">
              {[0, 1, 2].map((index) => (
                <Spine key={index} index={index} face={face} shown={!!grade} />
              ))}
            </div>
          </div>
        </div>
        <div className="shelf">
          <span className="own" aria-hidden="true">
            رفّ <bdi>{name}</bdi>
          </span>
          <StudyPlanEdition className="only-w" />
        </div>
      </div>
    </aside>
  )
}

const TURN_MS = 320

/** One of the three: a window on the same picture. It turns to a new one. */
function Spine({
  index,
  face,
  shown,
}: {
  index: number
  face: Face
  shown: boolean
}) {
  const window = useRef<HTMLDivElement>(null)
  const { after, stop } = useTimers()
  const [front, setFront] = useState(face)
  const wasShown = useRef(shown)

  // biome-ignore lint/correctness/useExhaustiveDependencies: only another face turns it
  useEffect(() => {
    const turns = wasShown.current && !calm()
    wasShown.current = shown
    if (!turns) return setFront(face)
    if (face === front) return
    const delay = index * 90
    window.current?.animate(
      [
        { transform: "none" },
        { transform: "scaleX(0.02)" },
        { transform: "none" },
      ],
      { duration: TURN_MS, delay, easing: "cubic-bezier(.45,0,.55,1)" },
    )
    // The picture changes at the thin moment.
    const timer = after(delay + TURN_MS / 2, () => setFront(face))
    return () => stop(timer)
  }, [face, shown])

  return (
    <div
      className="bk st"
      style={{ "--i": 5 + index, "--n": index } as CSSProperties}
    >
      <div className="hp">
        <div className="fl" data-f={front} ref={window}>
          {Object.entries(FACES).map(([key, { title, art }]) => (
            <div key={key} className={`fc fc-${key}`}>
              <svg aria-hidden="true" viewBox="0 0 190 116">
                {art}
              </svg>
              <p>{title}</p>
            </div>
          ))}
        </div>
      </div>
    </div>
  )
}
