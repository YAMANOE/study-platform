import { useQuery, useQueryClient } from "@tanstack/react-query"
import {
  type ErrorComponentProps,
  Link,
  useParams,
  useRouter,
} from "@tanstack/react-router"
import { useEffect } from "react"

import { Locked } from "@/components/locked"
import { StudyElsewhere } from "@/components/study-device"
import { Button } from "@/components/ui/button"
import { ApiError } from "@/lib/api"
import {
  lessonAt,
  lessonsQuery,
  lessonTitle,
  otherPartsQuery,
  partTitle,
} from "@/lib/library"
import { type StudyStop, stopOf } from "@/lib/notices"
import { type Lock, lockOf } from "@/lib/plan"
import { meQuery } from "@/lib/student"
import { usePageTitle } from "@/lib/use-page-title"
import { apiErrorMessage } from "@/lib/validation"

/** What is not there, said plainly: never an empty reader. */
const MISSING: Record<string, [title: string, text: string] | undefined> = {
  book_not_found: ["هذا الكتاب غير موجود", "اختر كتابًا من موادك."],
  page_not_prepared: ["هذه الصفحة غير مجهّزة بعد", "افتح درسًا مجهّزًا من موادك."],
  lesson_not_found: ["هذا الدرس غير موجود", "اختر درسًا من فهرس الكتاب."],
}

export function BookError({ error }: Pick<ErrorComponentProps, "error">) {
  const lock = lockOf(error)
  const stop = stopOf(error)
  if (stop) return <BookElsewhere stop={stop} />
  return lock ? <LockedLesson lock={lock} /> : <NotOpened error={error} />
}

/** The page of the book, while study is on another device (D160). */
export function BookElsewhere({ stop }: { stop: StudyStop }) {
  usePageTitle("دراستك مفتوحة على جهاز آخر")
  return (
    <div className="flex flex-col gap-3 pt-4 lg:pt-0">
      <StudyElsewhere stop={stop} />
      <Button asChild variant="quiet">
        <Link to="/subjects">افتح موادي</Link>
      </Button>
    </div>
  )
}

/** The index is open to everyone, so a locked lesson can still be named. */
function useLockedTitle(bookId: string, page: number) {
  const { data: lessons = [] } = useQuery(lessonsQuery(bookId))
  const { data: parts = [] } = useQuery(otherPartsQuery(bookId))
  const lesson = lessonAt(lessons, page)
  const part = lessonAt(parts, page)
  return lesson
    ? `درس «${lessonTitle(lesson)}» مقفل`
    : part
      ? `«${partTitle(part)}» مقفل`
      : "هذه الصفحة مقفلة"
}

/** In the place of one page of the open book, which keeps its own name. */
export function LockedPage({
  lock,
  bookId,
  page,
}: {
  lock: Lock
  bookId: string
  page: number
}) {
  const title = useLockedTitle(bookId, page)
  return <Locked lock={lock} title={title} bookId={bookId} level={3} />
}

function LockedLesson({ lock }: { lock: Lock }) {
  const { bookId = "", page, first } = useParams({ strict: false })
  const title = useLockedTitle(bookId, Number(page ?? first))
  usePageTitle(title)
  return (
    <div className="flex flex-col gap-3 pt-4 lg:pt-0">
      <Locked lock={lock} title={title} bookId={bookId} />
      <Button asChild variant="quiet">
        <Link to="/subjects">افتح موادي</Link>
      </Button>
    </div>
  )
}

function NotOpened({ error }: Pick<ErrorComponentProps, "error">) {
  const router = useRouter()
  const queryClient = useQueryClient()
  const { status, code } =
    error instanceof ApiError ? error : { status: undefined, code: undefined }

  // Signed out meanwhile: asking who is signed in leads to the log-in page.
  useEffect(() => {
    if (status === 401) queryClient.invalidateQueries(meQuery)
  }, [status, queryClient])

  const missing = MISSING[code ?? ""]
  const [title, text] = missing ?? ["لم تُفتح الصفحة", apiErrorMessage(error)]
  usePageTitle(title)

  return (
    <div className="flex flex-col gap-3 pt-4 lg:pt-0">
      <h1 className="text-title">{title}</h1>
      <p role="alert" className="text-body">
        {text}
      </p>
      {!missing && (
        <Button
          className="self-start max-lg:self-stretch"
          onClick={() => router.invalidate()}
        >
          حاول مرة ثانية
        </Button>
      )}
      <Button asChild variant="quiet">
        <Link to="/subjects">افتح موادي</Link>
      </Button>
    </div>
  )
}
