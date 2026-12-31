import {
  type ErrorComponentProps,
  Link,
  type LinkProps,
  useRouter,
} from "@tanstack/react-router"

import { AppSheet } from "@/components/app/frame"
import { Icon } from "@/components/app/icon"
import { HelpClosed } from "@/components/exam/help-closed"
import { LockNote } from "@/components/locked"
import { Title } from "@/components/plan/parts"
import { ApiError } from "@/lib/api"
import { examIn } from "@/lib/notices"
import { lockOf } from "@/lib/plan"
import { usePageTitle } from "@/lib/use-page-title"
import { apiErrorMessage } from "@/lib/validation"

/** Back to a screen above this one. */
export const Back = ({ to, label }: { to: LinkProps["to"]; label: string }) => (
  <Link to={to} aria-label={`ارجع إلى ${label}`} className="app-square">
    <Icon name="back" size={24} />
  </Link>
)

/** In place of a page of «تقدّمي» that did not open. */
export function ProgressRefused({
  error,
  title,
  back,
}: Pick<ErrorComponentProps, "error"> & {
  title: string
  back?: React.ReactNode
}) {
  usePageTitle(title)
  const router = useRouter()
  const lock = lockOf(error)
  const exam = examIn(error)
  const gone = error instanceof ApiError && error.code === "mistake_not_found"
  return (
    <>
      <Title back={back}>{title}</Title>
      <AppSheet className="app-sheet-plain">
        <div className="grid max-w-140 justify-items-start gap-3">
          {lock && <LockNote lock={lock} />}
          {exam && <HelpClosed exam={exam} />}
          {!lock && !exam && (
            <p role="alert">
              {gone
                ? "هذه البطاقة غير موجودة في دفترك."
                : apiErrorMessage(error)}
            </p>
          )}
          {!lock && !exam && !gone && (
            <button
              type="button"
              onClick={() => router.invalidate()}
              className="app-key"
            >
              حاول مرة ثانية
            </button>
          )}
        </div>
      </AppSheet>
    </>
  )
}
