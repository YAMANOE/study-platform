import { useMutation, useQuery } from "@tanstack/react-query"
import { createFileRoute } from "@tanstack/react-router"

import { AuthScreen, FormError } from "@/components/auth-screen"
import { ConsentText, LinkToKeep } from "@/components/consent"
import { Button } from "@/components/ui/button"
import { ApiError, consentAsGuardian, openConsentLink } from "@/lib/api"
import { useLinkToken } from "@/lib/use-link-token"
import { useOperationId } from "@/lib/use-operation-id"
import { usePageTitle } from "@/lib/use-page-title"
import { dayAndTime } from "@/lib/utils"
import { apiErrorMessage } from "@/lib/validation"

/** What the student's link opens, for a guardian with no account (D246). */
export const Route = createFileRoute("/consent")({ component: GuardianScreen })

const REASONS: Record<string, string | undefined> = {
  consent_link_invalid:
    "هذا الرابط غير صحيح. اطلب من الطالب أن يرسله مرة ثانية.",
  consent_link_expired:
    "انتهت مدة هذا الرابط. اطلب من الطالب أن ينشئ رابطًا جديدًا.",
  consent_link_used: "استُعمل هذا الرابط من قبل، وسُجّلت الموافقة.",
  consent_already_given: "سُجّلت الموافقة لهذا الطالب من قبل.",
  consent_text_changed: "تغيّر النص بعد أن فتحت الصفحة. اقرأه من جديد ثم وافق.",
}

const reasonOf = (error: unknown) =>
  error instanceof ApiError ? REASONS[error.code ?? ""] : undefined

function GuardianScreen() {
  usePageTitle("موافقة ولي الأمر")
  const token = useLinkToken()
  return (
    <AuthScreen title="موافقة ولي الأمر">
      {/* Another link in the same tab starts again. */}
      <Guardian key={token} token={token} />
    </AuthScreen>
  )
}

function Guardian({ token }: { token: string }) {
  const operationId = useOperationId()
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
      if (error instanceof ApiError && error.code === "consent_text_changed")
        page.refetch()
    },
  })

  if (giving.data)
    return (
      <div className="flex flex-col gap-5">
        <p
          role="status"
          className="rounded-task bg-correct-tint p-3.5 text-body"
        >
          سُجّلت موافقتك في {dayAndTime(giving.data.given_at)}. شكرًا لك.
        </p>
        <p className="text-body">
          احتفظ بهذا الرابط. به تسحب موافقتك متى أردت دون حساب، ولا يظهر مرة
          ثانية.
        </p>
        <LinkToKeep
          label="رابط سحب الموافقة"
          link={giving.data.withdrawal_link}
        />
      </div>
    )
  if (!token)
    return (
      <p role="alert" className="text-body">
        الرابط ناقص. افتحه كما وصلك من الطالب، أو اطلب منه أن يرسله مرة ثانية.
      </p>
    )
  if (page.error) {
    const reason = reasonOf(page.error)
    return (
      <div className="flex flex-col gap-3">
        <p role="alert" className="text-body">
          {reason ?? apiErrorMessage(page.error)}
        </p>
        {!reason && (
          <Button onClick={() => page.refetch()}>حاول مرة ثانية</Button>
        )}
      </div>
    )
  }
  if (!page.data)
    return (
      <p role="status" className="text-body">
        جارٍ التحميل…
      </p>
    )

  const { student_name, text, text_version, expires_at } = page.data
  return (
    <div className="flex flex-col gap-5">
      <div>
        <p className="text-section">
          الطالب: <bdi>{student_name}</bdi>
        </p>
        <p className="text-meta text-ink-secondary">
          الرابط صالح حتى {dayAndTime(expires_at)}.
        </p>
      </div>
      <ConsentText text={text} version={text_version} />
      <FormError>
        {giving.isError
          ? (reasonOf(giving.error) ?? apiErrorMessage(giving.error))
          : undefined}
      </FormError>
      <Button
        aria-disabled={giving.isPending || page.isFetching}
        onClick={() => {
          if (!giving.isPending && !page.isFetching) giving.mutate(text_version)
        }}
      >
        {giving.isPending ? "جارٍ التسجيل…" : "أوافق"}
      </Button>
    </div>
  )
}
