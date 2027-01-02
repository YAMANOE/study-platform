import { useMutation, useQueryClient } from "@tanstack/react-query"
import {
  createFileRoute,
  Link,
  redirect,
  useNavigate,
} from "@tanstack/react-router"
import {
  type FormEvent,
  type ReactNode,
  useEffect,
  useRef,
  useState,
} from "react"

import { Leaf, NameOnLine } from "@/components/entry/book-page"
import { Field, type Say } from "@/components/entry/field"
import { Icon } from "@/components/entry/icon"
import { calm, useTimers } from "@/components/entry/motion"
import { Ink, Pen } from "@/components/entry/pen"
import { endOf, hold, scribe } from "@/components/entry/scribe"
import { Sky, Stage, StepTitle, TopBar } from "@/components/entry/stage"
import {
  ApiError,
  type Credentials,
  login,
  logout,
  takeRecoveryCode,
} from "@/lib/api"
import { forgetDraft, getDraft } from "@/lib/signup"
import { meQuery, newCodeQuery } from "@/lib/student"
import { usePageTitle } from "@/lib/use-page-title"
import { apiErrorMessage, cleanUsername } from "@/lib/validation"

export const Route = createFileRoute("/login")({
  beforeLoad: async ({ context }) => {
    // If the API does not answer, still show the form: it reports the problem.
    const me = await context.queryClient
      .ensureQueryData(meQuery)
      .catch(() => null)
    if (me) throw redirect({ to: "/" })
  },
  component: LoginPage,
})

const NOT_A_STUDENT = "هذا الحساب ليس حساب طالب. ادخل بحساب طالب."

const WRONG = (
  <>
    <b>اسم المستخدم أو كلمة المرور غير صحيحة.</b> راجعهما ثم حاول مرة ثانية. زر
    «إظهار» يريك ما كتبته.
  </>
)
/** One message for the two fields, so that it cannot point at one of them. */
type Problem = { text: ReactNode; username?: boolean; password?: boolean }

function problemOf(error: Error): Problem {
  if (error instanceof ApiError && error.status === 401)
    return { text: WRONG, username: true, password: true }
  if (error.message === NOT_A_STUDENT) return { text: NOT_A_STUDENT }
  return { text: apiErrorMessage(error) }
}

const isArabic = (value: string) => /[\u0600-\u06FF]/.test(value)

function LoginPage() {
  usePageTitle("تسجيل الدخول")
  const navigate = useNavigate()
  const queryClient = useQueryClient()
  const usernameField = useRef<HTMLInputElement>(null)
  const passwordField = useRef<HTMLInputElement>(null)
  /** Someone whose account was just made, and who has no recovery code yet. */
  const [made] = useState(() => getDraft().made)
  const [username, setUsername] = useState(() =>
    made ? getDraft().username : "",
  )
  const [password, setPassword] = useState("")
  const [problem, setProblem] = useState<Problem>()
  const [open, setOpen] = useState(false)

  const mutation = useMutation({
    mutationFn: async (data: Credentials) => {
      await login(data)
      const me = await queryClient.fetchQuery({ ...meQuery, staleTime: 0 })
      if (!me) {
        await logout()
        throw new Error(NOT_A_STUDENT)
      }
      if (!made || data.username !== getDraft().username) return
      const code = await takeRecoveryCode(
        data.password,
        crypto.randomUUID(),
      ).catch(() => null)
      queryClient.setQueryData(newCodeQuery.queryKey, code)
    },
    onSuccess: () => setOpen(true),
    onError: (error) => setProblem(problemOf(error)),
  })

  const name = username.trim()
  const busy = mutation.isPending
  const full = !!name && !!password
  const ready = full && !isArabic(username)

  const submit = (event: FormEvent) => {
    event.preventDefault()
    if (busy || open) return
    const wrongName = !name || isArabic(username)
    if (wrongName || !password) {
      const text =
        !name && !password
          ? "اكتب اسم المستخدم وكلمة المرور."
          : !name
            ? "اكتب اسم المستخدم."
            : isArabic(username)
              ? "اسم المستخدم بالإنجليزية. بدّل لغة لوحة المفاتيح."
              : "اكتب كلمة المرور."
      setProblem({ text, username: wrongName, password: !password })
      ;(wrongName ? usernameField : passwordField).current?.focus()
      return
    }
    setProblem(undefined)
    mutation.mutate({ username: name, password })
  }

  const sayOf = (wrong?: boolean): Say => ({
    key: "",
    look: wrong ? "bad" : "",
  })
  return (
    <div className="entry">
      <Sky look="at-login" />
      <Stage
        look="at-login"
        state={{ some: !!name || !!password, full, ready, busy, in: open }}
      >
        <TopBar back="/" backText="الصفحة الرئيسية">
          <div className="doors">
            <Link className="lnk hbtn" to="/signup">
              إنشاء حساب
            </Link>
          </div>
        </TopBar>
        <main className="two">
          <section className="form">
            <StepTitle>ادخل إلى حسابك</StepTitle>
            {made && !open && (
              <p className="made" role="status">
                حسابك جاهز. اكتب كلمة المرور لتدخل.
              </p>
            )}
            <form noValidate autoComplete="on" onSubmit={submit}>
              <div className="pair">
                <Field
                  ref={usernameField}
                  id="username"
                  label="اسم المستخدم"
                  autoComplete="username"
                  autoCapitalize="none"
                  spellCheck={false}
                  enterKeyHint="next"
                  readOnly={busy || open}
                  onKeyDown={(event) => {
                    if (event.key !== "Enter" || password) return
                    event.preventDefault()
                    passwordField.current?.focus()
                  }}
                  value={username}
                  normalise={cleanUsername}
                  onType={(typed) => {
                    setUsername(typed)
                    setProblem(
                      isArabic(typed)
                        ? {
                            text: "اسم المستخدم بالإنجليزية. بدّل لغة لوحة المفاتيح.",
                            username: true,
                          }
                        : undefined,
                    )
                  }}
                  say={sayOf(problem?.username)}
                  describedBy="form-say"
                />
                <Field
                  ref={passwordField}
                  id="password"
                  label="كلمة المرور"
                  type="password"
                  autoComplete="current-password"
                  enterKeyHint="go"
                  readOnly={busy || open}
                  value={password}
                  onType={(typed) => {
                    setPassword(typed)
                    if (!isArabic(username)) setProblem(undefined)
                  }}
                  say={sayOf(problem?.password)}
                  describedBy="form-say"
                />
                <div className="tell" id="form-say" role="alert">
                  {problem && (
                    <p
                      className={
                        problem.text === WRONG ? "er on two-part" : "er on"
                      }
                    >
                      {problem.text}
                    </p>
                  )}
                </div>
              </div>
              <div className="go-in">
                <button
                  type="submit"
                  className={ready ? "go" : "go rest"}
                  aria-disabled={busy || open}
                >
                  {!busy && !open && "دخول"}
                  {busy && (
                    <>
                      <Icon of="wait" size={26} />
                      نتأكد…
                    </>
                  )}
                  {open && (
                    <>
                      <Icon of="done" size={28} />
                      نفتح صفحتك…
                    </>
                  )}
                </button>
              </div>
              <span className="sr" role="status">
                {busy && "نتأكد…"}
                {open && "تم الدخول. نفتح صفحتك."}
              </span>
              <div className="under">
                <Link className="lnk ul forgot" to="/recover">
                  نسيت كلمة المرور؟
                </Link>
                <Link
                  className="lnk ul"
                  to="/soon/$door"
                  params={{ door: "code" }}
                >
                  معي رمز تفعيل
                </Link>
              </div>
              <p className="help">
                نسيت اسم المستخدم أيضًا؟{" "}
                <Link className="lnk ul" to="/recover/help">
                  اطلب المساعدة
                </Link>
              </p>
            </form>
          </section>
          <Desk
            username={username}
            full={full}
            open={open}
            onOpened={() => {
              const code = queryClient.getQueryData(newCodeQuery.queryKey)
              if (made) forgetDraft()
              navigate({ to: code ? "/signup/code" : "/" })
            }}
          />
        </main>
      </Stage>
    </div>
  )
}

const FIRST = "f'(x) = 2x - 4"
const STOPPED = "f'(3) = 2(3) - 4"
const LAST = "f'(3) = 2"
const SCALE = 1.22

/**
 * The page and the solving sheet as the student left them, stopped inside a
 * line. When the account opens the pen finishes the line, and then goes in.
 */
function Desk({
  username,
  full,
  open,
  onOpened,
}: {
  username: string
  full: boolean
  open: boolean
  onOpened: () => void
}) {
  const sheet = useRef<HTMLDivElement>(null)
  const pen = useRef<SVGSVGElement>(null)
  const { after } = useTimers()
  const [writing, setWriting] = useState(false)

  // The pen waits beside the stopped line, and lifts to it when both are filled.
  useEffect(() => {
    if (open) return
    const written =
      sheet.current?.querySelectorAll<SVGPathElement>(".hw:not(.later)")
    const stop = written?.[written.length - 1]
    const nib = pen.current
    if (!stop || !nib) return
    const park = () => {
      const [x, y] = endOf(stop, nib)
      if (full) hold(nib, [x + 14, y - 2], 50)
      else hold(nib, [x + 4, y + 26], 21)
    }
    park()
    window.addEventListener("resize", park)
    return () => window.removeEventListener("resize", park)
  }, [full, open])

  // biome-ignore lint/correctness/useExhaustiveDependencies: once, when the account opens
  useEffect(() => {
    if (!open) return
    const nib = pen.current
    const rest = [
      ...(sheet.current?.querySelectorAll<SVGPathElement>(".later") ?? []),
    ]
    if (!nib) return onOpened()
    let hand: ReturnType<typeof scribe> | undefined
    const write = () => {
      hand = scribe(rest, nib, 250, () => {
        setWriting(false)
        after(calm() ? 500 : 700, onOpened)
      })
    }
    if (calm()) write()
    else {
      setWriting(true)
      after(260, write)
    }
    return () => hand?.cancel()
  }, [open])

  return (
    <aside className={writing ? "desk writing" : "desk"} aria-hidden="true">
      <div className="dawn" />
      <p className="line">تكمل من حيث توقّفت.</p>
      <div className="things">
        <Leaf ribbon name={<NameOnLine name={username} room={12} />} />
        <div className="ws squared" ref={sheet}>
          <p>
            <span>ورقة الحل</span>
            <small>رسم للتوضيح</small>
          </p>
          <div data-ink="" className="wk" dir="ltr">
            <svg aria-hidden="true" viewBox="0 0 330 158">
              <Ink text={FIRST} x={6} y={2} scale={SCALE} />
              <Ink
                text={STOPPED}
                x={6}
                y={58}
                scale={SCALE}
                later={STOPPED.length - 1}
              />
              <Ink text={LAST} x={6} y={114} scale={SCALE} later={0} />
            </svg>
          </div>
          <span className="here">توقّفت هنا</span>
          <Pen ref={pen} />
        </div>
      </div>
    </aside>
  )
}
