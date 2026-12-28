import { zodResolver } from "@hookform/resolvers/zod"
import { useMutation, useQueryClient } from "@tanstack/react-query"
import {
  createFileRoute,
  Link,
  redirect,
  useNavigate,
} from "@tanstack/react-router"
import { useRef } from "react"
import { useForm } from "react-hook-form"

import { AuthScreen, FormError } from "@/components/auth-screen"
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
import { ApiError, login, type Registration, register } from "@/lib/api"
import { meQuery } from "@/lib/student"
import { usePageTitle } from "@/lib/use-page-title"
import { apiErrorMessage, signupSchema } from "@/lib/validation"

export const Route = createFileRoute("/signup")({
  beforeLoad: async ({ context }) => {
    // If the API does not answer, still show the form: it reports the problem.
    const me = await context.queryClient
      .ensureQueryData(meQuery)
      .catch(() => null)
    if (me) throw redirect({ to: "/" })
  },
  component: SignupPage,
})

function SignupPage() {
  usePageTitle("حساب جديد")
  const navigate = useNavigate()
  const queryClient = useQueryClient()
  const operation = useRef({ body: "", id: "" })
  const form = useForm({
    resolver: zodResolver(signupSchema),
    defaultValues: { username: "", password: "", family_phone: "" },
  })
  const mutation = useMutation({
    mutationFn: async (data: Registration) => {
      // Sending the same details again is a retry, so it keeps its id.
      const body = JSON.stringify(data)
      if (operation.current.body !== body) {
        operation.current = { body, id: crypto.randomUUID() }
      }
      await register(data, operation.current.id)
      await login(data)
      await queryClient.fetchQuery({ ...meQuery, staleTime: 0 })
    },
    onSuccess: () => navigate({ to: "/" }),
    onError: (error) => {
      if (error instanceof ApiError && error.code === "username_taken") {
        form.setError(
          "username",
          { message: "اسم المستخدم هذا مأخوذ. اختر اسمًا آخر." },
          { shouldFocus: true },
        )
      }
    },
  })
  const formError =
    mutation.error instanceof ApiError &&
    mutation.error.code === "username_taken"
      ? undefined
      : mutation.error

  return (
    <AuthScreen title="أنشئ حسابك">
      <Form {...form}>
        <form
          noValidate
          className="flex flex-col gap-5"
          onSubmit={form.handleSubmit(({ family_phone, ...data }) => {
            if (mutation.isPending) return
            mutation.mutate(family_phone ? { ...data, family_phone } : data)
          })}
        >
          <FormField
            control={form.control}
            name="username"
            render={({ field }) => (
              <FormItem>
                <FormLabel>اسم المستخدم</FormLabel>
                <FormControl hasHint>
                  <Input
                    autoComplete="username"
                    autoCapitalize="none"
                    spellCheck={false}
                    {...field}
                  />
                </FormControl>
                <FormMessage />
                <FormHint>أحرف إنجليزية وأرقام. تدخل به كل مرة.</FormHint>
              </FormItem>
            )}
          />
          <FormField
            control={form.control}
            name="password"
            render={({ field }) => (
              <FormItem>
                <FormLabel>كلمة المرور</FormLabel>
                <FormControl hasHint>
                  <PasswordInput autoComplete="new-password" {...field} />
                </FormControl>
                <FormMessage />
                <FormHint>
                  8 خانات على الأقل، فيها حرف إنجليزي كبير وحرف صغير ورقم ورمز.
                </FormHint>
              </FormItem>
            )}
          />
          <FormField
            control={form.control}
            name="family_phone"
            render={({ field }) => (
              <FormItem>
                <FormLabel>رقم هاتف العائلة (اختياري)</FormLabel>
                <FormControl hasHint>
                  <Input type="tel" autoComplete="tel" {...field} />
                </FormControl>
                <FormMessage />
                <FormHint>يمكن للإخوة استخدام الرقم نفسه.</FormHint>
              </FormItem>
            )}
          />
          <FormError>
            {formError ? apiErrorMessage(formError) : undefined}
          </FormError>
          <Button type="submit" aria-disabled={mutation.isPending}>
            {mutation.isPending ? "جارٍ إنشاء الحساب…" : "أنشئ الحساب"}
          </Button>
          <Button asChild variant="quiet">
            <Link to="/login">عندي حساب، أريد الدخول</Link>
          </Button>
        </form>
      </Form>
    </AuthScreen>
  )
}
