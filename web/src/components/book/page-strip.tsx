import { Link } from "@tanstack/react-router"
import { useEffect, useRef } from "react"

import type { BookPage, PreparedPage } from "@/lib/api"
import { printedNumber } from "@/lib/library"

/** Pixels across one small page of the strip, on the sharpest screens. */
const SMALL = 240

/** The pages of the lesson, small, each its own picture (D255). */
export function PageStrip({
  page,
  name,
  first,
  last,
  prepared,
}: {
  page: BookPage
  /** «صفحات الدرس». */
  name: string
  first: number
  last: number
  prepared: PreparedPage[]
}) {
  const strip = useRef<HTMLElement>(null)
  // A long part of the book scrolls in its own box, and shows where he is.
  // biome-ignore lint/correctness/useExhaustiveDependencies: when the page changes.
  useEffect(() => {
    const box = strip.current
    const here = box?.querySelector<HTMLElement>("[aria-current]")
    if (box && here)
      box.scrollTop = here.offsetTop - box.offsetTop - box.clientHeight / 2
  }, [page.page])
  const sheets = Array.from({ length: last - first + 1 }, (_, at) => first + at)
  return (
    <div>
      <p className="app-strong">{name}</p>
      <nav ref={strip} aria-label={name} className="bk-pages">
        {sheets.map((sheet) => {
          const found = prepared.find((one) => one.page === sheet)
          if (!found)
            return (
              <span
                key={sheet}
                className="bk-page"
                title="هذه الصفحة غير مجهّزة بعد"
              >
                <span />
              </span>
            )
          const number = printedNumber(found)
          return (
            <Link
              key={sheet}
              to="/book/$bookId/$page"
              params={{ bookId: page.book_id, page: String(sheet) }}
              aria-label={`صفحة ${number}`}
              aria-current={sheet === page.page ? "page" : undefined}
              className="bk-page"
            >
              <span>
                <img
                  src={`${page.image_url.replace(/\/\d+\/image$/, `/${sheet}/image`)}?width=${SMALL}`}
                  alt=""
                  loading="lazy"
                  draggable={false}
                />
              </span>
              {number}
            </Link>
          )
        })}
      </nav>
    </div>
  )
}
