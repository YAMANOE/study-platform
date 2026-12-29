import { zodResolver } from "@hookform/resolvers/zod"
import {
  useMutation,
  useQueryClient,
  useSuspenseQuery,
} from "@tanstack/react-query"
import { createFileRoute, Link } from "@tanstack/react-router"
import { useForm } from "react-hook-form"

import { FormError } from "@/components/auth-screen"
import { Arrow } from "@/components/book/arrow"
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
      // The one shown on «خطتي» after signing up is the old one now.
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
    <div className="flex w-full max-w-140 flex-col gap-5 lg:mx-auto">
      <div className="flex items-center gap-1">
        <Link
          to="/devices"
          aria-label="رجوع"
          className="-ms-2.5 grid size-11 flex-none place-items-center rounded-chip"
        >
          <Arrow d="M4 12h16M14 6l6 6-6 6" />
        </Link>
        <h1 className="text-title">رمز الاستعادة</h1>
      </div>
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
    </div>
  )
}
