import { Link } from "@tanstack/react-router"
import { useEffect, useRef, useState } from "react"

import { Icon } from "@/components/app/icon"
import type { Book, Lesson, OtherPart, PreparedPage } from "@/lib/api"
import { lessonTitle, partTitle } from "@/lib/library"
import { cn } from "@/lib/utils"

/** Pixels across one small page, on the sharpest screens. */
const SMALL = 240

type Part = {
  first: number
  last: number
  unit?: string
  title: string
  lesson: boolean
}

/** Every page of the book once: its lessons, and what stands between them. */
export function partsOfBook(
  lessons: Lesson[],
  others: OtherPart[],
  count: number,
  numberOf: (page: number) => string,
): Part[] {
  const named = [
    ...lessons.map((one) => ({
      first: one.first_page,
      last: one.last_page,
      unit: one.unit_name ?? undefined,
      title: lessonTitle(one),
      lesson: true,
    })),
    ...others.map((one) => ({
      first: one.first_page,
      last: one.last_page,
      unit: one.unit_name ?? undefined,
      title: partTitle(one),
      lesson: false,
    })),
  ].sort((a, b) => a.first - b.first)
  const parts: Part[] = []
  let at = 1
  const rest = (last: number) => {
    if (last < at) return
    parts.push({
      first: at,
      last,
      title:
        at === last
          ? `صفحة ${numberOf(at)}`
          : `صفحات ${numberOf(at)} إلى ${numberOf(last)}`,
      lesson: false,
    })
  }
  for (const part of named) {
    rest(part.first - 1)
    // Two lessons can share a page: it is shown with the first.
    const first = Math.max(part.first, at)
    if (part.last < first) continue
    parts.push({ ...part, first })
    at = part.last + 1
  }
  rest(count)
  return parts
}

/** «الصفحات»: the pages of a lesson small, in facing pairs, and all the lessons. */
export function Drawer({
  book,
  bookId,
  parts,
  page,
  shown,
  home,
  prepared,
  imageOf,
  numberOf,
  lessonEnd,
  unreviewed,
  saved,
  onGo,
  onClose,
}: {
  book?: Book
  bookId: string
  parts: Part[]
  page: number
  shown: number[]
  /** Where he last worked. */
  home: number
  prepared: PreparedPage[]
  imageOf: (page: number) => string | undefined
  numberOf: (page: number) => string
  /** The first page of the lesson that is open. */
  lessonEnd?: number
  unreviewed: boolean
  saved?: string
  onGo: (page: number) => void
  onClose: () => void
}) {
  const here = Math.max(
    0,
    parts.findIndex(({ first, last }) => page >= first && page <= last),
  )
  const [at, setAt] = useState(here)
  const [listed, setListed] = useState(false)
  const node = useRef<HTMLElement>(null)
  const part = parts[at]

  // biome-ignore lint/correctness/useExhaustiveDependencies: when another part is shown.
  useEffect(() => {
    const box = node.current
    if (!box) return
    const current = box.querySelector<HTMLElement>("[aria-current]")
    box.scrollTop = 0
    if (!current) return
    current.focus({ preventScroll: true })
    if (current.getBoundingClientRect().bottom > window.innerHeight - 80)
      current.scrollIntoView({ block: "center" })
  }, [at, listed])

  return (
    <aside
      ref={node}
      id="reader-pages"
      aria-label="الصفحات"
      className="rd-drawer"
    >
      <div className="rd-drawer-head">
        <button
          type="button"
          data-lessons
          aria-expanded={listed}
          onClick={() => setListed(!listed)}
          className="rd-pick"
        >
          <span>{part?.title ?? book?.title}</span>
          <Icon name="down" />
        </button>
        <button
          type="button"
          aria-label="إغلاق"
          onClick={onClose}
          className="app-square"
        >
          <Icon name="close" size={20} />
        </button>
      </div>
      {listed ? (
        <div className="rd-lessons">
          {parts.map((one, index) => (
            <div key={one.first}>
              {one.unit && one.unit !== parts[index - 1]?.unit && (
                <p>{one.unit}</p>
              )}
              <button
                type="button"
                aria-current={index === here || undefined}
                onClick={() => {
                  setAt(index)
                  setListed(false)
                }}
                className={cn(!one.lesson && "app-soft")}
              >
                <span>{one.title}</span>
                <span>{numberOf(one.first)}</span>
              </button>
            </div>
          ))}
        </div>
      ) : (
        part && (
          <ol className="rd-thumbs">
            {part.first % 2 === 1 && <li aria-hidden="true" />}
            {Array.from({ length: part.last - part.first + 1 }, (_, index) => {
              const one = part.first + index
              const open = prepared.some(({ page }) => page === one)
              return (
                <li key={one}>
                  <button
                    type="button"
                    data-to={one}
                    data-side={one % 2 ? "left" : "right"}
                    aria-label={`صفحة ${numberOf(one)}`}
                    aria-current={shown.includes(one) ? "page" : undefined}
                    aria-disabled={!open || undefined}
                    title={open ? undefined : "هذه الصفحة غير مجهّزة بعد"}
                    onClick={() => open && onGo(one)}
                    className="rd-thumb"
                  >
                    <span className="app-paper">
                      {open && (
                        <img
                          src={`${imageOf(one)}?width=${SMALL}`}
                          alt=""
                          loading="lazy"
                          draggable={false}
                          onError={({ currentTarget }) => {
                            currentTarget.hidden = true
                          }}
                        />
                      )}
                    </span>
                    {numberOf(one)}
                    {one === home && <em>مكانك</em>}
                  </button>
                </li>
              )
            })}
          </ol>
        )
      )}
      <div className="rd-drawer-foot">
        {saved && (
          <p data-saved-place className="app-t14 app-soft">
            {saved}
          </p>
        )}
        <Link to="/book/$bookId" params={{ bookId }} className="app-quiet">
          فهرس الكتاب المطبوع
        </Link>
        {lessonEnd !== undefined && (
          <Link
            to="/book/$bookId/lesson/$first"
            params={{ bookId, first: String(lessonEnd) }}
            className="app-quiet"
          >
            ختام الدرس
          </Link>
        )}
        {unreviewed && (
          <p role="note" className="app-t14 app-soft">
            لم يراجع معلّم هذا المحتوى بعد.
          </p>
        )}
      </div>
    </aside>
  )
}
