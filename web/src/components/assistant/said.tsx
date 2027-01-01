import { useNavigate } from "@tanstack/react-router"

import { Icon } from "@/components/app/icon"
import { useSmall } from "@/components/app/small"
import { PageRegion } from "@/components/book/page-image"
import { RichText } from "@/components/rich-text"
import type { AssistantAction, AssistantMessage, Citation } from "@/lib/api"
import {
  askAssistant,
  assistantWindow,
  pointed,
  sentencesOf,
} from "@/lib/assistant"
import { pagePictureUrl } from "@/lib/home"
import { BOOK_KIND, elementKey, spoken } from "@/lib/library"

/** A page's width on the screen, which a cutting of it is sized by. */
const PAGE = 800
const AIR = 0.006

const KIND: Record<Citation["kind"], string> = {
  rule: "قاعدة",
  definition: "تعريف",
  example: "مثال",
  example_step: "خطوة من مثال",
  question: "سؤال",
  solution: "حل",
  figure: "رسم",
  table: "جدول",
  text: "نص",
}

/** An answer: its sentences, each with the place it rests on cut out of the page. */
export function Said({
  message: { text, kind, citations, actions, steps = [] },
  asked = "",
  onAgain,
}: {
  message: Pick<AssistantMessage, "text" | "citations" | "actions"> &
    Partial<Pick<AssistantMessage, "kind" | "steps">>
  /** The question it answers. */
  asked?: string
  onAgain?: (words: string) => void
}) {
  const all = [...actions, ...steps.flatMap(({ actions }) => actions)]
  return (
    <div data-said={kind} className="as-said">
      {sentencesOf(text).map(({ text, cites }, index) => (
        <div key={index} data-sentence className="as-card">
          <RichText text={text} fallback={spoken(text)} className="as-words" />
          {cites.map((n) => {
            const place = citations.find((one) => one.n === n)
            return place && <Cutting key={n} place={place} />
          })}
        </div>
      ))}
      {all.length > 0 && (
        <div className="as-row">
          {all.map((action) => (
            <Move key={JSON.stringify(action)} action={action} asked={asked} />
          ))}
        </div>
      )}
      {kind === "missing" && asked && onAgain && (
        <button
          type="button"
          className="app-quiet"
          onClick={() => onAgain(asked)}
        >
          اكتبه بكلمات ثانية
        </button>
      )}
    </div>
  )
}

/** The place itself, as it is printed (D255). Pressed, its page opens with it marked. */
function Cutting({ place }: { place: Citation }) {
  const navigate = useNavigate()
  const small = useSmall()
  const now = pointed.use()
  const { book_id, page, picture, label, source, book_kind, kind } = place
  const number = place.printed_page_number ?? String(page)
  const where = `صفحة ${number}${
    book_kind === "workbook" ? ` من ${BOOK_KIND.workbook}` : ""
  }`
  // The student reads no guide here: its page is named and not opened.
  if (source === "teacher_guide" || !picture)
    return (
      <p data-cites={source} className="as-cited">
        <Icon name="notebook" />
        {[label, where].filter(Boolean).join("، ")}
      </p>
    )
  const [left, top, right, bottom] = picture.region
  const box: typeof picture.region = [
    Math.max(0, left - AIR),
    Math.max(0, top - AIR),
    Math.min(1, right + AIR),
    Math.min(1, bottom + AIR),
  ]
  const across = PAGE * window.devicePixelRatio
  const width =
    picture.image_widths.find((one) => one >= across) ?? picture.width
  return (
    <button
      type="button"
      data-cites={source}
      aria-pressed={now === place}
      aria-label={`${KIND[kind]}، ${where}. افتح الموضع في الكتاب`}
      className="as-cut"
      onClick={() => {
        const open = assistantWindow.get()
        // The large sheet of a phone covers the whole book.
        if (small && open?.large) assistantWindow.set({ ...open, large: false })
        pointed.set(place)
        navigate({
          to: "/book/$bookId/$page",
          params: { bookId: book_id, page: String(page) },
        })
      }}
    >
      <span className="as-chip">{where}</span>
      <span className="as-print" style={{ width: (box[2] - box[0]) * PAGE }}>
        <PageRegion
          page={{ ...picture, image_url: "" }}
          src={pagePictureUrl(book_id, page, width)}
          box={box}
          alt=""
        />
      </span>
      {label && <small>{label}</small>}
    </button>
  )
}

const pageOf = (activityId: string) => {
  const [bookId, sheet] = activityId.split("/")
  return { bookId, page: String(Number(sheet.slice(1))) }
}

/** What an answer offers to do. Hints and solutions are opened in the book, where they are counted. */
function Move({ action, asked }: { action: AssistantAction; asked: string }) {
  const navigate = useNavigate()
  const openActivity = (id: string) =>
    navigate({
      to: "/book/$bookId/$page",
      params: pageOf(id),
      search: { open: elementKey(id) },
    })
  const [name, press] = ((): [string, () => void] => {
    switch (action.do) {
      case "open_hint":
        return [
          action.level === 1 ? "التلميح الأول" : "التلميح الثاني",
          () => openActivity(action.activity_id),
        ]
      case "show_solution":
        return ["إظهار الحل", () => openActivity(action.activity_id)]
      case "open_page":
        return [
          `صفحة ${action.printed_page_number ?? action.page}`,
          () =>
            navigate({
              to: "/book/$bookId/$page",
              params: { bookId: action.book_id, page: String(action.page) },
            }),
        ]
      case "start_exam":
        return [
          action.title,
          () =>
            navigate({
              to: "/exams/$examId",
              params: { examId: action.exam_id },
            }),
        ]
      default: {
        const { book_id } = action
        const page = action.do === "choose_book" ? action.page : undefined
        return [
          action.label,
          () =>
            book_id &&
            askAssistant(
              asked,
              { book_id, page: page ?? 1, activity_id: null, view: "page" },
              // A subject is a book without a page in it.
              page === undefined ? { page: false } : {},
            ),
        ]
      }
    }
  })()
  if (action.do === "choose_subject" && !action.book_id) return null
  return (
    <button type="button" className="app-key" onClick={press}>
      {name}
    </button>
  )
}
