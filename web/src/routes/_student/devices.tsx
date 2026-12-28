import { zodResolver } from "@hookform/resolvers/zod"
import {
  useMutation,
  useQueryClient,
  useSuspenseQuery,
} from "@tanstack/react-query"
import { createFileRoute } from "@tanstack/react-router"
import { useState } from "react"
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
import { ArabicInput } from "@/components/ui/input"
import { PasswordInput } from "@/components/ui/password-input"
import { ApiError, addDevice, type Device, removeDevice } from "@/lib/api"
import { devicesQuery, forgetStudent, meQuery } from "@/lib/student"
import { useOperationId } from "@/lib/use-operation-id"
import { usePageTitle } from "@/lib/use-page-title"
import {
  addDeviceSchema,
  apiErrorMessage,
  removeDeviceSchema,
} from "@/lib/validation"

/** D160, «أجهزتي»: the registered devices, and removing or adding one. */
export const Route = createFileRoute("/_student/devices")({
  loader: ({ context }) => context.queryClient.ensureQueryData(devicesQuery),
  component: DevicesPage,
})

function DevicesPage() {
  usePageTitle("أجهزتي")
  const { data } = useSuspenseQuery(devicesQuery)
  const [removing, setRemoving] = useState<string>()
  const known = data.devices.some((device) => device.current)
  const full = data.devices.length >= data.limit

  return (
    <div className="flex max-w-140 flex-col gap-5">
      <div>
        <h1 className="text-title">أجهزتي</h1>
        <p className="mt-1.5 text-body text-ink-secondary">
          {data.devices.length === 0
            ? "لم تُسجَّل أجهزة بعد."
            : `سجّلت ${data.devices.length} من ${data.limit} أجهزة.`}
        </p>
      </div>
      {data.devices.length > 0 && (
        <ul>
          {data.devices.map((device) => (
            <li
              key={device.id}
              className="flex flex-col gap-3 border-t border-border py-3"
            >
              <DeviceRow
                device={device}
                removing={removing === device.id}
                onRemove={() => setRemoving(device.id)}
              />
              {removing === device.id && (
                <RemoveDevice
                  device={device}
                  onDone={() => setRemoving(undefined)}
                />
              )}
            </li>
          ))}
        </ul>
      )}
      {!known && full && (
        <p className="text-body">
          هذا الجهاز غير مسجّل. اختر جهازًا قديمًا لإزالته، ثم أضف هذا الجهاز.
        </p>
      )}
      {/* One primary button per screen: the open removal has it. */}
      {!known && !full && !removing && <AddDevice />}
    </div>
  )
}

function DeviceRow({
  device,
  removing,
  onRemove,
}: {
  device: Device
  removing: boolean
  onRemove: () => void
}) {
  return (
    <div className="flex items-center gap-5">
      <div className="min-w-0 flex-1">
        <h2 className="text-subject wrap-anywhere">
          <bdi>{device.name}</bdi>
        </h2>
        <p className="text-meta text-ink-secondary">
          {device.current
            ? "الجهاز الحالي"
            : `آخر نشاط: ${dayAndTime(device.last_activity_at)}`}
        </p>
      </div>
      {!removing && (
        <Button
          variant="quiet"
          className="flex-none self-center"
          aria-label={`إزالة الجهاز: ${device.name}`}
          onClick={onRemove}
        >
          إزالة الجهاز
        </Button>
      )}
    </div>
  )
}

function dayAndTime(iso: string) {
  const at = new Date(iso)
  const day = at.toLocaleDateString("ar-JO-u-nu-latn", {
    day: "numeric",
    month: "long",
  })
  const time = at.toLocaleTimeString("en-GB", {
    hour: "2-digit",
    minute: "2-digit",
  })
  return `${day}، ${time}`
}

function RemoveDevice({
  device,
  onDone,
}: {
  device: Device
  onDone: () => void
}) {
  const queryClient = useQueryClient()
  const operationId = useOperationId()
  const form = useForm({
    resolver: zodResolver(removeDeviceSchema),
    defaultValues: { password: "" },
  })
  const mutation = useMutation({
    mutationFn: (data: { id: string; password: string }) =>
      removeDevice(data, operationId(data)),
    onSuccess: async ({ current }) => {
      if (current) return forgetStudent(queryClient)
      await queryClient.invalidateQueries(devicesQuery)
      onDone()
    },
    onError: async (error) => {
      if (!(error instanceof ApiError)) return
      if (error.code === "password_incorrect") {
        form.setError(
          "password",
          { message: "كلمة المرور غير صحيحة. اكتبها مرة ثانية." },
          { shouldFocus: true },
        )
      } else if (error.status === 401) {
        // Signed out meanwhile: asking who is signed in leads to the log-in page.
        await queryClient.invalidateQueries(meQuery)
      } else if (error.code === "device_not_found") {
        // Removed from another device: the list no longer has it.
        await queryClient.invalidateQueries(devicesQuery)
        onDone()
      }
    },
  })
  const formError =
    mutation.error instanceof ApiError &&
    mutation.error.code === "password_incorrect"
      ? undefined
      : mutation.error

  return (
    <Form {...form}>
      <form
        noValidate
        className="flex flex-col gap-3"
        onSubmit={form.handleSubmit(({ password }) => {
          if (!mutation.isPending) mutation.mutate({ id: device.id, password })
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
                  autoFocus
                  autoComplete="current-password"
                  {...field}
                />
              </FormControl>
              <FormMessage />
              <FormHint>
                {device.current
                  ? "اكتبها للتحقّق. هذا جهازك الحالي، وستخرج من حسابك بعد إزالته."
                  : "اكتبها للتحقّق. تنتهي جلسة هذا الجهاز بعد إزالته."}
              </FormHint>
            </FormItem>
          )}
        />
        <FormError>
          {formError ? apiErrorMessage(formError) : undefined}
        </FormError>
        <Button type="submit" aria-disabled={mutation.isPending}>
          {mutation.isPending ? "جارٍ الإزالة…" : "أزل الجهاز وأنهِ جلسته"}
        </Button>
        <Button variant="quiet" className="min-w-11" onClick={onDone}>
          إلغاء
        </Button>
      </form>
    </Form>
  )
}

function AddDevice() {
  const queryClient = useQueryClient()
  const operationId = useOperationId()
  const form = useForm({
    resolver: zodResolver(addDeviceSchema),
    defaultValues: { name: "" },
  })
  const mutation = useMutation({
    mutationFn: ({ name }: { name: string }) =>
      addDevice(name, operationId(name)),
    // After a refusal too: the list then shows what changed, such as a third
    // device added elsewhere, and the page says to remove one.
    onSettled: () => queryClient.invalidateQueries(devicesQuery),
  })
  const signInAgain =
    mutation.error instanceof ApiError &&
    mutation.error.code === "sign_in_again"

  return (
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
          name="name"
          render={({ field }) => (
            <FormItem>
              <FormLabel>اسم هذا الجهاز</FormLabel>
              <FormControl hasHint>
                <ArabicInput autoComplete="off" {...field} />
              </FormControl>
              <FormMessage />
              <FormHint>مثل: هاتفي، أو تابلت العائلة.</FormHint>
            </FormItem>
          )}
        />
        <FormError>
          {signInAgain
            ? "سجّل الخروج ثم ادخل مرة ثانية لتضيف هذا الجهاز."
            : mutation.error
              ? apiErrorMessage(mutation.error)
              : undefined}
        </FormError>
        <Button type="submit" aria-disabled={mutation.isPending}>
          {mutation.isPending ? "جارٍ الإضافة…" : "أضف هذا الجهاز"}
        </Button>
      </form>
    </Form>
  )
}
