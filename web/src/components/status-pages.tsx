import {
  type ErrorComponentProps,
  Link,
  useRouter,
} from "@tanstack/react-router"

import { Sheet, Sky } from "@/components/screen"
import { Button } from "@/components/ui/button"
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
        <p className="text-body">تأكّد من الرابط، أو ارجع إلى خطتك.</p>
        <Button asChild variant="quiet">
          <Link to="/">افتح خطتي</Link>
        </Button>
      </Sheet>
    </Sky>
  )
}
