import { zodResolver } from "@hookform/resolvers/zod"
import { useMutation, useQueryClient } from "@tanstack/react-query"
import {
  createFileRoute,
  Link,
  redirect,
  useNavigate,
} from "@tanstack/react-router"
import { useForm } from "react-hook-form"

import { AuthScreen, FormError } from "@/components/auth-screen"
import { Button } from "@/components/ui/button"
import {
  Form,
  FormControl,
  FormField,
  FormItem,
  FormLabel,
  FormMessage,
} from "@/components/ui/form"
import { Input } from "@/components/ui/input"
import { PasswordInput } from "@/components/ui/password-input"
import { ApiError, type Credentials, login, logout } from "@/lib/api"
import { meQuery } from "@/lib/student"
import { usePageTitle } from "@/lib/use-page-title"
import { apiErrorMessage, loginSchema } from "@/lib/validation"

export const Route = createFileRoute("/login")({
  beforeLoad: async ({ context }) => {
    // If the API does not answer, still show the form: it reports the problem.
    const me = await context.queryClient
      .ensureQueryData(meQuery)
      .catch(() => null)
    if (me) throw redirect({ to: "/" })
  },
  component: LoginPage,
})

const NOT_A_STUDENT = "هذا الحساب ليس حساب طالب. ادخل بحساب طالب."

function errorMessage(error: Error) {
  if (error instanceof ApiError && error.status === 401) {
    return "اسم المستخدم أو كلمة المرور غير صحيحة. راجعهما ثم حاول مرة ثانية."
  }
  if (error.message === NOT_A_STUDENT) return NOT_A_STUDENT
  return apiErrorMessage(error)
}

function LoginPage() {
  usePageTitle("تسجيل الدخول")
  const navigate = useNavigate()
  const queryClient = useQueryClient()
  const form = useForm({
    resolver: zodResolver(loginSchema),
    defaultValues: { username: "", password: "" },
  })
  const mutation = useMutation({
    mutationFn: async (data: Credentials) => {
      await login(data)
      const me = await queryClient.fetchQuery({ ...meQuery, staleTime: 0 })
      if (!me) {
        await logout()
        throw new Error(NOT_A_STUDENT)
      }
    },
    onSuccess: () => navigate({ to: "/" }),
  })

  return (
    <AuthScreen title="ادخل إلى حسابك">
      <Form {...form}>
        <form
          noValidate
          className="flex flex-col gap-5"
          onSubmit={form.handleSubmit((data) => {
            if (!mutation.isPending) mutation.mutate(data)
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
            name="password"
            render={({ field }) => (
              <FormItem>
                <FormLabel>كلمة المرور</FormLabel>
                <FormControl>
                  <PasswordInput autoComplete="current-password" {...field} />
                </FormControl>
                <FormMessage />
              </FormItem>
            )}
          />
          <FormError>
            {mutation.isError ? errorMessage(mutation.error) : undefined}
          </FormError>
          <Button type="submit" aria-disabled={mutation.isPending}>
            {mutation.isPending ? "جارٍ الدخول…" : "دخول"}
          </Button>
          <Button asChild variant="quiet">
            <Link to="/signup">أنشئ حسابًا جديدًا</Link>
          </Button>
          <Button asChild variant="quiet">
            <Link to="/recover">نسيت كلمة المرور</Link>
          </Button>
        </form>
      </Form>
    </AuthScreen>
  )
}
