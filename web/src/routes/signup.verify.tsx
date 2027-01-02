import { useMutation } from "@tanstack/react-query"
import {
  createFileRoute,
  Link,
  redirect,
  useNavigate,
} from "@tanstack/react-router"
import { type FormEvent, useEffect, useRef, useState } from "react"

import { NameOnLine } from "@/components/entry/book-page"
import { Ltr } from "@/components/entry/drawn-pages"
import { AT_REST, bad, Note, Rule, type Say } from "@/components/entry/field"
import {
  GoButton,
  LoginDoor,
  Stage,
  Steps,
  StepTitle,
  TopBar,
} from "@/components/entry/stage"
import { WaitingPage } from "@/components/entry/waiting-page"
import {
  ApiError,
  confirmSignupCode,
  openSignup,
  sendSignupCode,
} from "@/lib/api"
import {
  changeDraft,
  getDraft,
  readablePhone,
  resendAt,
  SENDS_BACK,
  saidWhy,
  sendBack,
  useDraft,
  whySentBack,
} from "@/lib/signup"
import { useOperationId } from "@/lib/use-operation-id"
import { usePageTitle } from "@/lib/use-page-title"
import { apiErrorMessage, westernDigits } from "@/lib/validation"

export const Route = createFileRoute("/signup/verify")({
  beforeLoad: () => {
    if (!getDraft().sent) throw redirect({ to: "/signup", replace: true })
  },
  component: VerifyStep,
})

const LENGTH = 6
/** The server's refusals, and what the screen says for each. */
const REFUSED: Record<string, string | undefined> = {
  code_wrong: "wrong",
  code_expired: "expired",
  code_attempts_used: "spent",
}
const RIGHT: Say = { key: "right", look: "good" }

/** Whole seconds left until `at`. It reads the clock, so a sleeping tab is right. */
function useSecondsUntil(at: number) {
  const left = () => Math.max(0, Math.ceil((at - Date.now()) / 1000))
  const [seconds, setSeconds] = useState(left)
  // biome-ignore lint/correctness/useExhaustiveDependencies: `left` only reads `at`
  useEffect(() => {
    setSeconds(left())
    const clock = setInterval(() => {
      const now = left()
      setSeconds(now)
      if (now === 0) clearInterval(clock)
    }, 250)
    return () => clearInterval(clock)
  }, [at])
  return seconds
}

/** Step 2 of 4: the code that went to the family's number. */
function VerifyStep() {
  usePageTitle("تأكيد رقم العائلة")
  const navigate = useNavigate()
  const operationId = useOperationId()
  const area = useRef<HTMLDivElement>(null)
  const input = useRef<HTMLInputElement>(null)
  const { sent, code, username } = useDraft()
  const [say, setSay] = useState<Say>(() => (sent?.verified ? RIGHT : AT_REST))
  const [problem, setProblem] = useState("")
  /** The code in the boxes was refused: the next digit starts a new one. */
  const [stale, setStale] = useState(false)
  /** When the server said that only a new code helps, there is no waiting. */
  const [resendNow, setResendNow] = useState(false)
  const waiting = useSecondsUntil(sent?.resendAt ?? 0)
  const mayResend = resendNow || waiting === 0
  const turn = useRef(0)

  /** What only the first step can put right is said there. */
  const leaves = (error: unknown) => {
    const code = (error instanceof ApiError && error.code) || ""
    const reason = SENDS_BACK[code]
    if (!reason || reason === "code") return false
    if (reason === "over") changeDraft({ sent: null, code: "" })
    sendBack(reason)
    navigate({ to: "/signup" })
    return true
  }

  const confirming = useMutation({
    mutationFn: async (asked: { signup_token: string; code: string }) => {
      const id = operationId({ ...asked, turn: turn.current })
      return confirmSignupCode(asked, id).catch((error) => {
        // Confirmed before, and the answer that said so did not arrive.
        if (error instanceof ApiError && error.code === "code_used")
          return openSignup(asked.signup_token)
        throw error
      })
    },
    onSuccess: ({ ready_to_finish }, asked) => {
      const now = getDraft()
      if (now.code !== asked.code || !now.sent) return
      if (!ready_to_finish) {
        // `SIGNUP_CONFIRMATION=both`: no screen is drawn for a second code.
        setProblem(apiErrorMessage(undefined))
        return setSay(bad("problem"))
      }
      changeDraft({ sent: { ...now.sent, verified: true } })
      setSay(RIGHT)
    },
    onError: (error, asked) => {
      if (getDraft().code !== asked.code) return
      setStale(true)
      turn.current += 1
      if (leaves(error)) return
      const code = (error instanceof ApiError && error.code) || ""
      const says = REFUSED[code]
      if (says && says !== "wrong") setResendNow(true)
      if (!says) setProblem(apiErrorMessage(error))
      setSay(bad(says ?? "problem"))
    },
  })

  const resending = useMutation({
    mutationFn: async () => {
      if (!sent) return
      const { token, resendAt: last } = sent
      const id = operationId({ token, last })
      const answer = await sendSignupCode(token, id)
      changeDraft({ sent: { ...sent, resendAt: resendAt(answer.resend_at) } })
    },
    onSuccess: () => {
      setResendNow(false)
      setSay({ key: "resent", look: "" })
    },
    onError: (error) => {
      if (leaves(error)) return
      setProblem(apiErrorMessage(error))
      setSay(bad("problem"))
    },
  })

  // biome-ignore lint/correctness/useExhaustiveDependencies: once, for what an earlier visit left here
  useEffect(() => {
    if (whySentBack() === "code" && sent) {
      changeDraft({ sent: { ...sent, verified: false } })
      setStale(true)
      setResendNow(true)
      setSay(bad("expired"))
    } else if (code.length === LENGTH && sent && !sent.verified) {
      setSay({ key: "check", look: "wait" })
      confirming.mutate({ signup_token: sent.token, code })
    }
    saidWhy()
  }, [])

  const caretToEnd = () => {
    const end = input.current?.value.length ?? 0
    input.current?.setSelectionRange(end, end)
  }

  const typed = (value: string) => {
    let digits = westernDigits(value).replace(/\D/g, "")
    if (stale && digits.length > code.length && digits.startsWith(code))
      digits = digits.slice(code.length)
    digits = digits.slice(0, LENGTH)
    // A letter, or a seventh digit: what is there stays as it is.
    if (digits === code && !stale) return
    setStale(false)
    if (!sent) return
    changeDraft({ code: digits, sent: { ...sent, verified: false } })
    if (digits.length < LENGTH) return setSay(AT_REST)
    setSay({ key: "check", look: "wait" })
    confirming.mutate({ signup_token: sent.token, code: digits })
  }

  const ready = say === RIGHT
  const submit = (event: FormEvent) => {
    event.preventDefault()
    if (ready) return navigate({ to: "/signup/class" })
    if (!say.look) setSay(bad(code ? "part" : "empty"))
    input.current?.focus()
  }

  const NOTES: Record<string, React.ReactNode> = {
    rules: "اكتب الرمز، 6 أرقام.",
    check: "نتأكد من الرمز…",
    right: <Rule met>الرمز صحيح</Rule>,
    sending: "نرسل رمزًا جديدًا…",
    resent: "أرسلنا رمزًا جديدًا إلى الرقم نفسه.",
  }
  const ERRORS: Record<string, string> = {
    empty: "اكتب الرمز الذي وصل إلى الرقم.",
    part: "أكمل الرمز إلى 6 أرقام.",
    wrong: "الرمز غير صحيح. تأكد منه واكتبه من جديد.",
    expired: "انتهت مدة الرمز. اطلب رمزًا جديدًا.",
    spent: "محاولات كثيرة على هذا الرمز. اطلب رمزًا جديدًا.",
    problem,
  }

  return (
    <Stage look="at-verify" ref={area} state={{ n1: true, n2: true, ready }}>
      <TopBar back="/signup" backText="رجوع">
        <LoginDoor />
      </TopBar>
      <main className="two">
        <section className="form">
          <Steps now={2} done={code.length / LENGTH} />
          <StepTitle>أكّد رقم العائلة</StepTitle>
          <p className="sent">أرسلنا رمزًا إلى هذا الرقم:</p>
          <div className="num">
            <Ltr>{readablePhone(sent?.phone ?? "")}</Ltr>
            <Link className="lnk ul" to="/signup">
              غيّر الرقم
            </Link>
          </div>
          <form noValidate onSubmit={submit}>
            <div className={["fld", say.look].filter(Boolean).join(" ")}>
              <div className="code">
                {Array.from({ length: LENGTH }, (_, index) => (
                  <i
                    key={index}
                    aria-hidden="true"
                    className={[
                      index < code.length && "on",
                      index === Math.min(code.length, LENGTH - 1) && "at",
                    ]
                      .filter(Boolean)
                      .join(" ")}
                  >
                    {code[index]}
                  </i>
                ))}
                <input
                  ref={input}
                  id="code"
                  name="code"
                  type="text"
                  inputMode="numeric"
                  autoComplete="one-time-code"
                  enterKeyHint="go"
                  dir="ltr"
                  aria-label="الرمز، 6 أرقام"
                  aria-describedby="code-say"
                  aria-invalid={say.look === "bad"}
                  value={code}
                  onChange={(event) => typed(event.target.value)}
                  // The boxes show no caret inside the code, so there is none.
                  onFocus={caretToEnd}
                  onClick={caretToEnd}
                  onKeyUp={caretToEnd}
                />
              </div>
              <div className="say c" id="code-say" aria-live="polite">
                {say.look === "bad" ? (
                  <div key={say.key} className="msg err on">
                    {ERRORS[say.key]}
                  </div>
                ) : (
                  <Note>{NOTES[say.key]}</Note>
                )}
              </div>
            </div>
            <GoButton ready={ready}>تأكيد</GoButton>
            <button
              type="button"
              className="again"
              aria-disabled={!mayResend || resending.isPending}
              onClick={() => {
                if (!mayResend || resending.isPending) return
                changeDraft({ code: "" })
                setStale(false)
                setSay({ key: "sending", look: "" })
                input.current?.focus()
                resending.mutate()
              }}
            >
              أرسل الرمز مرة ثانية
              {!mayResend && (
                <span className="left">
                  {" "}
                  بعد{" "}
                  <Ltr>
                    {Math.floor(waiting / 60)}:
                    {String(waiting % 60).padStart(2, "0")}
                  </Ltr>
                </span>
              )}
            </button>
          </form>
          <div className="tellme">
            <p>
              هذا الرمز يؤكد فقط أن الرقم يصل إلى عائلتك. لا يفتح حسابك، ولا
              يغيّر كلمة{"\u00a0"}المرور.
            </p>
            <p>
              يصل الرمز على واتساب. أما بريدك <Ltr>{sent?.email}</Ltr> فلم يُؤكَّد
              بعد، ويكون تأكيده برمز أيضًا.
            </p>
          </div>
        </section>
        <WaitingPage
          area={area}
          name={<NameOnLine name={username} room={22} least={0.5} />}
        />
      </main>
    </Stage>
  )
}
