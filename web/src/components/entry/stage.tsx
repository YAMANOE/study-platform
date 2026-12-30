import { Link, type LinkProps } from "@tanstack/react-router"
import {
  type CSSProperties,
  memo,
  type ReactNode,
  type Ref,
  useEffect,
  useRef,
} from "react"

import {
  Drawing,
  PAGES,
  type PageId,
  SUBJECTS as SUBJECT_NAMES,
} from "@/components/entry/drawn-pages"
import { Icon } from "@/components/entry/icon"

const COLUMNS: PageId[][] = [
  ["m1", "h1", "e1", "c1"],
  ["a1", "p2", "d2", "b1"],
  ["c2", "i2", "d1", "a2"],
  ["e1", "m2", "i1", "h2"],
  ["p1", "b2", "e2", "p2"],
]

/** The sky with its wall of drawn pages. It stays while the steps change. */
export const Sky = memo(function Sky({ look }: { look: Look }) {
  return (
    <div className={`entry-app ${look}`}>
      <div className="sky" aria-hidden="true">
        <div className="wall">
          {COLUMNS.map((column, index) => (
            <div key={index} className={`col c${index + 1}`}>
              <div className="run">
                {column.map((id) => (
                  <div key={id} className={`pg s-${PAGES[id].subject}`}>
                    <PageHead id={id} />
                    <div className="art">
                      <Drawing id={id} />
                    </div>
                    <div className="q">
                      <span>{PAGES[id].question}</span>
                    </div>
                    <div className="r" />
                  </div>
                ))}
              </div>
            </div>
          ))}
        </div>
        <div className="dusk" />
      </div>
    </div>
  )
})

function PageHead({ id }: { id: PageId }) {
  const { subject, number } = PAGES[id]
  return (
    <div className="hd">
      <span>{SUBJECT_NAMES[subject]}</span>
      <i>{number}</i>
    </div>
  )
}

/** The screen whose section of `entry.css` is on. The sky follows it too. */
export type Look =
  "at-account" | "at-verify" | "at-class" | "at-code" | "at-login"

/** One entry screen over the sky. `state` holds the classes that it answers with. */
export function Stage({
  look,
  ref,
  state,
  children,
}: {
  look: Look
  ref?: Ref<HTMLDivElement>
  state?: Record<string, boolean>
  children: ReactNode
}) {
  const on = Object.entries(state ?? {}).filter(([, yes]) => yes)
  return (
    <div className={`entry-app ${look}`}>
      <div
        ref={ref}
        className={["sky-root", ...on.map(([name]) => name)].join(" ")}
      >
        <div className="cloud cl1" aria-hidden="true" />
        {children}
      </div>
    </div>
  )
}

/** The way back on the right, and the doors to the account on the left. */
export function TopBar({
  back,
  backText,
  children,
}: {
  back: LinkProps["to"]
  backText: string
  children: ReactNode
}) {
  return (
    <header className="bar-top">
      <Link className="lnk" to={back}>
        <Icon of="back" />
        {backText}
      </Link>
      {children}
    </header>
  )
}

export function LoginDoor() {
  return (
    <Link className="lnk ul" to="/login">
      تسجيل دخول
    </Link>
  )
}

/** The four steps of creating an account. Their names are only here. */
const JOURNEY = ["الحساب", "تأكيد الرقم", "صفّك", "رمز الاستعادة"]

/** `done` is how much of the current step is filled, from 0 to 1. */
export function Steps({ now, done }: { now: number; done: number }) {
  const progress = { "--p": Math.max(0.12, done) } as CSSProperties
  return (
    <ol className="stp" aria-label="خطوات إنشاء الحساب">
      {JOURNEY.map((name, index) => {
        const step = index + 1
        if (step !== now)
          return (
            <li key={name} className={step < now ? "was" : undefined}>
              {name}
            </li>
          )
        return (
          <li key={name} className="now" aria-current="step" style={progress}>
            <span>
              الخطوة {step} من{"\u00a0"}
              {JOURNEY.length}: {name}
            </span>
          </li>
        )
      })}
    </ol>
  )
}

/** Whether an entry screen was open before this one. */
let moved = false
export function useAsFirstScreen() {
  useEffect(() => {
    moved = true
  }, [])
}

/**
 * The title of a step. Coming from another step the focus goes to it, so that
 * a screen reader says where the student is; on a first visit nothing moves.
 */
export function StepTitle({ children }: { children: ReactNode }) {
  const title = useRef<HTMLHeadingElement>(null)
  useEffect(() => {
    if (moved) {
      window.scrollTo(0, 0)
      title.current?.focus({ preventScroll: true })
    }
    moved = true
  }, [])
  return (
    <h1 ref={title} tabIndex={-1}>
      {children}
    </h1>
  )
}

/**
 * The main button. At rest it lies flat in the sky and can still be pressed:
 * then the screen says what is missing. `busy` is what it says while it works.
 */
export function GoButton({
  ready,
  busy,
  children,
}: {
  ready: boolean
  busy?: string | false
  children: ReactNode
}) {
  return (
    <div className="go-in">
      <button
        type="submit"
        className={`go${ready ? "" : " rest"}${busy ? " working" : ""}`}
        aria-disabled={!!busy}
      >
        {busy ? (
          <>
            <Icon of="wait" size={26} />
            {busy}
          </>
        ) : (
          children
        )}
      </button>
    </div>
  )
}

/** For what belongs to no single field. Always there, so that it is announced. */
export function FormProblem({ children }: { children?: string }) {
  return (
    <div role="alert" className="problem">
      {children && <p className="msg err on">{children}</p>}
    </div>
  )
}
