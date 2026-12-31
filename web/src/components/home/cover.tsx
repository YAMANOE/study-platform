import { useState } from "react"

import { coverUrl } from "@/lib/home"
import { subjectStyle } from "@/lib/library"
import { cn } from "@/lib/utils"

/**
 * The official cover, as printed. Where there is none, or it does not come, a
 * plain shape in the subject's colour that says what the book is.
 */
export function Cover({
  bookId,
  subject,
  kind,
  missing = false,
  className,
}: {
  bookId?: string
  subject: string
  /** «كتاب الطالب». Left out where the name alone is enough. */
  kind?: string
  /** Known to have none: nothing is asked for. */
  missing?: boolean
  className?: string
}) {
  const [failed, setFailed] = useState<string>()
  const drawn = missing || !bookId || failed === bookId
  return (
    <span
      aria-hidden="true"
      data-cover={drawn ? "drawn" : "official"}
      style={subjectStyle(subject) as React.CSSProperties}
      className={cn("cv", drawn && "cv-drawn", className)}
    >
      {drawn ? (
        <>
          <b>{subject}</b>
          {kind && <small>{kind}</small>}
        </>
      ) : (
        <img
          src={coverUrl(bookId)}
          alt=""
          draggable={false}
          onError={() => setFailed(bookId)}
        />
      )}
    </span>
  )
}
