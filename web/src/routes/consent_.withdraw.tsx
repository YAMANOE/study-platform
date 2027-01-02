import { useMutation } from "@tanstack/react-query"
import { createFileRoute } from "@tanstack/react-router"

import { AuthScreen, FormError } from "@/components/auth-screen"
import { Button } from "@/components/ui/button"
import { ApiError, withdrawAsGuardian } from "@/lib/api"
import { useLinkToken } from "@/lib/use-link-token"
import { useOperationId } from "@/lib/use-operation-id"
import { usePageTitle } from "@/lib/use-page-title"
import { apiErrorMessage } from "@/lib/validation"

/** What the withdrawal link opens: it withdraws only when asked to (D246). */
export const Route = createFileRoute("/consent_/withdraw")({
  component: WithdrawScreen,
})

const REASONS: Record<string, string | undefined> = {
  consent_link_invalid: "هذا الرابط غير صحيح. افتحه كما حفظته.",
  no_consent: "سُحبت هذه الموافقة من قبل. لا شيء آخر مطلوب منك.",
}

function WithdrawScreen() {
  usePageTitle("سحب الموافقة")
  const token = useLinkToken()
  return (
    <AuthScreen title="سحب الموافقة">
      <Withdraw key={token} token={token} />
    </AuthScreen>
  )
}

function Withdraw({ token }: { token: string }) {
  const operationId = useOperationId()
  const { mutate, isPending, isSuccess, error } = useMutation({
    mutationFn: () => withdrawAsGuardian(token, operationId(token)),
  })
  if (isSuccess)
    return (
      <p role="status" className="text-body">
        سُحبت الموافقة. بقي الدرس التجريبي فقط متاحًا للطالب.
      </p>
    )
  if (!token)
    return (
      <p role="alert" className="text-body">
        الرابط ناقص. افتح رابط سحب الموافقة كما حفظته.
      </p>
    )
  const reason =
    error instanceof ApiError ? REASONS[error.code ?? ""] : undefined
  return (
    <div className="flex flex-col gap-5">
      <p className="text-body">
        بعد السحب يبقى الدرس التجريبي فقط متاحًا للطالب. وإذا أردت الموافقة من
        جديد، يرسل لك الطالب رابطًا آخر.
      </p>
      <FormError>
        {error ? (reason ?? apiErrorMessage(error)) : undefined}
      </FormError>
      {!reason && (
        <Button
          aria-disabled={isPending}
          onClick={() => {
            if (!isPending) mutate()
          }}
        >
          {isPending ? "جارٍ السحب…" : "اسحب موافقتي"}
        </Button>
      )}
    </div>
  )
}
