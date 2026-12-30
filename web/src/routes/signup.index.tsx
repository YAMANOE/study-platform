import { useMutation } from "@tanstack/react-query"
import { createFileRoute, Link, useNavigate } from "@tanstack/react-router"
import { type FormEvent, useEffect, useRef, useState } from "react"

import { NameOnLine } from "@/components/entry/book-page"
import { Ltr } from "@/components/entry/drawn-pages"
import {
  AT_REST,
  bad,
  Field,
  Note,
  Rule,
  Rules,
  type Say,
} from "@/components/entry/field"
import { useTimers } from "@/components/entry/motion"
import {
  FormProblem,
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
  changeSignupContact,
  startSignup,
  usernameIsFree,
} from "@/lib/api"
import {
  changeDraft,
  emailOf,
  getDraft,
  getPassword,
  getStartedPassword,
  isOtherPhone,
  keepPassword,
  phoneOf,
  resendAt,
  type SentBack,
  saidWhy,
  startedWith,
  useDraft,
  usernameFault,
  whySentBack,
} from "@/lib/signup"
import { useOperationId } from "@/lib/use-operation-id"
import { usePageTitle } from "@/lib/use-page-title"
import { apiErrorMessage, cleanUsername, longEnough } from "@/lib/validation"

export const Route = createFileRoute("/signup/")({ component: AccountStep })

/** After the last letter: before asking, so that not every letter asks. */
const ASK_AFTER_MS = 420
const SAME_AFTER_MS = 600

const same = (password: string, username: string) =>
  !!password && password.trim().toLowerCase() === username

function passwordSay(password: string, username: string): Say {
  if (!password) return AT_REST
  if (same(password, username)) return bad("same")
  if (!longEnough(password)) return bad("short")
  return { key: "rules", look: "good" }
}

const GOOD: Say = { key: "rules", look: "good" }

/** Good once it is whole; quiet while empty; an error only after leaving it. */
function phoneSay(typed: string): Say {
  if (phoneOf(typed)) return GOOD
  if (isOtherPhone(typed)) return bad("other")
  return typed.trim() ? bad("bad") : AT_REST
}
function emailSay(typed: string): Say {
  if (emailOf(typed)) return GOOD
  return typed.trim() ? bad("bad") : AT_REST
}

/** Step 1 of 4: username, password, the family's number and the email. */
function AccountStep() {
  usePageTitle("حساب جديد")
  const navigate = useNavigate()
  const operationId = useOperationId()
  const { after, stop } = useTimers()
  const area = useRef<HTMLDivElement>(null)
  const fields = {
    username: useRef<HTMLInputElement>(null),
    password: useRef<HTMLInputElement>(null),
    phone: useRef<HTMLInputElement>(null),
    email: useRef<HTMLInputElement>(null),
  }

  const { username, phone, email, sent } = useDraft()
  const [password, setPassword] = useState(getPassword)
  /** The username the server has no objection to. */
  const [free, setFree] = useState<string>()
  const [usernameSay, sayUsername] = useState<Say>(AT_REST)
  const [passwordSaid, sayPassword] = useState<Say>(() =>
    passwordSay(getPassword(), getDraft().username),
  )
  const [phoneSaid, sayPhone] = useState<Say>(() => phoneSay(getDraft().phone))
  const [emailSaid, sayEmail] = useState<Say>(() => emailSay(getDraft().email))
  const [over, setOver] = useState(false)

  const fault = usernameFault(username)
  const usernameOk = !!username && free === username
  // A confirmed sign-up has its password, which a refresh took from this page.
  const passwordKept =
    !password && !!sent?.verified && sent.username === username
  const passwordOk =
    passwordKept || (longEnough(password) && !same(password, username))
  const phoneOk = phoneOf(phone)
  const emailOk = emailOf(email)
  const oks = [usernameOk, passwordOk, !!phoneOk, !!emailOk]
  const ready = oks.every(Boolean)

  const waiting = useRef<number>(undefined)
  const judging = useRef<number>(undefined)
  const checkUsername = (name: string) => {
    stop(waiting.current)
    setFree(undefined)
    const wrong = usernameFault(name)
    if (wrong) return sayUsername(bad(wrong))
    sayUsername(AT_REST)
    if (name.length < 2) return
    const { sent } = getDraft()
    if (sent?.verified && sent.username === name) {
      // Confirming the number held the name, for this very sign-up.
      setFree(name)
      return sayUsername({ key: "free", look: "good" })
    }
    waiting.current = after(ASK_AFTER_MS, async () => {
      sayUsername({ key: "check", look: "wait" })
      // Without an answer the student goes on: the last step asks again.
      const answer = await usernameIsFree(name).catch(() => undefined)
      if (getDraft().username !== name) return
      if (answer === false) return sayUsername(bad("taken"))
      setFree(name)
      sayUsername(
        answer ? { key: "free", look: "good" } : { key: "rules", look: "" },
      )
    })
  }

  const refuse = (reason: SentBack | undefined) => {
    if (reason === "username") {
      setFree(undefined)
      sayUsername(bad("taken"))
    }
    if (reason === "phone") sayPhone(bad("full"))
    if (reason === "email") sayEmail(bad("used"))
    if (reason === "over") setOver(true)
    else if (reason && reason !== "code") fields[reason].current?.focus()
  }
  // biome-ignore lint/correctness/useExhaustiveDependencies: once, for what an earlier visit left here
  useEffect(() => {
    const reason = whySentBack()
    if (username && reason !== "username") checkUsername(username)
    refuse(reason)
    saidWhy()
  }, [])

  const typeUsername = (typed: string) => {
    changeDraft({ username: typed })
    checkUsername(typed)
    if (passwordSaid.look) sayPassword(passwordSay(password, typed))
  }
  const typePassword = (typed: string) => {
    setPassword(typed)
    keepPassword(typed)
    stop(judging.current)
    const says = passwordSay(typed, username)
    sayPassword(says.look === "good" ? says : AT_REST)
    if (same(typed, username))
      judging.current = after(SAME_AFTER_MS, () =>
        sayPassword(passwordSay(typed, username)),
      )
  }

  const sameContact = sent?.phone === phoneOk && sent?.email === emailOk
  const sameAccount =
    !!sent &&
    sent.username === username &&
    (passwordKept || password === getStartedPassword())

  const sending = useMutation({
    mutationFn: async () => {
      if (!phoneOk || !emailOk) return
      const contact = { family_phone: phoneOk, email: emailOk }
      let token = sent?.token ?? ""
      let resend: string
      if (sameAccount && !sent.verified) {
        const asked = { signup_token: token, ...contact }
        const answer = await changeSignupContact(asked, operationId(asked))
        resend = answer.resend_at
      } else {
        const asked = { username, password, ...contact }
        const answer = await startSignup(asked, operationId(asked))
        token = answer.signup_token
        resend = answer.code.resend_at
        startedWith(password)
      }
      changeDraft({
        code: "",
        sent: {
          token,
          username,
          phone: phoneOk,
          email: emailOk,
          resendAt: resendAt(resend),
          verified: false,
        },
      })
    },
    onSuccess: () => navigate({ to: "/signup/verify" }),
    onError: (error) => {
      const code = error instanceof ApiError ? error.code : undefined
      if (code === "username_taken") return refuse("username")
      if (code === "phone_invalid") {
        sayPhone(bad("other"))
        fields.phone.current?.focus()
      } else if (code === "email_invalid") {
        sayEmail(bad("bad"))
        fields.email.current?.focus()
      } else if (code === "signup_not_found") {
        // The next press starts a new one.
        changeDraft({ sent: null })
        setOver(true)
      }
    },
  })
  const saidAtField =
    sending.error instanceof ApiError &&
    ["username_taken", "phone_invalid", "email_invalid"].includes(
      sending.error.code ?? "",
    )

  const submit = (event: FormEvent) => {
    event.preventDefault()
    if (sending.isPending) return
    if (!usernameOk) {
      if (!username) sayUsername(bad("empty"))
      else if (!fault && username.length < 2) sayUsername(bad("short"))
    }
    if (!passwordOk)
      sayPassword(password ? passwordSay(password, username) : bad("empty"))
    if (!phoneOk) sayPhone(phone.trim() ? phoneSay(phone) : bad("empty"))
    if (!emailOk) sayEmail(email.trim() ? emailSay(email) : bad("empty"))
    const first = Object.values(fields)[oks.indexOf(false)]
    if (first) return first.current?.focus()

    setOver(false)
    // Nothing changed: the code that was sent, or confirmed, is still good.
    if (sameAccount && sameContact)
      return navigate({
        to: sent.verified ? "/signup/class" : "/signup/verify",
      })
    sending.mutate()
  }

  /** Enter goes field by field, so that none is skipped. */
  const next = (field: keyof typeof fields) => ({
    enterKeyHint: "next" as const,
    onKeyDown: (event: React.KeyboardEvent) => {
      if (event.key !== "Enter" || event.nativeEvent.isComposing) return
      event.preventDefault()
      fields[field].current?.focus()
    },
  })
  const suggestion = `${username.slice(0, 29)}_27`
  const lost =
    usernameSay.look === "bad" && !["empty", "short"].includes(usernameSay.key)

  return (
    <Stage
      look="at-account"
      ref={area}
      state={{
        n1: usernameOk,
        n2: passwordOk,
        ready,
        typing: !!username,
        lost,
      }}
    >
      <TopBar back="/" backText="الصفحة الرئيسية">
        <LoginDoor />
      </TopBar>
      <main className="two">
        <section className="form">
          <Steps now={1} done={oks.filter(Boolean).length / 4} />
          <StepTitle>أنشئ حسابًا جديدًا</StepTitle>
          <form noValidate autoComplete="on" onSubmit={submit}>
            <Field
              ref={fields.username}
              id="username"
              label="اسم المستخدم"
              sign
              autoComplete="username"
              autoCapitalize="none"
              spellCheck={false}
              {...next("password")}
              value={username}
              normalise={cleanUsername}
              onType={typeUsername}
              onLeave={() => {
                if (username && !fault && username.length < 2)
                  sayUsername(bad("short"))
              }}
              say={usernameSay}
              texts={{
                rules: (
                  <Rules>
                    <Rule met={!!username && !fault}>
                      حروف إنجليزية وأرقام و <Ltr>_</Ltr>
                    </Rule>
                    <Rule met={username.length >= 2 && username.length <= 32}>
                      من 2 إلى 32 خانة
                    </Rule>
                  </Rules>
                ),
                check: <Note>نتأكد من الاسم…</Note>,
                free: (
                  <Note>
                    <Rule met>الاسم متاح</Rule>
                  </Note>
                ),
                empty: "اكتب اسم مستخدم تدخل به.",
                arabic: "اكتبه بالإنجليزية. بدّل لغة لوحة المفاتيح.",
                space: (
                  <span>
                    احذف الفراغ، أو ضع <Ltr>_</Ltr> مكانه.
                  </span>
                ),
                symbol: (
                  <span>
                    احذف الرموز. المسموح منها <Ltr>_</Ltr> فقط.
                  </span>
                ),
                long: "الاسم طويل. اختصره إلى 32 خانة.",
                short: "الاسم قصير. أكمله إلى خانتين.",
                taken: (
                  <>
                    <span>هذا الاسم مأخوذ. اختر غيره.</span>
                    <button
                      type="button"
                      className="try"
                      onClick={() => {
                        typeUsername(suggestion)
                        fields.username.current?.focus()
                      }}
                    >
                      جرّب <Ltr>{suggestion}</Ltr>
                    </button>
                  </>
                ),
              }}
            />
            <Field
              ref={fields.password}
              id="password"
              label="كلمة المرور"
              type="password"
              pips={Math.min(8, [...password].length)}
              autoComplete="new-password"
              {...next("phone")}
              value={password}
              onType={typePassword}
              onLeave={() => {
                stop(judging.current)
                // An error from the button stays while nothing is typed.
                if (password) sayPassword(passwordSay(password, username))
              }}
              say={passwordSaid}
              texts={{
                rules: (
                  <Rules>
                    <Rule met={passwordKept || longEnough(password)}>
                      8 خانات على الأقل
                    </Rule>
                    <Rule
                      met={
                        !!password && !!username && !same(password, username)
                      }
                    >
                      مختلفة عن اسم المستخدم
                    </Rule>
                  </Rules>
                ),
                empty: "اكتب كلمة مرور من 8 خانات أو أكثر.",
                short: "كلمة المرور قصيرة. أكملها إلى 8 خانات.",
                same: "هذه نفس اسم المستخدم. اختر كلمة غيرها.",
              }}
            />
            <div className="pair">
              <Field
                ref={fields.phone}
                id="phone"
                label="رقم هاتف العائلة"
                type="tel"
                sign
                autoComplete="tel"
                {...next("email")}
                value={phone}
                onType={(typed) => {
                  changeDraft({ phone: typed })
                  sayPhone(AT_REST)
                }}
                onLeave={() => {
                  if (phone.trim()) sayPhone(phoneSay(phone))
                }}
                say={phoneSaid}
                texts={{
                  rules: (
                    <Note>
                      <span>
                        رقم أردني يبدأ بـ 07، حتى لو استخدمه إخوتك.
                        <span className="next">
                          {" "}
                          نؤكّده برمز في الخطوة التالية.
                        </span>
                      </span>
                    </Note>
                  ),
                  empty: "اكتب رقم هاتف العائلة.",
                  bad: (
                    <span>
                      اكتب الرقم كاملًا: <Ltr>079 123 4567</Ltr>
                    </span>
                  ),
                  other: "اكتب رقم هاتف أردني يبدأ بـ 077 أو 078 أو 079.",
                  full: "وصل هذا الرقم إلى أكبر عدد من الحسابات. اكتب غيره.",
                }}
              />
              <Field
                ref={fields.email}
                id="email"
                label="بريدك الشخصي"
                type="email"
                sign
                autoComplete="email"
                autoCapitalize="none"
                enterKeyHint="go"
                value={email}
                onType={(typed) => {
                  changeDraft({ email: typed })
                  sayEmail(AT_REST)
                }}
                onLeave={() => {
                  if (email.trim()) sayEmail(emailSay(email))
                }}
                say={emailSaid}
                texts={{
                  rules: <Note>لاستعادة حسابك، وعليه تصلك إيصالاتك.</Note>,
                  empty: "اكتب بريدك الشخصي.",
                  used: "على هذا البريد حساب آخر. اكتب غيره.",
                  bad: (
                    <span>
                      اكتبه كاملًا: <Ltr>name@mail.com</Ltr>
                    </span>
                  ),
                }}
              />
            </div>
            <FormProblem>
              {over
                ? "مرّ وقت طويل على تسجيلك. راجع خاناتك، ثم اضغط «متابعة» ليصلك رمز جديد."
                : sending.isError && !saidAtField
                  ? apiErrorMessage(sending.error)
                  : undefined}
            </FormProblem>
            <GoButton
              ready={ready}
              busy={sending.isPending && "نرسل رمزًا إلى الرقم…"}
            >
              متابعة
            </GoButton>
            <Link className="lnk ul door" to="/soon/$door" params={CODE_DOOR}>
              معي رمز تفعيل
            </Link>
          </form>
        </section>
        <WaitingPage
          area={area}
          name={<NameOnLine name={username} room={22} least={0.5} />}
          fill={same(password, username) ? 0 : Math.min(8, password.length) / 8}
        />
      </main>
    </Stage>
  )
}

const CODE_DOOR = { door: "code" } as const
