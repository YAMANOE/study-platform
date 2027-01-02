import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import { Link, useRouter } from "@tanstack/react-router"
import { useId, useState } from "react"

import { FormError } from "@/components/auth-screen"
import { LockIcon } from "@/components/locked"
import { Button } from "@/components/ui/button"
import { PasswordInput } from "@/components/ui/password-input"
import { ApiError, moveStudyHere, type StudyDevice } from "@/lib/api"
import { type StudyStop, studyStop } from "@/lib/notices"
import { placesQuery, resumeWork } from "@/lib/practice"
import { devicesQuery, meQuery, sessionsQuery, studyQuery } from "@/lib/student"
import { useOperationId } from "@/lib/use-operation-id"
import { cn, dayAndTime } from "@/lib/utils"
import { apiErrorMessage } from "@/lib/validation"

/**
 * In place of a page this device may not study on now (D160): where study is,
 * and moving it here. It is no error, so it looks like none.
 */
export function StudyElsewhere({
  stop,
  level = 1,
}: {
  stop: StudyStop
  level?: 1 | 3
}) {
  const Heading = `h${level}` as const
  const elsewhere = stop.code === "study_on_another_device"
  return (
    <div data-study-stop={stop.code} className="flex flex-col gap-3">
      <span className="grid size-14 place-items-center rounded-full bg-brand-tint text-brand-link">
        <LockIcon />
      </span>
      <Heading className="text-title">
        {elsewhere ? "دراستك مفتوحة على جهاز آخر" : "هذا الجهاز غير مسجّل"}
      </Heading>
      <p role="status" className="text-body">
        {stop.message}
      </p>
      {elsewhere ? <MoveStudy primary /> : <ToDevices />}
    </div>
  )
}

/** The same in a few lines, over work that stays on the screen. */
export function StudyNote({
  stop,
  children,
}: {
  stop: StudyStop
  children?: React.ReactNode
}) {
  return (
    <div
      data-study-stop={stop.code}
      role="status"
      className="flex items-start gap-3 rounded-task bg-brand-tint px-3.5 py-2.5"
    >
      <LockIcon className="mt-0.5 text-brand-link" />
      <div className="min-w-0 flex-1">
        <p className="text-body">{stop.message}</p>
        {children}
        {stop.code === "study_on_another_device" ? (
          <MoveStudy />
        ) : (
          <ToDevices quiet />
        )}
      </div>
    </div>
  )
}

function ToDevices({ quiet = false }: { quiet?: boolean }) {
  return (
    <Button
      asChild
      variant={quiet ? "quiet" : "primary"}
      className={
        quiet
          ? undefined
          : "grid place-items-center text-center lg:min-w-60 lg:self-start"
      }
    >
      <Link to="/devices">افتح أجهزتي</Link>
    </Button>
  )
}

/** Asked for, then confirmed: signing in alone never moves study. */
export function MoveStudy({ primary = false }: { primary?: boolean }) {
  const [asked, setAsked] = useState(false)
  if (asked) return <ConfirmMove onDone={() => setAsked(false)} />
  return (
    <Button
      variant={primary ? "primary" : "quiet"}
      className={primary ? "lg:min-w-60 lg:self-start" : undefined}
      onClick={() => setAsked(true)}
    >
      انقل الدراسة إلى هنا
    </Button>
  )
}

function ConfirmMove({ onDone }: { onDone: () => void }) {
  const id = useId()
  const router = useRouter()
  const queryClient = useQueryClient()
  const operationId = useOperationId()
  // Asked now, and not from memory: the student confirms what is true.
  const study = useQuery({ ...studyQuery, staleTime: 0 })
  const places = useQuery({ ...placesQuery, staleTime: 0 })
  const [password, setPassword] = useState("")
  const move = useMutation({
    mutationFn: async (seen: StudyDevice) => {
      const asked = { version: seen.version, ...(password && { password }) }
      return moveStudyHere(asked, operationId(asked))
    },
    onSuccess: async (now) => {
      queryClient.setQueryData(studyQuery.queryKey, now)
      studyStop.set(undefined)
      resumeWork()
      await Promise.all([
        queryClient.invalidateQueries(devicesQuery),
        queryClient.invalidateQueries(sessionsQuery),
        // What was refused is asked for again, here and in the page's loader.
        queryClient.resetQueries({
          predicate: ({ state }) => state.status === "error",
        }),
      ])
      await router.invalidate()
      onDone()
    },
    onError: (error) => {
      if (!(error instanceof ApiError)) return
      if (error.status === 401) queryClient.invalidateQueries(meQuery)
      // Another device was faster, or the password is needed after all.
      else queryClient.invalidateQueries(studyQuery)
    },
  })

  if (study.error)
    return (
      <div className="flex flex-col gap-1">
        <p role="alert" className="text-body">
          {apiErrorMessage(study.error)}
        </p>
        <Button variant="quiet" onClick={() => study.refetch()}>
          حاول مرة ثانية
        </Button>
      </div>
    )
  if (!study.data || !study.isFetchedAfterMount || places.isLoading)
    return (
      <p role="status" className="text-body">
        جارٍ التحميل…
      </p>
    )

  const { active_device: device, password_needed, password_reason } = study.data
  const wrong =
    move.error instanceof ApiError && move.error.code === "password_incorrect"
  const needed =
    password_needed ||
    (move.error instanceof ApiError &&
      move.error.code === "study_confirmation_required")
  const saved = places.data
    ?.map(({ saved_at }) => saved_at)
    .filter((at) => at !== undefined)
    .sort((a, b) => Date.parse(a) - Date.parse(b))
    .at(-1)
  return (
    <form
      noValidate
      data-confirm-move
      className="flex flex-col gap-3 rounded-task bg-warning-tint p-3.5"
      onSubmit={(event) => {
        event.preventDefault()
        if (!move.isPending && (!needed || password)) move.mutate(study.data)
      }}
    >
      <p className="text-body">
        {device ? (
          <>
            تتوقف الدراسة على «<bdi>{device.name}</bdi>» وتكمل من هنا من آخر عمل
            محفوظ. ما لم يُحفظ هناك يبقى على شاشته.
          </>
        ) : (
          "لا يدرس أي جهاز الآن. تكمل من هنا من آخر عمل محفوظ."
        )}
      </p>
      <p className="text-meta text-ink-secondary">
        {saved
          ? `آخر موضع محفوظ: ${dayAndTime(saved)}.`
          : "لا يوجد موضع محفوظ بعد."}
        {device &&
          ` آخر نشاط على ذلك الجهاز: ${dayAndTime(device.last_activity_at)}.`}
      </p>
      {needed && (
        <div className="flex flex-col gap-1.5">
          <label htmlFor={id} className="text-section">
            كلمة المرور
          </label>
          <PasswordInput
            id={id}
            autoFocus
            autoComplete="current-password"
            value={password}
            onChange={(event) => setPassword(event.target.value)}
            aria-invalid={wrong}
            aria-describedby={`${id}-why`}
          />
          <p id={`${id}-why`} className="text-meta text-ink-secondary">
            {password_reason === "running_exam"
              ? "عندك امتحان جارٍ. اكتبها للتحقّق أنك صاحب الحساب، ثم أكمل الامتحان من هنا."
              : "انتقلت دراستك بين الأجهزة مرات كثيرة اليوم. اكتبها للتحقّق أنك صاحب الحساب."}
          </p>
        </div>
      )}
      <FormError>
        {wrong
          ? "كلمة المرور غير صحيحة. اكتبها مرة ثانية."
          : move.error
            ? apiErrorMessage(move.error)
            : undefined}
      </FormError>
      <div className="flex flex-wrap gap-x-5">
        <Button
          type="submit"
          variant="quiet"
          aria-disabled={move.isPending || (needed && !password)}
        >
          {move.isPending ? "جارٍ النقل…" : "نعم، انقلها إلى هنا"}
        </Button>
        <Button variant="quiet" onClick={onDone}>
          {device ? "لا، أبقِها هناك" : "إلغاء"}
        </Button>
      </div>
    </form>
  )
}

/** The mark on the device that studies. */
export function StudyingHere({ className }: { className?: string }) {
  return (
    <p
      className={cn(
        "self-start rounded-chip bg-info-tint px-3 py-1 text-meta text-info",
        className,
      )}
    >
      الدراسة على هذا الجهاز
    </p>
  )
}
