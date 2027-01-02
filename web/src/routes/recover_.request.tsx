import { zodResolver } from "@hookform/resolvers/zod"
import { useMutation, useQuery } from "@tanstack/react-query"
import { createFileRoute, Link } from "@tanstack/react-router"
import { useForm } from "react-hook-form"
import { z } from "zod"

import { AuthScreen, FormError } from "@/components/auth-screen"
import { RecoveredAccount } from "@/components/recovery"
import { Button } from "@/components/ui/button"
import {
  Form,
  FormControl,
  FormField,
  FormHint,
  FormItem,
  FormLabel,
  FormMessage,
} from "@/components/ui/form"
import { PasswordInput } from "@/components/ui/password-input"
import {
  ApiError,
  completeRecovery,
  openRecovery,
  type RecoveryStatus,
} from "@/lib/api"
import { useLinkToken } from "@/lib/use-link-token"
import { useOperationId } from "@/lib/use-operation-id"
import { usePageTitle } from "@/lib/use-page-title"
import { dayAndTime } from "@/lib/utils"
import { apiErrorMessage, newPasswordSchema } from "@/lib/validation"

/** Where a request to recover an account stands, and the new password. */
export const Route = createFileRoute("/recover_/request")({
  component: RequestScreen,
})

const STATES: Record<RecoveryStatus["state"], string> = {
  open: "طلبك قيد المراجعة. لم يتغيّر الحساب.",
  referred:
    "طلبك يحتاج مراجعة إضافية، لأن بعض المعلومات متعارضة. لم يتغيّر الحساب.",
  // Approved, and past its time: one still good shows the form.
  approved: "انتهت مدة الموافقة على هذا الطلب. أرسل طلبًا جديدًا.",
  refused: "لم نستطع التأكّد أن الحساب لك، فلم يتغيّر فيه شيء.",
  completed: "استُعمل هذا الطلب، وتغيّرت كلمة المرور.",
}

function RequestScreen() {
  usePageTitle("طلب استعادة الحساب")
  const token = useLinkToken()
  return <FollowedRequest key={token} token={token} />
}

function FollowedRequest({ token }: { token: string }) {
  const operationId = useOperationId()
  const request = useQuery({
    queryKey: ["recovery-request", token],
    queryFn: () => openRecovery(token),
    enabled: !!token,
    gcTime: 0,
  })
  const form = useForm({
    resolver: zodResolver(z.object({ new_password: newPasswordSchema })),
    defaultValues: { new_password: "" },
  })
  const completing = useMutation({
    mutationFn: ({ new_password }: { new_password: string }) => {
      const data = { token, new_password }
      return completeRecovery(data, operationId(data))
    },
    onError: () => request.refetch(),
  })

  if (completing.data)
    return (
      <AuthScreen title="تغيّرت كلمة المرور">
        <RecoveredAccount {...completing.data} />
      </AuthScreen>
    )
  const missing =
    !token ||
    (request.error instanceof ApiError &&
      request.error.code === "recovery_request_not_found")
  return (
    <AuthScreen title="طلب استعادة الحساب">
      <div className="flex flex-col gap-5">
        {missing ? (
          <p role="alert" className="text-body">
            هذا الرابط غير صحيح. افتحه كما أخذته عند إرسال الطلب.
          </p>
        ) : request.error ? (
          <>
            <p role="alert" className="text-body">
              {apiErrorMessage(request.error)}
            </p>
            <Button onClick={() => request.refetch()}>حاول مرة ثانية</Button>
          </>
        ) : !request.data ? (
          <p role="status" className="text-body">
            جارٍ التحميل…
          </p>
        ) : (
          <>
            <p className="text-meta text-ink-secondary">
              رقم الطلب: <bdi dir="ltr">{request.data.reference}</bdi>، أُرسل في{" "}
              {dayAndTime(request.data.asked_at)}.
            </p>
            {request.data.usable ? (
              <Form {...form}>
                <form
                  noValidate
                  className="flex flex-col gap-5"
                  onSubmit={form.handleSubmit((data) => {
                    if (!completing.isPending) completing.mutate(data)
                  })}
                >
                  <p role="status" className="text-body">
                    تأكّدنا أن الحساب لك. اختر كلمة مرور جديدة قبل{" "}
                    {dayAndTime(request.data.approved_until ?? "")}.
                  </p>
                  <FormField
                    control={form.control}
                    name="new_password"
                    render={({ field }) => (
                      <FormItem>
                        <FormLabel>كلمة المرور الجديدة</FormLabel>
                        <FormControl hasHint>
                          <PasswordInput
                            autoComplete="new-password"
                            {...field}
                          />
                        </FormControl>
                        <FormMessage />
                        <FormHint>
                          8 خانات على الأقل. يخرج حسابك من كل الأجهزة بعد
                          تغييرها.
                        </FormHint>
                      </FormItem>
                    )}
                  />
                  <FormError>
                    {completing.error
                      ? completing.error instanceof ApiError &&
                        completing.error.status === 422
                        ? "كلمة المرور الجديدة غير مقبولة. اختر 8 خانات على الأقل، ومختلفة عن اسم المستخدم."
                        : apiErrorMessage(completing.error)
                      : undefined}
                  </FormError>
                  <Button type="submit" aria-disabled={completing.isPending}>
                    {completing.isPending ? "جارٍ التغيير…" : "غيّر كلمة المرور"}
                  </Button>
                </form>
              </Form>
            ) : (
              <p role="status" className="text-body">
                {STATES[request.data.state]}
              </p>
            )}
          </>
        )}
        <Button asChild variant="quiet">
          <Link to="/login">ارجع إلى تسجيل الدخول</Link>
        </Button>
      </div>
    </AuthScreen>
  )
}
