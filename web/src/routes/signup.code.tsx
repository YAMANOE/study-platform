import { useQuery, useQueryClient } from "@tanstack/react-query"
import { createFileRoute, useNavigate } from "@tanstack/react-router"
import {
  type CSSProperties,
  type FormEvent,
  useEffect,
  useRef,
  useState,
} from "react"

import { Leaf, NameOnLine } from "@/components/entry/book-page"
import { Icon } from "@/components/entry/icon"
import { calm, useTimers } from "@/components/entry/motion"
import { Ink, inkWidth, Pen } from "@/components/entry/pen"
import { eraseInk, scribe } from "@/components/entry/scribe"
import { GoButton, Stage, Steps, StepTitle } from "@/components/entry/stage"
import { meQuery, newCodeQuery } from "@/lib/student"
import { usePageTitle } from "@/lib/use-page-title"

export const Route = createFileRoute("/signup/code")({ component: CodeStep })

const GRADES: Record<number, string> = { 11: "الحادي عشر", 12: "الثاني عشر" }
/** Of one sign of the code, as on the board. */
const CELL = 27

/** Copies what is on the page itself, for browsers that refuse the clipboard. */
function copyFrom(element: HTMLElement) {
  const selection = getSelection()
  const range = document.createRange()
  range.selectNodeContents(element)
  selection?.removeAllRanges()
  selection?.addRange(range)
  let copied = false
  try {
    copied = document.execCommand("copy")
  } catch {
    copied = false
  }
  selection?.removeAllRanges()
  return copied
}

/** Step 4 of 4: the recovery code, written once and shown this once (D158). */
function CodeStep() {
  usePageTitle("رمز الاستعادة")
  const navigate = useNavigate()
  const queryClient = useQueryClient()
  const { data: me } = useQuery(meQuery)
  const { data: fresh } = useQuery(newCodeQuery)
  // It is forgotten on the way out, while this page is still on the screen.
  const [code] = useState(fresh ?? "")
  const groups = code.replace(/[^A-Za-z0-9]/g, "").match(/.{1,4}/g) ?? []

  const strip = useRef<HTMLDivElement>(null)
  const pen = useRef<SVGSVGElement>(null)
  const text = useRef<HTMLSpanElement>(null)
  const tick = useRef<HTMLInputElement>(null)
  const finish = useRef(() => {})
  const { after, stop } = useTimers()
  const [writing, setWriting] = useState(false)
  const [kept, setKept] = useState(false)
  const [missed, setMissed] = useState(false)
  const [copied, setCopied] = useState<boolean>()
  const fading = useRef<number>(undefined)

  useEffect(() => {
    const nib = pen.current
    const strokes = [
      ...(strip.current?.querySelectorAll<SVGPathElement>(".code .hw") ?? []),
    ]
    if (!nib || strokes.length === 0 || calm()) return
    eraseInk(strokes)
    let hand: ReturnType<typeof scribe> | undefined
    const begin = () => {
      if (hand) return
      setWriting(true)
      hand = scribe(strokes, nib, 330, () => setWriting(false))
    }
    finish.current = () => {
      begin()
      hand?.finish()
    }
    const start = setTimeout(begin, 620)
    return () => {
      clearTimeout(start)
      hand?.cancel()
      finish.current = () => {}
    }
  }, [])

  const copy = async () => {
    finish.current()
    let done = await navigator.clipboard
      ?.writeText(code)
      .then(() => true)
      .catch(() => false)
    if (!done && text.current) done = copyFrom(text.current)
    stop(fading.current)
    setCopied(undefined)
    // The word is said, and the marker drawn, again at every press.
    requestAnimationFrame(() => setCopied(!!done))
    fading.current = after(2600, () => setCopied(undefined))
  }

  const submit = async (event: FormEvent) => {
    event.preventDefault()
    if (!kept) {
      setMissed(true)
      tick.current?.focus()
      return
    }
    queryClient.setQueryData(newCodeQuery.queryKey, null)
    await navigate({ to: "/plan/consent", replace: true })
  }

  const username = me?.username ?? ""
  return (
    <Stage
      look="at-code"
      state={{
        ready: kept,
        copied: copied === true,
        nocopy: copied === false,
      }}
    >
      <main className="keep">
        <form noValidate onSubmit={submit}>
          <section className="tell">
            <Steps now={4} done={kept ? 1 : 0.5} />
            <StepTitle>احتفظ برمز الاستعادة</StepTitle>
            <p>
              تستخدمه فقط إذا نسيت كلمة{"\u00a0"}المرور، ولا تحتاجه في الدخول
              المعتاد.
            </p>
          </section>
          <div className="book" aria-hidden="true">
            <div className="dawn" />
            <Leaf
              name={<NameOnLine name={me?.name ?? ""} room={12} words />}
              grade={GRADES[me?.grade ?? 0]}
            />
          </div>
          <section
            className="strip"
            aria-label="رمز الاستعادة"
            ref={strip}
            // Touching it never makes anyone wait for the pen.
            onPointerDown={() => finish.current()}
          >
            <div className="pull">
              <div className="paper squared" />
              <div className={username.length > 9 ? "row long" : "row"}>
                <div className="own">
                  <span>اسم المستخدم</span>
                  <span className="sr" dir="ltr">
                    {username}
                  </span>
                  <span
                    className="uname"
                    data-ink=""
                    aria-hidden="true"
                    style={{ "--wide": inkWidth(username) } as CSSProperties}
                  >
                    <svg
                      aria-hidden="true"
                      viewBox={`0 0 ${inkWidth(username)} 37`}
                    >
                      <Ink text={username} />
                    </svg>
                  </span>
                </div>
                <button type="button" className="copy" onClick={copy}>
                  <span className="a">
                    <Icon of="copy" />
                    انسخ الرمز
                  </span>
                  <span className="b">
                    <Icon of="done" />
                    نُسخ الرمز
                  </span>
                  <span className="c">اكتبه بيدك</span>
                </button>
              </div>
              <div className="code" aria-hidden="true" dir="ltr">
                {groups.map((group, index) => (
                  <span key={index} className="grp" data-ink="">
                    <svg aria-hidden="true" viewBox={`0 0 ${CELL * 4} 32`}>
                      <Ink text={group} y={1} cell={CELL} />
                    </svg>
                  </span>
                ))}
                <PenWhile on={writing} pen={pen} />
              </div>
              <span className="sr" dir="ltr" data-code="" ref={text}>
                {code}
              </span>
              <span className="sr" role="status">
                {copied === true && "نُسخ الرمز"}
                {copied === false && "لم يُنسخ الرمز. اكتبه بيدك."}
              </span>
            </div>
          </section>
          <section className="do">
            <p className="big">اكتب اسم المستخدم والرمز على ورقة.</p>
            <p>
              الرمز يظهر هنا مرة واحدة. احتفظ بالورقة في مكان آمن خارج هذا
              الجهاز. إذا ضاع، تستبدله من إعدادات حسابك.
            </p>
            <label className={missed ? "did missed" : "did"}>
              <input
                ref={tick}
                type="checkbox"
                id="kept"
                name="kept"
                aria-describedby="kept-say"
                checked={kept}
                onChange={(event) => {
                  finish.current()
                  setMissed(false)
                  setKept(event.target.checked)
                }}
              />
              <span className="sq" aria-hidden="true">
                <svg aria-hidden="true" viewBox="0 0 40 40">
                  <path
                    className="hw"
                    pathLength={1}
                    d="M7 21C11 23 14 28 16 33C20 21 27 11 37 3"
                  />
                </svg>
              </span>
              <span className="t">
                <span>كتبت الرمز واحتفظت به</span>
                <span className="no-yet" id="kept-say" role="status">
                  {missed && (
                    <span>اكتب الرمز على ورقة أولًا، ثم ضع العلامة.</span>
                  )}
                </span>
              </span>
            </label>
            <GoButton ready={kept}>متابعة</GoButton>
          </section>
        </form>
      </main>
    </Stage>
  )
}

function PenWhile({
  on,
  pen,
}: {
  on: boolean
  pen: React.RefObject<SVGSVGElement | null>
}) {
  // The class goes on the drawing itself, which `scribe` moves.
  useEffect(() => {
    pen.current?.classList.toggle("on", on)
  }, [on, pen])
  return <Pen ref={pen} />
}
