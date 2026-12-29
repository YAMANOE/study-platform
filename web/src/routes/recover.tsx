import { zodResolver } from "@hookform/resolvers/zod"
import { useMutation } from "@tanstack/react-query"
import { createFileRoute, Link } from "@tanstack/react-router"
import { useForm } from "react-hook-form"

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
import { Input } from "@/components/ui/input"
import { PasswordInput } from "@/components/ui/password-input"
import { ApiError, recoverWithCode } from "@/lib/api"
import { useOperationId } from "@/lib/use-operation-id"
import { usePageTitle } from "@/lib/use-page-title"
import { apiErrorMessage, recoverSchema } from "@/lib/validation"

/** «نسيت كلمة المرور» (D158): back in with the student's own code. */
export const Route = createFileRoute("/recover")({ component: RecoverPage })

function messageOf(error: unknown) {
  const { status, code } =
    error instanceof ApiError ? error : { status: undefined, code: undefined }
  if (code === "recovery_refused")
    return "اسم المستخدم أو رمز الاستعادة غير صحيح. راجعهما ثم حاول مرة ثانية."
  if (status === 422)
    return "كلمة المرور الجديدة غير مقبولة. اختر 8 خانات على الأقل، ومختلفة عن اسم المستخدم."
  return apiErrorMessage(error)
}

function RecoverPage() {
  usePageTitle("نسيت كلمة المرور")
  const operationId = useOperationId()
  const form = useForm({
    resolver: zodResolver(recoverSchema),
    defaultValues: { username: "", recovery_code: "", new_password: "" },
  })
  const recovery = useMutation({
    mutationFn: (data: Parameters<typeof recoverWithCode>[0]) =>
      recoverWithCode(data, operationId(data)),
  })
  if (recovery.data)
    return (
      <AuthScreen title="تغيّرت كلمة المرور">
        <RecoveredAccount {...recovery.data} />
      </AuthScreen>
    )
  return (
    <AuthScreen title="نسيت كلمة المرور">
      <Form {...form}>
        <form
          noValidate
          className="flex flex-col gap-5"
          onSubmit={form.handleSubmit((data) => {
            if (!recovery.isPending) recovery.mutate(data)
          })}
        >
          <FormField
            control={form.control}
            name="username"
            render={({ field }) => (
              <FormItem>
                <FormLabel>اسم المستخدم</FormLabel>
                <FormControl>
                  <Input
                    autoComplete="username"
                    autoCapitalize="none"
                    spellCheck={false}
                    {...field}
                  />
                </FormControl>
                <FormMessage />
              </FormItem>
            )}
          />
          <FormField
            control={form.control}
            name="recovery_code"
            render={({ field }) => (
              <FormItem>
                <FormLabel>رمز الاستعادة</FormLabel>
                <FormControl hasHint>
                  <Input
                    autoComplete="off"
                    autoCapitalize="characters"
                    spellCheck={false}
                    {...field}
                  />
                </FormControl>
                <FormMessage />
                <FormHint>
                  الرمز الذي أخذته عند إنشاء حسابك. رمز أخيك لا يفتح حسابك.
                </FormHint>
              </FormItem>
            )}
          />
          <FormField
            control={form.control}
            name="new_password"
            render={({ field }) => (
              <FormItem>
                <FormLabel>كلمة المرور الجديدة</FormLabel>
                <FormControl hasHint>
                  <PasswordInput autoComplete="new-password" {...field} />
                </FormControl>
                <FormMessage />
                <FormHint>
                  8 خانات على الأقل. يخرج حسابك من كل الأجهزة بعد تغييرها.
                </FormHint>
              </FormItem>
            )}
          />
          <FormError>
            {recovery.error ? messageOf(recovery.error) : undefined}
          </FormError>
          <Button type="submit" aria-disabled={recovery.isPending}>
            {recovery.isPending ? "جارٍ التغيير…" : "غيّر كلمة المرور"}
          </Button>
          <div>
            <Button asChild variant="quiet">
              <Link to="/recover/help">ضاع الرمز، أو نسيت اسم المستخدم</Link>
            </Button>
            <Button asChild variant="quiet">
              <Link to="/login">ارجع إلى تسجيل الدخول</Link>
            </Button>
          </div>
        </form>
      </Form>
    </AuthScreen>
  )
}
