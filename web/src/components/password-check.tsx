import { zodResolver } from "@hookform/resolvers/zod"
import { useMutation, useQueryClient } from "@tanstack/react-query"
import { useForm } from "react-hook-form"

import { FormError } from "@/components/auth-screen"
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
import { ApiError } from "@/lib/api"
import { meQuery } from "@/lib/student"
import { apiErrorMessage, removeDeviceSchema } from "@/lib/validation"

/**
 * The password typed again before something that an open account alone may not
 * do (D159, D160). A wrong one is said at the field, and anything else under it.
 */
export function PasswordCheck<T>({
  confirm,
  onDone,
  onRefused,
  hint,
  label,
  busyLabel,
  autoFocus = true,
  onCancel,
}: {
  confirm: (password: string) => Promise<T>
  onDone?: (answer: T) => unknown
  /** For what only this action can be refused with. */
  onRefused?: (error: ApiError) => unknown
  hint: string
  label: string
  busyLabel: string
  /** Not when the student opened a page, and pressed nothing. */
  autoFocus?: boolean
  onCancel?: () => void
}) {
  const queryClient = useQueryClient()
  const form = useForm({
    resolver: zodResolver(removeDeviceSchema),
    defaultValues: { password: "" },
  })
  const check = useMutation({
    mutationFn: confirm,
    onSuccess: onDone,
    onError: async (error) => {
      if (!(error instanceof ApiError)) return
      if (error.code === "password_incorrect")
        form.setError(
          "password",
          { message: "كلمة المرور غير صحيحة. اكتبها مرة ثانية." },
          { shouldFocus: true },
        )
      // Signed out meanwhile: asking who is signed in leads to the log-in page.
      else if (error.status === 401)
        await queryClient.invalidateQueries(meQuery)
      else await onRefused?.(error)
    },
  })
  const wrong =
    check.error instanceof ApiError && check.error.code === "password_incorrect"

  return (
    <Form {...form}>
      <form
        noValidate
        data-password-check
        className="flex flex-col gap-3"
        onSubmit={form.handleSubmit(({ password }) => {
          if (!check.isPending) check.mutate(password)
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
                  autoFocus={autoFocus}
                  autoComplete="current-password"
                  {...field}
                />
              </FormControl>
              <FormMessage />
              <FormHint>{hint}</FormHint>
            </FormItem>
          )}
        />
        <FormError>
          {check.error && !wrong ? apiErrorMessage(check.error) : undefined}
        </FormError>
        <Button type="submit" aria-disabled={check.isPending}>
          {check.isPending ? busyLabel : label}
        </Button>
        {onCancel && (
          <Button variant="quiet" className="min-w-11" onClick={onCancel}>
            إلغاء
          </Button>
        )}
      </form>
    </Form>
  )
}
