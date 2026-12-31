import { useQueryClient } from "@tanstack/react-query"
import { type ErrorComponentProps, Link } from "@tanstack/react-router"
import { useEffect } from "react"

import { AppSheet } from "@/components/app/frame"
import { HelpClosed } from "@/components/exam/help-closed"
import { Locked } from "@/components/locked"
import { Button } from "@/components/ui/button"
import "@/styles/exams.css"
import { examIn } from "@/lib/notices"
import { lockOf } from "@/lib/plan"
import { meQuery } from "@/lib/student"
import { usePageTitle } from "@/lib/use-page-title"
import { apiErrorMessage } from "@/lib/validation"

/** In place of a page of exams that did not open. */
export function ExamError({ error }: Pick<ErrorComponentProps, "error">) {
  const lock = lockOf(error)
  usePageTitle("امتحاناتي")
  return (
    <AppSheet className="app-sheet-plain xm-notes">
      {lock ? (
        <Locked lock={lock} title="الامتحانات مقفلة" />
      ) : (
        <Refused error={error} />
      )}
    </AppSheet>
  )
}

const REFUSALS: Record<string, [title: string, text: string]> = {
  attempt_not_found: ["هذا الامتحان غير موجود", "اختر امتحانًا من امتحاناتي."],
  exam_not_found: ["هذا الامتحان غير موجود", "اختر امتحانًا من امتحاناتي."],
  not_submitted: [
    "النتيجة غير متاحة بعد",
    "تظهر النتيجة ومراجعة الإجابات بعد تسليم الامتحان.",
  ],
}

export function Refused({
  error,
  level = 1,
}: {
  error: unknown
  /** Two where the screen has its own title. */
  level?: 1 | 2
}) {
  const Heading = `h${level}` as const
  const { code = "", status } = (error ?? {}) as {
    code?: string
    status?: number
  }
  // Signed out meanwhile: the log-in page must not think otherwise.
  const queryClient = useQueryClient()
  useEffect(() => {
    if (status === 401) queryClient.setQueryData(meQuery.queryKey, null)
  }, [status, queryClient])
  const [title, text] =
    status === 401
      ? [
          "انتهى دخولك لحسابك",
          "سجّل دخولك لترجع إلى المحاولة نفسها. إجاباتك المحفوظة في أمان.",
        ]
      : (REFUSALS[code] ?? ["لم يُفتح الامتحان", apiErrorMessage(error)])
  const [to, label] =
    status === 401
      ? (["/login", "تسجيل الدخول"] as const)
      : (["/exams", "ارجع إلى امتحاناتي"] as const)
  // The solutions of an earlier exam, while another one runs.
  const exam = examIn(error)
  if (exam)
    return (
      <div className="flex flex-col gap-3">
        <Heading className="text-title">{REFUSALS.not_submitted[0]}</Heading>
        <HelpClosed exam={exam} />
      </div>
    )
  return (
    <div className="flex flex-col gap-3">
      <Heading className="text-title">{title}</Heading>
      <p role="alert" className="text-body">
        {text}
      </p>
      <Button
        asChild
        className="grid place-items-center lg:min-w-60 lg:self-start"
      >
        <Link to={to}>{label}</Link>
      </Button>
    </div>
  )
}
