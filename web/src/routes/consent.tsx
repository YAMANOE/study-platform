import { useMutation, useQuery } from "@tanstack/react-query"
import { createFileRoute } from "@tanstack/react-router"
import { type ReactNode, useEffect, useRef, useState } from "react"

import { Ltr } from "@/components/entry/drawn-pages"
import {
  AccountSlip,
  ConsentRead,
  ConsentTick,
  Daylight,
} from "@/components/entry/guardian"
import { Icon } from "@/components/entry/icon"
import { useTimers } from "@/components/entry/motion"
import { ApiError, consentAsGuardian, openConsentLink } from "@/lib/api"
import { firstName } from "@/lib/consent"
import { useLinkToken } from "@/lib/use-link-token"
import { useOperationId } from "@/lib/use-operation-id"
import { usePageTitle } from "@/lib/use-page-title"
import { apiErrorMessage } from "@/lib/validation"

/** What the student's link opens, for a guardian with no account (D246, D272). */
export const Route = createFileRoute("/consent")({ component: GuardianScreen })

/** Why the link cannot be used: the title, and what to do about it. */
const CLOSED: Record<string, [title: string, ...says: string[]] | undefined> = {
  consent_link_invalid: [
    "هذا الرابط غير صحيح",
    "اطلب من الطالب أن يرسله مرة ثانية.",
  ],
  consent_link_expired: [
    "انتهت صلاحية الرابط",
    "اطلب من الطالب رابطًا جديدًا.",
    "لم تُسجَّل أي موافقة بهذا الرابط.",
  ],
  consent_link_used: ["استُعمل هذا الرابط من قبل", "سُجّلت الموافقة به."],
  consent_already_given: [
    "سُجّلت الموافقة من قبل",
    "لا حاجة إلى موافقة ثانية لهذا الطالب.",
  ],
}
const TEXT_CHANGED = "تغيّر النص بعد أن فتحت الصفحة. اقرأه من جديد ثم وافق."

const codeOf = (error: unknown) =>
  error instanceof ApiError ? (error.code ?? "") : ""
const closedBy = (error: unknown) => CLOSED[codeOf(error)]

function GuardianScreen() {
  usePageTitle("موافقة ولي الأمر")
  const token = useLinkToken()
  // Another link in the same tab starts again.
  return <Guardian key={token} token={token} />
}

function Guardian({ token }: { token: string }) {
  const operationId = useOperationId()
  const [read, setRead] = useState(false)
  const [missed, setMissed] = useState(false)
  const [refused, setRefused] = useState(false)
  const tick = useRef<HTMLInputElement>(null)
  const page = useQuery({
    queryKey: ["guardian", token],
    queryFn: () => openConsentLink(token),
    enabled: !!token,
    gcTime: 0,
    // The words on the screen stay the ones agreed to.
    refetchOnWindowFocus: false,
    refetchOnReconnect: false,
  })
  const giving = useMutation({
    mutationFn: (text_version: string) => {
      const data = { token, text_version }
      return consentAsGuardian(data, operationId(data))
    },
    onError: (error) => {
      if (codeOf(error) !== "consent_text_changed") return
      setRead(false)
      page.refetch()
    },
  })

  if (!token)
    return (
      <Message
        title="الرابط ناقص"
        says={["افتحه كما وصلك من الطالب، أو اطلب منه أن يرسله مرة ثانية."]}
      />
    )
  // A link that closes while the page is open closes it too.
  const closed = closedBy(page.error) ?? closedBy(giving.error)
  if (closed) {
    const [title, ...says] = closed
    const over = [page.error, giving.error].some(
      (error) => codeOf(error) === "consent_link_expired",
    )
    return <Message title={title} says={says} slip={over} />
  }
  if (page.error && !page.data)
    return (
      <Message title="لم يفتح الرابط" says={[apiErrorMessage(page.error)]}>
        <button type="button" className="go" onClick={() => page.refetch()}>
          حاول مرة ثانية
        </button>
      </Message>
    )
  if (!page.data)
    return (
      <Daylight>
        <section className="tell">
          <h1>موافقة ولي الأمر</h1>
          <p role="status">جارٍ التحميل…</p>
        </section>
      </Daylight>
    )

  const { student_name, text, text_version, expires_at } = page.data
  const name = firstName(student_name)
  const busy = giving.isPending || page.isFetching
  const given = giving.data
  const again = () => {
    setRefused(false)
    setRead(false)
    requestAnimationFrame(() => tick.current?.focus({ preventScroll: true }))
  }
  const agree = () => {
    if (busy) return
    if (!read) {
      setMissed(true)
      return tick.current?.focus()
    }
    giving.mutate(text_version)
  }
  const problem =
    codeOf(giving.error) === "consent_text_changed"
      ? TEXT_CHANGED
      : giving.error && apiErrorMessage(giving.error)

  return (
    <Daylight
      until={
        !given && (
          <>
            الرابط صالح حتى <Ltr>{shortDay(expires_at)}</Ltr> الساعة{" "}
            <Ltr>{clock(expires_at)}</Ltr>
          </>
        )
      }
      className={given ? "given" : refused ? "refused" : ""}
    >
      <section className="tell">
        <h1 className={name.length <= 4 ? "short" : undefined}>
          موافقتك على حساب <bdi>{name}</bdi>
        </h1>
        <p>
          وصلك هذا الرابط من الطالب <bdi>{name}</bdi>، والعمر أقل من 18 سنة،
          لذلك لا يفتح الحساب كاملًا إلا بموافقة ولي الأمر.
        </p>
      </section>
      <ConsentRead text={text} version={text_version} />
      <section className="act" aria-label="جوابك">
        <AccountSlip name={name} given={!!given} />
        {given ? (
          <Given at={given.given_at} link={given.withdrawal_link} />
        ) : refused ? (
          <div className="ans">
            <Answer>لم تُسجَّل موافقة</Answer>
            <p className="when">
              يبقى الدرس التجريبي فقط مفتوحًا في حساب <bdi>{name}</bdi>. إذا غيّرت
              رأيك، افتح هذا الرابط قبل أن تنتهي صلاحيته.
            </p>
            <button type="button" className="nay" onClick={again}>
              ارجع إلى الموافقة
            </button>
          </div>
        ) : (
          <div className="ans">
            <ConsentTick
              ref={tick}
              name={name}
              checked={read}
              missed={missed}
              onChange={(checked) => {
                setRead(checked)
                setMissed(false)
              }}
            />
            <div role="alert">
              {problem && <p className="miss">{problem}</p>}
            </div>
            <button
              type="button"
              aria-disabled={busy}
              className={`go${read || giving.isPending ? "" : " rest"}${giving.isPending ? " working" : ""}`}
              onClick={agree}
            >
              {giving.isPending ? (
                <>
                  <Icon of="wait" size={24} />
                  نسجّل موافقتك…
                </>
              ) : (
                "أوافق"
              )}
            </button>
            <button
              type="button"
              aria-disabled={busy}
              className="nay"
              onClick={() => {
                if (!busy) setRefused(true)
              }}
            >
              لا أوافق
            </button>
          </div>
        )}
      </section>
    </Daylight>
  )
}

/** A page with nothing to agree to. */
function Message({
  title,
  says,
  slip = false,
  children,
}: {
  title: string
  says: string[]
  slip?: boolean
  children?: ReactNode
}) {
  return (
    <Daylight className="old">
      <section className="tell" role="alert">
        <h1>{title}</h1>
        {says.map((one) => (
          <p key={one}>{one}</p>
        ))}
        {children}
      </section>
      {slip && (
        <section className="act">
          <AccountSlip />
        </section>
      )}
    </Daylight>
  )
}

/** What the page answers, where a screen reader goes on from. */
function Answer({ children }: { children: ReactNode }) {
  const title = useRef<HTMLHeadingElement>(null)
  useEffect(() => title.current?.focus({ preventScroll: true }), [])
  return (
    <h2 ref={title} tabIndex={-1}>
      {children}
    </h2>
  )
}

const COPIED_MS = 2600

/** Some browsers inside a messaging app have no clipboard at all. */
async function copy(text: string) {
  try {
    await navigator.clipboard.writeText(text)
    return true
  } catch {
    return false
  }
}

function Given({ at, link }: { at: string; link: string }) {
  const [copied, setCopied] = useState<boolean>()
  const { after, stop } = useTimers()
  const back = useRef<number>(undefined)
  return (
    <div className="ans">
      <Answer>
        <Icon of="done" size={26} />
        سُجّلت موافقتك
      </Answer>
      <p className="when">
        {weekday(at)} <Ltr>{wholeDay(at)}</Ltr>، الساعة <Ltr>{clock(at)}</Ltr>
      </p>
      <div className="wd">
        <p>
          احتفظ برابط سحب الموافقة. يظهر هنا مرة واحدة، وبه تسحبها دون حساب.
        </p>
        <input
          readOnly
          dir="ltr"
          value={link}
          aria-label="رابط سحب الموافقة"
          onFocus={(event) => event.currentTarget.select()}
        />
        <div className="two-keys">
          <button
            type="button"
            className={`soft${copied ? " copied" : ""}`}
            onClick={async () => {
              const done = await copy(link)
              stop(back.current)
              setCopied(done)
              if (done)
                back.current = after(COPIED_MS, () => setCopied(undefined))
            }}
          >
            <Icon of={copied ? "done" : "copy"} size={20} />
            {copied ? "نُسخ رابط السحب" : "انسخ رابط السحب"}
          </button>
          {"share" in navigator && (
            <button
              type="button"
              className="soft"
              // Closing the phone's share sheet is no failure.
              onClick={() => navigator.share({ url: link }).catch(() => {})}
            >
              شارك الرابط
            </button>
          )}
        </div>
        <p role="status" className="miss">
          {copied === false && "لم يُنسخ الرابط. حدّده في الخانة وانسخه بيدك."}
        </p>
      </div>
      <p className="end">لا شيء آخر مطلوب منك. يمكنك إغلاق الصفحة.</p>
    </div>
  )
}

const parts = (iso: string) => {
  const at = new Date(iso)
  return [at.getDate(), at.getMonth() + 1, at.getFullYear()]
}
const shortDay = (iso: string) => parts(iso).slice(0, 2).join("/")
const wholeDay = (iso: string) => parts(iso).join("/")
const weekday = (iso: string) =>
  new Date(iso).toLocaleDateString("ar-JO", { weekday: "long" })
const clock = (iso: string) =>
  new Date(iso).toLocaleTimeString("en-GB", {
    hour: "2-digit",
    minute: "2-digit",
  })
