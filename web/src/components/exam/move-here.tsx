import { useMutation, useQueryClient } from "@tanstack/react-query"
import { Link } from "@tanstack/react-router"
import { useRef, useState } from "react"

import { ApiError } from "@/lib/api"
import { studyStop } from "@/lib/notices"
import { resumeWork } from "@/lib/practice"
import { devicesQuery, meQuery, sessionsQuery, studyQuery } from "@/lib/student"
import { apiErrorMessage } from "@/lib/validation"

/** The password, then the same attempt on this device (D160). */
export function MoveHere({
  confirm,
  onDone,
}: {
  confirm: (password: string) => Promise<unknown>
  onDone: () => void
}) {
  const queryClient = useQueryClient()
  const field = useRef<HTMLInputElement>(null)
  const [empty, setEmpty] = useState(false)
  const move = useMutation({
    mutationFn: confirm,
    onSuccess: () => {
      // Study came here with the exam.
      studyStop.set(undefined)
      resumeWork()
      for (const { queryKey } of [studyQuery, devicesQuery, sessionsQuery])
        queryClient.invalidateQueries({ queryKey })
      onDone()
    },
    onError: (error) => {
      if (!(error instanceof ApiError)) return
      if (error.code === "password_incorrect") field.current?.focus()
      // Signed out meanwhile: asking who is signed in leads to the log-in page.
      if (error.status === 401) queryClient.invalidateQueries(meQuery)
    },
  })
  const code = move.error instanceof ApiError ? move.error.code : undefined
  const wrong = code === "password_incorrect"
  const invalid = empty || wrong
  return (
    <form
      noValidate
      data-password-check
      className="xm-form"
      onSubmit={(event) => {
        event.preventDefault()
        const password = field.current?.value ?? ""
        setEmpty(!password)
        if (!password) field.current?.focus()
        else if (!move.isPending) move.mutate(password)
      }}
    >
      <label htmlFor="move-password">كلمة المرور</label>
      <input
        ref={field}
        id="move-password"
        type="password"
        dir="ltr"
        autoComplete="current-password"
        aria-invalid={invalid || undefined}
        aria-describedby="move-password-note"
      />
      <p
        id="move-password-note"
        aria-live="polite"
        className={invalid ? "app-no" : "app-soft"}
      >
        {empty
          ? "اكتب كلمة المرور أولًا."
          : wrong
            ? "كلمة المرور غير صحيحة. اكتبها مرة ثانية."
            : "نتأكد أنك صاحب الحساب."}
      </p>
      {move.error && !wrong && (
        <p role="alert" className="app-no">
          {apiErrorMessage(move.error)}
        </p>
      )}
      <button
        type="submit"
        aria-disabled={move.isPending}
        aria-busy={move.isPending}
        className="app-key app-key-main"
      >
        أكمل الامتحان
      </button>
      {code === "device_not_registered" && (
        <Link to="/devices" className="app-quiet">
          افتح أجهزتي
        </Link>
      )}
    </form>
  )
}
