import { zodResolver } from "@hookform/resolvers/zod"
import {
  useMutation,
  useQueryClient,
  useSuspenseQuery,
} from "@tanstack/react-query"
import { createFileRoute } from "@tanstack/react-router"
import { useForm } from "react-hook-form"

import { AccountPage } from "@/components/app/frame"
import { FormError } from "@/components/auth-screen"
import { CodeToKeep } from "@/components/recovery"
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
import { ApiError, takeRecoveryCode } from "@/lib/api"
import { meQuery, newCodeQuery, recoveryCodeQuery } from "@/lib/student"
import { useOperationId } from "@/lib/use-operation-id"
import { usePageTitle } from "@/lib/use-page-title"
import { dayAndTime } from "@/lib/utils"
import { apiErrorMessage, removeDeviceSchema } from "@/lib/validation"

/** D159: taking a recovery code, or replacing one that was lost. */
export const Route = createFileRoute("/_student/recovery-code")({
  loader: ({ context: { queryClient } }) =>
    queryClient.fetchQuery(recoveryCodeQuery),
  component: RecoveryCodePage,
})

function RecoveryCodePage() {
  usePageTitle("رمز الاستعادة")
  const queryClient = useQueryClient()
  const operationId = useOperationId()
  const { data } = useSuspenseQuery(recoveryCodeQuery)
  const form = useForm({
    resolver: zodResolver(removeDeviceSchema),
    defaultValues: { password: "" },
  })
  const taking = useMutation({
    mutationFn: ({ password }: { password: string }) =>
      takeRecoveryCode(password, operationId(password)),
    onSuccess: () => {
      form.reset()
      // The one shown on «لوحتي» after signing up is the old one now.
      queryClient.setQueryData(newCodeQuery.queryKey, null)
      return queryClient.invalidateQueries(recoveryCodeQuery)
    },
    onError: (error) => {
      if (!(error instanceof ApiError)) return
      if (error.code === "password_incorrect")
        form.setError(
          "password",
          { message: "كلمة المرور غير صحيحة. اكتبها مرة ثانية." },
          { shouldFocus: true },
        )
      else if (error.status === 401) queryClient.invalidateQueries(meQuery)
    },
  })
  const wrong =
    taking.error instanceof ApiError &&
    taking.error.code === "password_incorrect"
  const has = !!data.issued_at

  return (
    <AccountPage title="رمز الاستعادة" back="/devices">
      {taking.data ? (
        <CodeToKeep code={taking.data} />
      ) : (
        <>
          <p className="text-body">
            {data.issued_at
              ? `عندك رمز أُصدر في ${dayAndTime(data.issued_at)}. إذا ضاع فاستبدله، ويتوقف القديم فورًا.`
              : "ليس عندك رمز بعد. به تعود إلى حسابك إذا نسيت كلمة المرور."}
          </p>
          <Form {...form}>
            <form
              noValidate
              className="flex flex-col gap-3"
              onSubmit={form.handleSubmit((typed) => {
                if (!taking.isPending) taking.mutate(typed)
              })}
            >
              <FormField
                control={form.control}
                name="password"
                render={({ field }) => (
                  <FormItem>
                    <FormLabel>كلمة المرور</FormLabel>
                    <FormControl hasHint>
                      <PasswordInput
                        autoComplete="current-password"
                        {...field}
                      />
                    </FormControl>
                    <FormMessage />
                    <FormHint>اكتبها للتحقّق أنك صاحب الحساب.</FormHint>
                  </FormItem>
                )}
              />
              <FormError>
                {taking.error && !wrong
                  ? apiErrorMessage(taking.error)
                  : undefined}
              </FormError>
              <Button type="submit" aria-disabled={taking.isPending}>
                {taking.isPending
                  ? "جارٍ الإصدار…"
                  : has
                    ? "استبدال رمز الاستعادة"
                    : "خذ رمز الاستعادة"}
              </Button>
            </form>
          </Form>
        </>
      )}
    </AccountPage>
  )
}
