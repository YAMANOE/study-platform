import { Link } from "@tanstack/react-router"

import type { Box, LessonPicture } from "@/lib/api"
import { printedNumber } from "@/lib/library"
import { frameOf } from "@/lib/subjects"

/** Pixels across one small page, on the sharpest screens. */
const SMALL = 240

/** A page of the book, small: its own picture (D255), with frames on it. */
export function SmallPage({
  page,
  marks = [],
}: {
  page: LessonPicture
  marks?: Box[]
}) {
  return (
    <span
      className="sj-picture"
      style={{ aspectRatio: `${page.width} / ${page.height}` }}
    >
      <img
        src={`${page.image_url}?width=${SMALL}`}
        alt=""
        loading="lazy"
        draggable={false}
      />
      {marks.map((box) => (
        <i key={box.join()} className="sj-mark" style={frameOf(box)} />
      ))}
    </span>
  )
}

/** The same as the way to the page. */
export function PageLink({
  bookId,
  page,
  marks,
  label,
  open,
  children,
}: {
  bookId: string
  page: LessonPicture
  marks?: Box[]
  label: string
  /** What to open on it. */
  open?: string
  children?: React.ReactNode
}) {
  return (
    <Link
      to="/book/$bookId/$page"
      params={{ bookId, page: String(page.page) }}
      search={open ? { open } : {}}
      aria-label={label}
      className="sj-page"
    >
      <SmallPage page={page} marks={marks} />
      {children ?? printedNumber(page)}
    </Link>
  )
}
