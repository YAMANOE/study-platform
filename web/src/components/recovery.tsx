import { useQuery, useQueryClient } from "@tanstack/react-query"
import { Link } from "@tanstack/react-router"
import { useState } from "react"

import { Button } from "@/components/ui/button"
import { newCodeQuery, recoveryCodeQuery } from "@/lib/student"

/** A code to write down. It is on the screen this once (D158, D159). */
export function CodeToKeep({
  code,
  children,
}: {
  code: string
  children?: React.ReactNode
}) {
  const [copied, setCopied] = useState<boolean>()
  return (
    <div
      data-recovery-code
      className="flex flex-col gap-3 rounded-task bg-info-tint p-3.5"
    >
      <h2 className="text-section">رمز الاستعادة الخاص بك</h2>
      <p className="text-question">
        <bdi dir="ltr" className="whitespace-nowrap">
          {code}
        </bdi>
      </p>
      <p className="text-body">
        اكتبه واحتفظ به في مكان آمن خارج هذا الجهاز. إذا نسيت كلمة المرور تعود
        به إلى حسابك. لا تعطه لأحد، ولا يظهر مرة ثانية.
      </p>
      <div className="flex flex-wrap gap-x-5">
        <Button
          variant="quiet"
          onClick={() =>
            navigator.clipboard
              .writeText(code)
              .then(() => setCopied(true))
              .catch(() => setCopied(false))
          }
        >
          انسخ الرمز
        </Button>
        {children}
      </div>
      <p role="status" className="text-body empty:hidden">
        {copied === true && "نُسخ الرمز."}
        {copied === false && "لم يُنسخ الرمز. اكتبه بيدك."}
      </p>
    </div>
  )
}

/** On «خطتي»: the code just issued, or a word to a student who has none. */
export function RecoveryReminder() {
  const queryClient = useQueryClient()
  const { data: code } = useQuery(newCodeQuery)
  const { data: status } = useQuery(recoveryCodeQuery)
  if (code)
    return (
      <div className="mt-5 max-w-140">
        <CodeToKeep code={code}>
          <Button
            variant="quiet"
            onClick={() =>
              queryClient.setQueryData(newCodeQuery.queryKey, null)
            }
          >
            حفظت الرمز
          </Button>
        </CodeToKeep>
      </div>
    )
  if (!status || status.issued_at) return null
  return (
    <div className="mt-5 max-w-140 rounded-task bg-info-tint px-3.5 py-2.5">
      <p className="text-body">
        ليس عندك رمز استعادة. به تعود إلى حسابك إذا نسيت كلمة المرور.
      </p>
      <Button asChild variant="quiet">
        <Link to="/recovery-code">خذ رمز الاستعادة</Link>
      </Button>
    </div>
  )
}

/** The end of a recovery. It signs nobody in: the ordinary log-in is next. */
export function RecoveredAccount({
  username,
  recovery_code,
}: {
  username: string
  recovery_code: string
}) {
  return (
    <div className="flex flex-col gap-5">
      <p role="status" className="rounded-task bg-correct-tint p-3.5 text-body">
        تغيّرت كلمة مرور الحساب <bdi dir="ltr">{username}</bdi>، وخرج من كل
        الأجهزة. عملك وباقتك كما هما.
      </p>
      <CodeToKeep code={recovery_code} />
      <Button asChild className="grid place-items-center text-center">
        <Link to="/login">ادخل إلى حسابك</Link>
      </Button>
    </div>
  )
}
