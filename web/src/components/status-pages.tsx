import { useQueryClient } from "@tanstack/react-query"
import {
  type ErrorComponentProps,
  Link,
  useRouter,
} from "@tanstack/react-router"
import { useEffect } from "react"

import { Sheet, Sky } from "@/components/screen"
import { Button } from "@/components/ui/button"
import { ApiError } from "@/lib/api"
import { meQuery } from "@/lib/student"
import { apiErrorMessage } from "@/lib/validation"

export function LoadingPage() {
  return (
    <Sky>
      <p role="status" className="p-5 text-body">
        جارٍ التحميل…
      </p>
    </Sky>
  )
}

export function ErrorPage({ error }: ErrorComponentProps) {
  const router = useRouter()
  const queryClient = useQueryClient()
  // The session ended, perhaps from another device: asking who is signed in
  // leads to the log-in page.
  const signedOut = error instanceof ApiError && error.status === 401
  useEffect(() => {
    if (signedOut) queryClient.invalidateQueries(meQuery)
  }, [signedOut, queryClient])
  return (
    <Sky className="pt-14 lg:p-6">
      <Sheet className="gap-3">
        <h1 className="text-title">لم تُفتح الصفحة</h1>
        <p role="alert" className="text-body">
          {apiErrorMessage(error)}
        </p>
        <Button
          className="self-start max-lg:self-stretch"
          onClick={() => router.invalidate()}
        >
          حاول مرة ثانية
        </Button>
      </Sheet>
    </Sky>
  )
}

export function NotFoundPage() {
  return (
    <Sky className="pt-14 lg:p-6">
      <Sheet className="gap-3">
        <h1 className="text-title">هذه الصفحة غير موجودة</h1>
        <p className="text-body">تأكّد من الرابط، أو ارجع إلى لوحتك.</p>
        <Button asChild variant="quiet">
          <Link to="/">افتح لوحتي</Link>
        </Button>
      </Sheet>
    </Sky>
  )
}
