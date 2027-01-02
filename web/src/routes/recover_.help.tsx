import { zodResolver } from "@hookform/resolvers/zod"
import { useMutation } from "@tanstack/react-query"
import { createFileRoute, Link } from "@tanstack/react-router"
import { useForm } from "react-hook-form"

import { AuthScreen, FormError } from "@/components/auth-screen"
import { LinkToKeep } from "@/components/consent"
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
import { ArabicInput, Input } from "@/components/ui/input"
import { askForRecovery } from "@/lib/api"
import { useOperationId } from "@/lib/use-operation-id"
import { usePageTitle } from "@/lib/use-page-title"
import { apiErrorMessage, recoveryRequestSchema } from "@/lib/validation"

/** For a student who lost the code too, or forgot the username (D158, D165). */
export const Route = createFileRoute("/recover_/help")({
  component: AskForHelp,
})

function AskForHelp() {
  usePageTitle("طلب استعادة الحساب")
  const operationId = useOperationId()
  const form = useForm({
    resolver: zodResolver(recoveryRequestSchema),
    defaultValues: { username: "", statement: "" },
  })
  const asking = useMutation({
    mutationFn: (data: Parameters<typeof askForRecovery>[0]) =>
      askForRecovery(data, operationId(data)),
  })
  if (asking.data)
    return (
      <AuthScreen title="وصل طلبك">
        <div className="flex flex-col gap-5">
          <p
            role="status"
            className="rounded-task bg-correct-tint p-3.5 text-body"
          >
            رقم الطلب: <bdi dir="ltr">{asking.data.reference}</bdi>. يراجعه موظف
            مخوّل ليتأكّد أنك صاحب الحساب. لا يتغيّر الحساب قبل ذلك.
          </p>
          <p className="text-body">
            احتفظ بهذا الرابط ولا تعطه لأحد. منه تعرف أين وصل طلبك، وتختار كلمة
            مرور جديدة بعد الموافقة.
          </p>
          <LinkToKeep label="رابط متابعة الطلب" link={asking.data.link} />
        </div>
      </AuthScreen>
    )
  return (
    <AuthScreen title="طلب استعادة الحساب">
      <Form {...form}>
        <form
          noValidate
          className="flex flex-col gap-5"
          onSubmit={form.handleSubmit(({ username, statement }) => {
            if (!asking.isPending)
              asking.mutate({ username: username || null, statement })
          })}
        >
          <p className="text-body">
            لا يطلب منك أحد كلمة المرور أو رمز الاستعادة، فلا تكتبهما هنا. رقم
            هاتف العائلة وحده لا يثبت أن الحساب لك.
          </p>
          <FormField
            control={form.control}
            name="username"
            render={({ field }) => (
              <FormItem>
                <FormLabel>اسم المستخدم (إذا كنت تتذكّره)</FormLabel>
                <FormControl>
                  <Input
                    autoComplete="username"
                    autoCapitalize="none"
                    spellCheck={false}
                    maxLength={32}
                    {...field}
                  />
                </FormControl>
                <FormMessage />
              </FormItem>
            )}
          />
          <FormField
            control={form.control}
            name="statement"
            render={({ field }) => (
              <FormItem>
                <FormLabel>ماذا تعرف عن حسابك؟</FormLabel>
                <FormControl hasHint>
                  <ArabicInput autoComplete="off" {...field} />
                </FormControl>
                <FormMessage />
                <FormHint>
                  مثل: اسمك وصفّك، ومدرستك إذا فعّلت حسابك منها، ومرجع دفع سابق.
                </FormHint>
              </FormItem>
            )}
          />
          <FormError>
            {asking.error ? apiErrorMessage(asking.error) : undefined}
          </FormError>
          <Button type="submit" aria-disabled={asking.isPending}>
            {asking.isPending ? "جارٍ الإرسال…" : "أرسل الطلب"}
          </Button>
          <Button asChild variant="quiet">
            <Link to="/recover">عندي رمز الاستعادة</Link>
          </Button>
        </form>
      </Form>
    </AuthScreen>
  )
}
