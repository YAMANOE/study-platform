import { Link } from "@tanstack/react-router"
import { useLayoutEffect, useRef, useState } from "react"

import { Icon } from "@/components/app/icon"
import { usePageImage } from "@/components/book/page-image"
import { DRAWN, Drawn } from "@/components/subjects/drawn"
import type {
  Book,
  Box,
  ContentsLine,
  ContentsPage,
  Lesson,
  OtherPart,
  PreparedPage,
  StoredPlace,
} from "@/lib/api"
import {
  lessonAt,
  lessonTitle,
  pagesOf,
  partTitle,
  printedNumber,
  subjectStyle,
} from "@/lib/library"
import { cn } from "@/lib/utils"

type Props = {
  book: Book
  pages: PreparedPage[]
  lessons: Lesson[]
  /** Where the student stopped in this book. */
  place?: StoredPlace
  /** The page whose number is being typed. */
  found?: number
}

/**
 * Under this a printed line is lower than a finger, so its unit opens larger. A
 * mouse is finer, and the page is narrower beside the panel.
 */
const LINES_FROM = matchMedia("(pointer: fine)").matches ? 600 : 776
/** And under this the middle of the dots is left out, for larger words. */
const WHOLE_LINE_FROM = 520
/** Half the height of a line shown larger, as a part of the page's height. */
const HALF_LINE = 0.029
/** How far from a line's middle its target reaches at most. */
const REACH = 0.027

const spokenName = ({ label, title }: ContentsLine) =>
  [label, title].filter(Boolean).join("، ")

/** The last line that begins on this page or before it. */
function lineOf(lines: ContentsLine[], page?: number) {
  if (page === undefined) return undefined
  return lines.filter((one) => one.page !== null && one.page <= page).at(-1)
}

/** The book's own contents pages: its pictures, with a target on every line. */
export function PrintedContents({
  contents,
  book,
  pages,
  place,
  found,
  lessons,
  strip,
  words,
  end,
}: Props & {
  contents: ContentsPage[]
  /** What begins the line over the page, before its small pictures. */
  strip: React.ReactNode
  /** The quiet line under it, for what there is to press now. */
  words: (tip: string) => React.ReactNode
  /** What ends that line. */
  end?: React.ReactNode
}) {
  const all = contents.flatMap(({ lines }) => lines)
  const here = lineOf(
    all.filter(({ kind }) => kind !== "unit"),
    place?.page,
  )
  const wanted = lineOf(all, found)
  const sheetOf = (line?: ContentsLine) =>
    Math.max(
      0,
      contents.findIndex(({ lines }) => line && lines.includes(line)),
    )
  const [turned, setTurned] = useState<number>()
  // A number being typed turns to its line, and so does a place at first.
  const asked = useRef(found)
  if (asked.current !== found) {
    asked.current = found
    setTurned(wanted ? sheetOf(wanted) : undefined)
  }
  const at = turned ?? sheetOf(here)
  const node = useRef<HTMLDivElement>(null)
  const [width, setWidth] = useState(0)
  useLayoutEffect(() => {
    const box = node.current
    if (!box) return
    const measure = () => setWidth(box.clientWidth)
    measure()
    const observer = new ResizeObserver(measure)
    observer.observe(box)
    return () => observer.disconnect()
  }, [])
  const narrow = width < LINES_FROM
  const [zoomed, setZoomed] = useState(false)

  return (
    <div ref={node}>
      <div className="bk-strip">
        {strip}
        {contents.length > 1 && (
          // biome-ignore lint/a11y/useSemanticElements: a choice between two pictures, not a form.
          <div
            role="group"
            aria-label="صفحات قائمة المحتويات"
            className="bk-index-pages"
          >
            {contents.map((sheet, index) => (
              <button
                key={sheet.page}
                type="button"
                aria-pressed={index === at}
                onClick={() => setTurned(index)}
                className="bk-index-page"
              >
                <span className="bk-mini">
                  <img
                    src={`${sheet.image_url}?width=240`}
                    alt=""
                    className="block w-full"
                    style={{ aspectRatio: `${sheet.width} / ${sheet.height}` }}
                  />
                  {here && sheet.lines.includes(here) && (
                    <span
                      className="bk-mark"
                      style={{
                        top: `${100 * targetOf(sheet.lines, here)[1]}%`,
                      }}
                    />
                  )}
                </span>
                <span>
                  <b>{NAMES[index] ?? `الصفحة ${index + 1}`}</b>
                  <span className="app-t14 app-soft">{unitsOf(sheet)}</span>
                </span>
              </button>
            ))}
          </div>
        )}
      </div>
      <div className="bk-under-strip">
        {words(
          narrow && !zoomed
            ? "اضغط أي وحدة لتكبّرها."
            : "اضغط أي سطر من الصفحة.",
        )}
        {end}
      </div>
      {width > 0 && (
        <Sheet
          key={contents[at].page}
          sheet={contents[at]}
          book={book}
          pages={pages}
          lessons={lessons}
          width={width}
          here={here}
          place={place}
          wanted={wanted}
          onZoom={setZoomed}
        />
      )}
    </div>
  )
}

const NAMES = ["الصفحة الأولى", "الصفحة الثانية", "الصفحة الثالثة"]

/** «الوحدتان 1 و2», from the units printed on the page. */
function unitsOf({ lines }: ContentsPage) {
  const units = lines.flatMap(({ kind, label }) =>
    kind === "unit" && label ? [label.replace(/^الوحدة\s+/, "")] : [],
  )
  if (units.length === 0) return ""
  if (units.length === 1) return `الوحدة ${units[0]}`
  const last = units[units.length - 1]
  const before = units.slice(0, -1).join(" و")
  return `${units.length === 2 ? "الوحدتان" : "الوحدات"} ${before} و${last}`
}

/** Where a line is pressed: halfway to its neighbours, and past its two ends. */
function targetOf(lines: ContentsLine[], line: ContentsLine): Box {
  const middle = ({ words }: ContentsLine) => (words[1] + words[3]) / 2
  const index = lines.indexOf(line)
  const before = lines[index - 1]
  const after = lines[index + 1]
  const at = middle(line)
  const numbered = lines.filter(({ number }) => number)
  const left = Math.min(
    ...numbered.map(({ number }) => number?.[0] ?? 1),
    ...lines.map(({ words }) => words[0]),
  )
  const right = Math.max(...lines.map(({ words }) => words[2]))
  return [
    Math.max(left - 0.045, 0),
    Math.max(before ? (middle(before) + at) / 2 : 0, at - REACH),
    Math.min(right + 0.025, 1),
    Math.min(after ? (middle(after) + at) / 2 : 1, at + REACH),
  ]
}

const share = (part: number) => `${+(100 * part).toFixed(3)}%`
const placeOf = ([left, top, right, bottom]: Box) => ({
  left: share(left),
  top: share(top),
  width: share(right - left),
  height: share(bottom - top),
})

function Sheet({
  sheet,
  book,
  pages,
  lessons,
  width,
  here,
  place,
  wanted,
  onZoom,
}: Omit<Props, "found"> & {
  sheet: ContentsPage
  width: number
  here?: ContentsLine
  wanted?: ContentsLine
  onZoom: (zoomed: boolean) => void
}) {
  const { lines } = sheet
  const narrow = width < LINES_FROM
  const [unit, setUnit] = useState<number>()
  const [card, setCard] = useState<ContentsLine>()
  const node = useRef<HTMLDivElement>(null)
  const src = usePageImage(
    sheet,
    unit !== undefined && narrow ? width * 1.6 : width,
  )
  const shown = narrow && wanted && lines.includes(wanted) ? wanted.unit : unit
  const zoom = (value?: number) => {
    setUnit(value)
    setCard(undefined)
    onZoom(value !== undefined)
    node.current?.scrollIntoView({ block: "nearest", behavior: "instant" })
  }
  const line = (one: ContentsLine, inside?: React.ReactNode) => (
    <Line
      key={lines.indexOf(one)}
      line={one}
      book={book}
      pages={pages}
      lessons={lessons}
      box={targetOf(lines, one)}
      open={card === one}
      found={wanted === one}
      onOpen={(value) => setCard(value ? one : undefined)}
      here={
        narrow && here === one ? (
          <p className="bk-here-words">توقفت في صفحة {numberIn(place)}</p>
        ) : undefined
      }
    >
      {inside}
    </Line>
  )

  if (narrow && shown !== undefined) {
    const own = lines.filter((one) => one.unit === shown)
    return (
      <div
        ref={node}
        data-contents={sheet.page}
        // Again on the paper: there the colours of the subject stay the light ones.
        style={subjectStyle(book.title) as React.CSSProperties}
        className="bk-leaf bk-unit"
      >
        <button type="button" onClick={() => zoom()} className="app-act">
          <Icon name="leaf" />
          الصفحة كاملة
        </button>
        {own.map((one) =>
          line(
            one,
            <Cut
              sheet={sheet}
              src={src}
              line={one}
              own={own}
              whole={width >= WHOLE_LINE_FROM}
            />,
          ),
        )}
      </div>
    )
  }

  const units = [...new Set(lines.map((one) => one.unit))]
  const mark = here && lines.includes(here) && targetOf(lines, here)
  return (
    // biome-ignore lint/a11y/noStaticElementInteractions: Escape closes the card; pressing its line again does the same.
    <div
      ref={node}
      data-contents={sheet.page}
      style={subjectStyle(book.title) as React.CSSProperties}
      className="bk-leaf overflow-visible"
      onKeyDown={(event) => event.key === "Escape" && setCard(undefined)}
    >
      <img
        src={src}
        alt={`قائمة المحتويات، صفحة ${printedNumber(sheet)}`}
        draggable={false}
        className="block w-full rounded-[4px]"
        style={{ aspectRatio: `${sheet.width} / ${sheet.height}` }}
      />
      {mark && (
        <>
          <span className="bk-mark" style={placeOf(mark)} />
          <span
            className="bk-mark-words"
            style={{
              left: share((here.number?.[1] ?? mark[0]) + 0.015),
              top: share((mark[1] + mark[3]) / 2),
            }}
          >
            توقفت في صفحة {numberIn(place)}
          </span>
        </>
      )}
      {narrow
        ? units.map((one) => {
            const own = lines.filter((each) => each.unit === one)
            const [, top] = targetOf(lines, own[0])
            const [, , , bottom] = targetOf(lines, own[own.length - 1])
            return (
              <button
                key={one}
                type="button"
                data-unit={one}
                aria-label={`كبّر ${spokenName(own.find(({ kind }) => kind === "unit") ?? own[0])}`}
                onClick={() => zoom(one)}
                className="bk-unit-zoom"
                style={{ top: share(top), height: share(bottom - top) }}
              >
                <Icon name="larger" />
              </button>
            )
          })
        : lines.map((one) => line(one))}
    </div>
  )
}

const numberIn = (place?: StoredPlace) =>
  place?.printed_page_number ?? place?.page

/** One printed line. A lesson's opens a card; any other opens its page. */
function Line({
  line,
  book,
  pages,
  lessons,
  box,
  open,
  found,
  here,
  onOpen,
  children,
}: Pick<Props, "book" | "pages" | "lessons"> & {
  line: ContentsLine
  box: Box
  open: boolean
  found: boolean
  /** On a phone the student's place is said under the line. */
  here?: React.ReactNode
  onOpen: (open: boolean) => void
  /** The line's own picture, where it is shown larger. */
  children?: React.ReactNode
}) {
  const { kind, page, first_page } = line
  const card = useRef<HTMLDivElement>(null)
  // The card is brought up from under the assistant's key, or the bar it stands in.
  useLayoutEffect(() => {
    if (!open) return
    const bar = document
      .querySelector("[data-assistant]")
      ?.getBoundingClientRect().top
    const low =
      (card.current?.getBoundingClientRect().bottom ?? 0) -
      (bar ?? window.innerHeight) +
      16
    if (low > 0) window.scrollBy({ top: low, behavior: "instant" })
  }, [open])
  const number = pages.find((one) => one.page === page)
  const lesson = lessons.find((one) => one.first_page === first_page)
  const name = `${spokenName(line)}${number ? `، صفحة ${printedNumber(number)}` : ""}`
  const params = { bookId: book.id, page: String(page) }
  const end = { bookId: book.id, first: String(first_page) }
  return (
    <div
      data-line={line.printed_page_number ?? ""}
      className={cn(
        "bk-print-line",
        found && "bk-found",
        here !== undefined && "bk-here",
      )}
      style={children ? undefined : placeOf(box)}
    >
      {page === null ? (
        <button
          type="button"
          aria-disabled="true"
          aria-label={`${spokenName(line)}، غير مجهّزة بعد`}
          className="bk-print-hit"
        >
          {children}
        </button>
      ) : kind === "lesson" && lesson ? (
        <button
          type="button"
          aria-expanded={open}
          aria-label={name}
          onClick={() => onOpen(!open)}
          className="bk-print-hit"
        >
          {children}
          <Icon name="down" />
        </button>
      ) : (
        <Link
          to="/book/$bookId/$page"
          params={params}
          aria-label={name}
          className="bk-print-hit"
        >
          {children}
        </Link>
      )}
      {here}
      {open && lesson && (
        // biome-ignore lint/a11y/useSemanticElements: what one line of the page offers, not a form.
        <div
          ref={card}
          role="group"
          aria-label={line.title}
          className="bk-card"
        >
          <Link
            to="/book/$bookId/$page"
            params={params}
            className="app-key bk-key"
          >
            افتح الدرس، صفحة {line.printed_page_number}
          </Link>
          <Link
            to="/book/$bookId/lesson/$first/summary"
            params={end}
            className="app-key bk-key"
          >
            <Icon name="leaf" />
            ملخّص الدرس
          </Link>
          <Link
            to="/book/$bookId/lesson/$first/summary"
            params={end}
            search={{ view: "map" }}
            className="app-key bk-key"
          >
            <Drawn d={DRAWN.map} />
            الخرائط الذهنية
          </Link>
          <Link
            to="/book/$bookId/lesson/$first"
            params={end}
            className="app-key bk-key"
          >
            <Icon name="flag" />
            ختام الدرس
          </Link>
          <LessonState lesson={lesson} pages={pages} />
        </div>
      )}
    </div>
  )
}

/** Said only where something of the lesson is missing. */
function LessonState({
  lesson,
  pages,
}: {
  lesson: Lesson
  pages: PreparedPage[]
}) {
  if (lesson.prepared) return null
  const count = lesson.last_page - lesson.first_page + 1
  return (
    <p className="app-t14 app-no">
      الدرس ناقص. الصفحات المجهّزة منه: {pagesOf(lesson, pages).length} من{" "}
      {count}
    </p>
  )
}

/**
 * One line cut from the picture and larger: its words, then its page number.
 * The dots between them are left out where the line is narrow.
 */
function Cut({
  sheet,
  src,
  line,
  own,
  whole,
}: {
  sheet: ContentsPage
  src: string
  line: ContentsLine
  /** The lines of its unit: their words begin and end together. */
  own: ContentsLine[]
  whole: boolean
}) {
  const middle = (line.words[1] + line.words[3]) / 2
  const right = Math.min(
    1,
    Math.max(...own.map(({ words }) => words[2])) + 0.022,
  )
  const words = Math.max(0, Math.min(...own.map((one) => one.words[0])) - 0.012)
  const numbers = own.flatMap(({ number }) => number ?? [])
  const first = Math.max(0, Math.min(words, ...numbers) - 0.05)
  const last = Math.max(first, ...numbers) + 0.012
  const cuts: [number, number][] =
    whole || numbers.length === 0 || last >= words
      ? [[first, right]]
      : [
          [words, right],
          [first, last],
        ]
  return cuts.map(([from, to]) => (
    <svg
      key={from}
      aria-hidden="true"
      viewBox={[
        from * sheet.width,
        (middle - HALF_LINE) * sheet.height,
        (to - from) * sheet.width,
        2 * HALF_LINE * sheet.height,
      ].join(" ")}
      // Ten times the share: shares that add up to less than one leave a gap.
      style={{ flex: `${10 * (to - from)} 1 0` }}
    >
      <image href={src} width={sheet.width} height={sheet.height} />
    </svg>
  ))
}

/** Where the book's own pages cannot be shown: its lessons as lines of ours. */
export function ContentsList({
  book,
  pages,
  lessons,
  parts,
  locked,
  place,
}: Props & { parts: OtherPart[]; locked: boolean }) {
  const rows = [...lessons, ...parts].sort(
    (a, b) => a.first_page - b.first_page,
  )
  const here = place && lessonAt(rows, place.page)
  const isLesson = (row: Lesson | OtherPart): row is Lesson => "prepared" in row
  return (
    <ul>
      {rows.map((row) => {
        const own = pagesOf(row, pages)
        const trial = row.first_page === book.trial_lesson?.first_page
        const name = isLesson(row) ? lessonTitle(row) : partTitle(row)
        const words = (
          <>
            <span className="min-w-0">
              <span className="app-strong">{name}</span>
              {locked && trial && (
                <span className="app-t14 app-soft block">
                  الدرس التجريبي، مفتوح لك
                </span>
              )}
              {row === here && (
                <span className="bk-stay">توقفت في صفحة {numberIn(place)}</span>
              )}
            </span>
            <span className="app-t14 app-soft flex-none">
              {own.length === 0
                ? "غير مجهّز بعد"
                : locked && !trial
                  ? "مقفل"
                  : `صفحة ${printedNumber(own[0])}`}
            </span>
          </>
        )
        return (
          <li key={`${name}/${row.first_page}`}>
            {own.length > 0 ? (
              <Link
                to="/book/$bookId/$page"
                params={{ bookId: book.id, page: String(own[0].page) }}
                className="bk-list-line"
              >
                {words}
              </Link>
            ) : (
              <div className="bk-list-line">{words}</div>
            )}
          </li>
        )
      })}
    </ul>
  )
}
