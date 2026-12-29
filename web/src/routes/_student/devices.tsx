import { zodResolver } from "@hookform/resolvers/zod"
import {
  useMutation,
  useQueryClient,
  useSuspenseQuery,
} from "@tanstack/react-query"
import { createFileRoute, Link } from "@tanstack/react-router"
import { useState } from "react"
import { useForm } from "react-hook-form"

import { FormError } from "@/components/auth-screen"
import { PasswordCheck } from "@/components/password-check"
import { MoveStudy, StudyingHere } from "@/components/study-device"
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
import {
  ApiError,
  addDevice,
  type Device,
  endSessions,
  type OpenSession,
  removeDevice,
} from "@/lib/api"
import { studyStop } from "@/lib/notices"
import {
  devicesQuery,
  forgetStudent,
  sessionsQuery,
  studyQuery,
} from "@/lib/student"
import { useOperationId } from "@/lib/use-operation-id"
import { usePageTitle } from "@/lib/use-page-title"
import { dayAndTime } from "@/lib/utils"
import { addDeviceSchema, apiErrorMessage } from "@/lib/validation"

/**
 * D160, «أجهزتي»: the registered devices, which of them studies, and where the
 * student is signed in.
 */
export const Route = createFileRoute("/_student/devices")({
  loader: ({ context: { queryClient } }) =>
    Promise.all([
      queryClient.ensureQueryData(devicesQuery),
      // Both change behind this page's back: another device can move study.
      queryClient.fetchQuery(studyQuery),
      queryClient.fetchQuery(sessionsQuery),
    ]),
  component: DevicesPage,
})

function DevicesPage() {
  usePageTitle("أجهزتي")
  const { data } = useSuspenseQuery(devicesQuery)
  const { data: study } = useSuspenseQuery(studyQuery)
  // One form at a time: the device being removed, or the session being ended.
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
                studying={study.active_device?.id === device.id}
                canStudy={device.current && !!study.active_device}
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
      <Sessions open={removing} onOpen={setRemoving} />
      <Button asChild variant="quiet">
        <Link to="/recovery-code">رمز الاستعادة</Link>
      </Button>
    </div>
  )
}

function DeviceRow({
  device,
  studying,
  canStudy,
  removing,
  onRemove,
}: {
  device: Device
  studying: boolean
  /** It is in use, and study can be moved to it. */
  canStudy: boolean
  removing: boolean
  onRemove: () => void
}) {
  return (
    <>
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
      {studying ? <StudyingHere /> : canStudy && !removing && <MoveStudy />}
    </>
  )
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
  return (
    <PasswordCheck
      hint={
        device.current
          ? "اكتبها للتحقّق. هذا جهازك الحالي، وستخرج من حسابك بعد إزالته."
          : "اكتبها للتحقّق. تنتهي جلسة هذا الجهاز بعد إزالته."
      }
      label="أزل الجهاز وأنهِ جلسته"
      busyLabel="جارٍ الإزالة…"
      confirm={(password) => {
        const data = { id: device.id, password }
        return removeDevice(data, operationId(data))
      }}
      onDone={async ({ current }) => {
        if (current) return forgetStudent(queryClient)
        // It may have been the one that studied, or the one in the way.
        studyStop.set(undefined)
        await Promise.all(
          [devicesQuery, studyQuery, sessionsQuery].map((one) =>
            queryClient.invalidateQueries({ queryKey: one.queryKey }),
          ),
        )
        onDone()
      }}
      onRefused={async ({ code }) => {
        if (code !== "device_not_found") return
        // Removed from another device: the list no longer has it.
        await queryClient.invalidateQueries(devicesQuery)
        onDone()
      }}
      onCancel={onDone}
    />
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
    onSettled: () => {
      studyStop.set(undefined)
      return Promise.all(
        [devicesQuery, studyQuery, sessionsQuery].map((one) =>
          queryClient.invalidateQueries({ queryKey: one.queryKey }),
        ),
      )
    },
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

const OTHERS = "others"

/** Where the student is signed in. Ending one leaves its device registered. */
function Sessions({
  open,
  onOpen,
}: {
  open?: string
  onOpen: (id?: string) => void
}) {
  const { data: sessions } = useSuspenseQuery(sessionsQuery)
  const others = sessions.filter(({ current }) => !current)
  return (
    <section className="flex flex-col gap-3">
      <div>
        <h2 className="text-section">الجلسات المفتوحة</h2>
        <p className="text-body text-ink-secondary">
          {others.length === 0
            ? "حسابك مفتوح هنا فقط."
            : "حسابك مفتوح في هذه الأماكن. إنهاء الجلسة لا يزيل الجهاز."}
        </p>
      </div>
      {others.length > 0 && (
        <ul aria-label="الجلسات المفتوحة">
          {sessions.map((session) => (
            <li
              key={session.id}
              className="flex flex-col gap-3 border-t border-border py-3"
            >
              <SessionRow
                session={session}
                ending={open === session.id}
                onEnd={() => onOpen(session.id)}
              />
              {open === session.id && (
                <EndSessions id={session.id} onDone={() => onOpen(undefined)} />
              )}
            </li>
          ))}
        </ul>
      )}
      {others.length > 1 &&
        (open === OTHERS ? (
          <EndSessions onDone={() => onOpen(undefined)} />
        ) : (
          <Button variant="quiet" onClick={() => onOpen(OTHERS)}>
            أنهِ كل الجلسات الأخرى
          </Button>
        ))}
    </section>
  )
}

function SessionRow({
  session: { device_name, last_activity_at, current },
  ending,
  onEnd,
}: {
  session: OpenSession
  ending: boolean
  onEnd: () => void
}) {
  return (
    <div className="flex items-center gap-5">
      <div className="min-w-0 flex-1">
        <p className="text-body wrap-anywhere">
          <bdi>{device_name}</bdi>
        </p>
        <p className="text-meta text-ink-secondary">
          {current
            ? "هذه الجلسة"
            : `آخر استخدام: ${dayAndTime(last_activity_at)}`}
        </p>
      </div>
      {!current && !ending && (
        <Button
          variant="quiet"
          className="flex-none self-center"
          aria-label={`إنهاء الجلسة: ${device_name}`}
          onClick={onEnd}
        >
          إنهاء الجلسة
        </Button>
      )}
    </div>
  )
}

function EndSessions({ id, onDone }: { id?: string; onDone: () => void }) {
  const queryClient = useQueryClient()
  const operationId = useOperationId()
  return (
    <PasswordCheck
      hint={
        id
          ? "اكتبها للتحقّق. يخرج حسابك من ذلك المكان فورًا."
          : "اكتبها للتحقّق. يخرج حسابك من كل مكان إلا هنا."
      }
      label={id ? "أنهِ الجلسة" : "أنهِ الجلسات الأخرى"}
      busyLabel="جارٍ الإنهاء…"
      confirm={(password) => {
        const data = { id, password }
        return endSessions(data, operationId(data))
      }}
      onDone={async () => {
        await queryClient.invalidateQueries(sessionsQuery)
        onDone()
      }}
      onRefused={async ({ code }) => {
        if (code !== "session_not_found") return
        // It ended by itself, which is what was asked for.
        await queryClient.invalidateQueries(sessionsQuery)
        onDone()
      }}
      onCancel={onDone}
    />
  )
}
