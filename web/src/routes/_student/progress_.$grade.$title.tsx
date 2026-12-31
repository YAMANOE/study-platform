import {
  queryOptions,
  useSuspenseQueries,
  useSuspenseQuery,
} from "@tanstack/react-query"
import { createFileRoute, Link, notFound } from "@tanstack/react-router"
import { useId, useState } from "react"

import { AppSheet, Lead } from "@/components/app/frame"
import { Icon } from "@/components/app/icon"
import { ExamText } from "@/components/exam/question"
import { Mark, Title } from "@/components/plan/parts"
import { Select } from "@/components/plan/select"
import { placesIn, StoppedLead } from "@/components/plan/stopped"
import { ExamResults } from "@/components/progress/exam-results"
import { Back, ProgressRefused } from "@/components/progress/refused"
import type { Book, IdeaRecord, Lesson, SubjectRecord } from "@/lib/api"
import { shortDay } from "@/lib/dates"
import {
  booksQuery,
  lessonsQuery,
  lessonTitle,
  SEMESTERS,
  spoken,
  subjectStyle,
  subjectsOf,
} from "@/lib/library"
import { placesQuery } from "@/lib/practice"
import {
  alone,
  aloneIn,
  answered,
  ideasText,
  recordQuery,
  shortTally,
  tallyText,
} from "@/lib/progress"
import { usePageTitle } from "@/lib/use-page-title"

/** One subject of «تقدّمي», lesson by lesson. */
export const Route = createFileRoute("/_student/progress_/$grade/$title")({
  loader: async ({ context: { queryClient }, params: { grade, title } }) => {
    const [books] = await Promise.all([
      queryClient.ensureQueryData(booksQuery),
      queryClient.fetchQuery(recordQuery),
      queryClient.fetchQuery(placesQuery),
    ])
    const own = booksOf(books, Number(grade), title)
    if (own.length === 0) throw notFound()
    await Promise.all(
      own.map(({ id }) => queryClient.ensureQueryData(lessonsQuery(id))),
    )
  },
  errorComponent: ({ error }) => (
    <ProgressRefused
      error={error}
      title="تقدّم المادة"
      back={<Back to="/progress" label="تقدّمي" />}
    />
  ),
  component: SubjectPage,
})

const booksOf = (books: Book[], grade: number, title: string) =>
  subjectsOf(books, grade).find((one) => one.title === title)?.books ?? []

type Column = { book: Book; lesson: Lesson; records: SubjectRecord["lessons"] }
type Unit = { key: string; name: string; columns: Column[] }

/**
 * The units as the student's book has them. What was done in the same lesson
 * of the workbook stands in the same column: it is one lesson in two books.
 */
function unitsOf(
  books: Book[],
  lessons: Lesson[][],
  record?: SubjectRecord,
): Unit[] {
  const units = new Map<string, Unit>()
  const several = new Set(books.map(({ semester }) => semester)).size > 1
  const same = (book: Book, lesson: Lesson) =>
    (record?.lessons ?? []).filter(({ lesson: one }) => {
      if (one.book_id === book.id) return one.first_page === lesson.first_page
      const other = books.find(({ id }) => id === one.book_id)
      return (
        other?.semester === book.semester &&
        lesson.lesson_number !== null &&
        one.unit_number === lesson.unit_number &&
        one.lesson_number === lesson.lesson_number
      )
    })
  books.forEach((book, index) => {
    const main = books.find(({ semester }) => semester === book.semester)
    if (book !== main) return
    for (const lesson of lessons[index]) {
      const key = `${book.id} ${lesson.unit_number ?? lesson.unit_name}`
      const name = [
        lesson.unit_number && `الوحدة ${lesson.unit_number}`,
        lesson.unit_name && spoken(lesson.unit_name),
        several && SEMESTERS[book.semester],
      ]
        .filter(Boolean)
        .join("، ")
      const unit = units.get(key) ?? { key, name, columns: [] }
      unit.columns.push({ book, lesson, records: same(book, lesson) })
      units.set(key, unit)
    }
  })
  return [...units.values()]
}

function SubjectPage() {
  const { grade, title } = Route.useParams()
  const { data: all } = useSuspenseQuery(booksQuery)
  const { data: subjects } = useSuspenseQuery(recordQuery)
  const { data: places } = useSuspenseQuery(placesQuery)
  const books = booksOf(all, Number(grade), title)
  const lessons = useSuspenseQueries({
    queries: books.map(({ id }) => queryOptions(lessonsQuery(id))),
    combine: (found) => found.map(({ data }) => data),
  })
  usePageTitle(`تقدّمي في ${title}`)
  const record = subjects.find(
    (one) => one.subject === title && one.grade === Number(grade),
  )
  const [stopped] = placesIn(places, books)
  const units = unitsOf(books, lessons, record)
  const [first] = books
  const colour = subjectStyle(title)

  return (
    <>
      <Title back={<Back to="/progress" label="تقدّمي" />}>{title}</Title>
      <AppSheet className="pl-flow" style={colour as React.CSSProperties}>
        <section aria-label="التالي" className="app-panel">
          {stopped ? (
            <div>
              <StoppedLead {...stopped} />
            </div>
          ) : (
            <div>
              <Lead
                state="لم تبدأ هذه المادة بعد"
                title="ابدأ من أي درس"
                about={title}
                colour={colour["--subject-edge"]}
                more="اختر درسك من الفهرس."
              />
              <Link
                to="/book/$bookId"
                params={{ bookId: first.id }}
                className="app-key app-key-main"
              >
                افتح الفهرس
              </Link>
            </div>
          )}
          <ExamResults subjects={record ? [record] : []} />
        </section>
        <div className="app-canvas">
          {units.length > 0 && (
            <Units
              units={units}
              record={record}
              here={stopped?.place}
              // Another subject begins from its own place.
              key={`${grade} ${title}`}
            />
          )}
          <Elsewhere record={record} />
        </div>
      </AppSheet>
    </>
  )
}

/** A question left blank is no try (D141). */
const markOf = (idea: IdeaRecord) =>
  alone(idea) ? "tick" : idea.tries.length > 0 ? undefined : "none"

const has = ({ records }: Column) => records.length > 0

function Units({
  units,
  record,
  here,
}: {
  units: Unit[]
  record?: SubjectRecord
  here?: { book_id: string; page: number }
}) {
  const [chosen, setChosen] = useState(() => {
    const at = ({ book, lesson }: Column) =>
      book.id === here?.book_id &&
      lesson.first_page <= here.page &&
      here.page <= lesson.last_page
    const start = [at, has]
      .map((is) => units.find(({ columns }) => columns.some(is)))
      .find(Boolean)
    const unit = start ?? units[0]
    const column = unit.columns.find(at) ?? unit.columns.find(has)
    return { unit: unit.key, lesson: column?.lesson.first_page }
  })
  const unit = units.find(({ key }) => key === chosen.unit) ?? units[0]
  const column =
    unit.columns.find(({ lesson }) => lesson.first_page === chosen.lesson) ??
    unit.columns[0]
  const ideasOf = ({ records }: Column) => {
    const names = new Set(records.flatMap(({ ideas }) => ideas))
    return (record?.ideas ?? []).filter(({ idea }) => names.has(idea))
  }
  const solved = new Set(
    unit.columns
      .flatMap(ideasOf)
      .filter(alone)
      .map(({ idea }) => idea),
  ).size
  return (
    <div style={{ "--k": unit.columns.length } as React.CSSProperties}>
      {units.length > 1 && (
        <div className="pl-filters">
          <Select
            label="الوحدة"
            value={unit.key}
            onChange={(key) => {
              const next = units.find((one) => one.key === key)
              const at = next?.columns.find(has) ?? next?.columns[0]
              setChosen({ unit: key, lesson: at?.lesson.first_page })
            }}
            options={units.map(({ key, name }) => [key, name])}
          />
        </div>
      )}
      <fieldset aria-label="دروس الوحدة" className="pl-strip pl-lessons">
        {unit.columns.map(({ lesson }) => (
          <button
            key={lesson.first_page}
            type="button"
            data-lesson={lesson.first_page}
            aria-pressed={lesson === column.lesson}
            aria-label={[
              lesson.lesson_number && `الدرس ${lesson.lesson_number}`,
              spoken(lessonTitle(lesson)),
            ]
              .filter(Boolean)
              .join("، ")}
            onClick={() =>
              setChosen({ unit: unit.key, lesson: lesson.first_page })
            }
            className="pl-day"
          >
            <span>{spoken(lessonTitle(lesson))}</span>
            <b>{lesson.lesson_number ?? "•"}</b>
          </button>
        ))}
      </fieldset>
      <section aria-labelledby="proved">
        <div className="pl-lane-head">
          <h2 id="proved" className="app-strong">
            من حلّك
          </h2>
          <p data-alone>
            {solved > 0
              ? `${ideasText(solved)} وحدك`
              : record && answered(record)
                ? "لا أفكار حلّيتها وحدك في هذه الوحدة بعد"
                : "يظهر من أول امتحان تسلّمه"}
          </p>
        </div>
        <div aria-hidden="true" className="pl-lane">
          {unit.columns.map((one) => (
            <div
              key={one.lesson.first_page}
              data-on={one.lesson === column.lesson}
            >
              {ideasOf(one).map((idea) => (
                <Mark key={idea.idea} done={markOf(idea)} />
              ))}
            </div>
          ))}
        </div>
        <p aria-hidden="true" className="pl-legend">
          <span>
            <Mark done="tick" />
            وحدك
          </span>
          <span>
            <Mark />
            جرّبتها
          </span>
          <span>
            <Mark done="none" />
            لسّه ما جرّبتها
          </span>
        </p>
      </section>
      <LessonDetail
        key={column.lesson.first_page}
        column={column}
        ideas={ideasOf(column)}
      />
    </div>
  )
}

function LessonDetail({
  column: { book, lesson, records },
  ideas,
}: {
  column: Column
  ideas: IdeaRecord[]
}) {
  const sum = (of: "correct" | "wrong" | "blank" | "hints" | "solutions") =>
    records.reduce((total, one) => total + one[of], 0)
  const tally = {
    correct: sum("correct"),
    wrong: sum("wrong"),
    blank: sum("blank"),
  }
  const opened = [
    sum("hints") > 0 && `أسئلة فتحت تلميحها: ${sum("hints")}`,
    sum("solutions") > 0 && `أسئلة فتحت حلّها: ${sum("solutions")}`,
  ].filter(Boolean)
  return (
    <section
      aria-labelledby="lesson"
      aria-live="polite"
      data-lesson-detail
      className="app-part"
    >
      <div className="pl-lesson-head">
        <h2 id="lesson" className="pl-t20">
          {lesson.lesson_number && `${lesson.lesson_number}. `}
          {spoken(lessonTitle(lesson))}
        </h2>
        {lesson.prepared && (
          <Link
            to="/book/$bookId/$page"
            params={{ bookId: book.id, page: String(lesson.first_page) }}
            className="app-act"
          >
            <Icon name="subjects" />
            افتح الدرس في الكتاب
          </Link>
        )}
      </div>
      <p className="app-soft mb-2">
        {answered(tally)
          ? `${tallyText(tally).replaceAll(" · ", "، ")}.`
          : "لا إجابات مسجّلة في هذا الدرس بعد."}
        {opened.length > 0 && ` ${opened.join("، ")}.`}
      </p>
      <Ideas ideas={ideas} />
    </section>
  )
}

/** Ideas met in the exam of a unit, which names no lesson for its questions. */
function Elsewhere({ record }: { record?: SubjectRecord }) {
  if (!record) return null
  const placed = new Set(record.lessons.flatMap(({ ideas }) => ideas))
  const rest = record.ideas.filter(({ idea }) => !placed.has(idea))
  if (rest.length + record.without_idea === 0) return null
  return (
    <section aria-labelledby="rest" className="app-part">
      <h2 id="rest" className="pl-t20 mb-2">
        من امتحانات لا تخصّ درسًا واحدًا
      </h2>
      {rest.length > 0 && (
        <p data-alone className="app-soft mb-2">
          {aloneIn(rest) > 0
            ? `${ideasText(aloneIn(rest))} وحدك`
            : "لا أفكار حلّيتها وحدك هنا بعد"}
        </p>
      )}
      <Ideas ideas={rest} />
      {record.without_idea > 0 && (
        <p className="app-soft mt-2">
          أسئلة لم تُحدَّد فكرتها: {record.without_idea}
        </p>
      )}
    </section>
  )
}

function Ideas({ ideas }: { ideas: IdeaRecord[] }) {
  return (
    <ul>
      {ideas.map((one) => (
        <Idea key={one.idea} idea={one} />
      ))}
    </ul>
  )
}

/** An idea, and under it each time it was asked about. */
function Idea({ idea }: { idea: IdeaRecord }) {
  const id = useId()
  const [open, setOpen] = useState(false)
  return (
    <li data-idea>
      <button
        type="button"
        aria-expanded={open}
        aria-controls={id}
        onClick={() => setOpen(!open)}
        className="pl-idea"
      >
        <Mark done={markOf(idea)} />
        <ExamText text={idea.idea} />
        <span className="app-soft">{shortTally(idea) || "دون إجابة"}</span>
        <Icon name="down" className="app-soft" />
      </button>
      <div id={id} hidden={!open} className="pl-tries">
        {idea.tries.length === 0 && (
          <p className="app-soft">تركت سؤالها دون إجابة، فلا يُحسب خطأ.</p>
        )}
        <ol>
          {idea.tries.map((one) => (
            <li key={`${one.attempt_id} ${one.question_number}`}>
              <Link
                to="/result/$attemptId"
                params={{ attemptId: one.attempt_id }}
              >
                <span className="app-soft">{shortDay(one.submitted_at)}</span>
                <span>
                  {one.exam_title}، السؤال {one.question_number}
                </span>
                {one.outcome === "correct" ? (
                  <span className="pl-yes">
                    <Icon name="tick" />
                    صحيحة، وحدك
                  </span>
                ) : (
                  <span>غير صحيحة</span>
                )}
              </Link>
            </li>
          ))}
        </ol>
      </div>
    </li>
  )
}
