import { type ErrorComponentProps, useRouter } from "@tanstack/react-router"

import { HelpClosed } from "@/components/exam/help-closed"
import { Locked } from "@/components/locked"
import { Button } from "@/components/ui/button"
import { ApiError } from "@/lib/api"
import { examIn } from "@/lib/notices"
import { lockOf } from "@/lib/plan"
import { usePageTitle } from "@/lib/use-page-title"
import { apiErrorMessage } from "@/lib/validation"

/** In place of a page of «تقدّمي» that did not open. */
export function ProgressRefused({
  error,
  title,
}: Pick<ErrorComponentProps, "error"> & { title: string }) {
  usePageTitle(title)
  const router = useRouter()
  const lock = lockOf(error)
  const exam = examIn(error)
  if (lock) return <Locked lock={lock} title={title} />
  const gone = error instanceof ApiError && error.code === "mistake_not_found"
  return (
    <div className="flex flex-col gap-3">
      <h1 className="text-title">{title}</h1>
      {exam ? (
        <HelpClosed exam={exam} />
      ) : (
        <>
          <p role="alert" className="text-body">
            {gone ? "هذه البطاقة غير موجودة في دفترك." : apiErrorMessage(error)}
          </p>
          {!gone && (
            <Button
              className="lg:min-w-60 lg:self-start"
              onClick={() => router.invalidate()}
            >
              حاول مرة ثانية
            </Button>
          )}
        </>
      )}
    </div>
  )
}
