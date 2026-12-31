import {
  keepPreviousData,
  type UseQueryResult,
  useQuery,
} from "@tanstack/react-query"
import { Link } from "@tanstack/react-router"
import { useEffect, useRef, useState } from "react"

import { Icon } from "@/components/app/icon"
import { Over } from "@/components/app/over"
import { Seg } from "@/components/app/seg"
import { TwoBar } from "@/components/home/charts"
import { Cover } from "@/components/home/cover"
import { LockNote } from "@/components/locked"
import { Plus } from "@/components/plan/parts"
import type {
  AnswerCount,
  BookDetail,
  BookOnHome,
  ExamWithLessons,
  LessonAnswers,
  LessonProgress,
  PlanTask,
  PracticeDetail,
  StudentHome,
  TaskDetail,
} from "@/lib/api"
import { shortDate } from "@/lib/dates"
import {
  answersText,
  bookDetailQuery,
  dayWords,
  examDetailsQuery,
  examTitle,
  pagePictureUrl,
  practiceDetailQuery,
  type SheetName,
  signOf,
  taskDetailQuery,
  weekWords,
} from "@/lib/home"
import { BOOK_KIND, spoken, subjectStyle } from "@/lib/library"
import { lockOf, myPlanQuery } from "@/lib/plan"
import { clock, lengthOf, taskLink, taskTitle, useStart } from "@/lib/planner"
import { apiErrorMessage } from "@/lib/validation"

/** The time the sheet takes to leave, as in styles/home.css. */
const LEAVE_MS = 200
const HEADING = "sheet-title"

/**
 * The one way every card opens its details: a sheet from the left over the
 * page, or the whole screen of a phone. One head, one body, one key at its foot.
 */
export function Details({
  sheet,
  at,
  home,
  onClose,
}: {
  sheet: SheetName
  /** The day, the week, the book or the task that was pressed. */
  at?: string
  home: StudentHome
  onClose: () => void
}) {
  const props = { home, at }
  switch (sheet) {
    case "answers":
      return home.practice ? <Answers {...props} onClose={onClose} /> : null
    case "tasks":
      return home.tasks ? <Tasks {...props} onClose={onClose} /> : null
    case "books":
      return <Books {...props} onClose={onClose} />
    case "exams":
      return <Exams onClose={onClose} />
    case "task": {
      const task = home.today_tasks.find(({ id }) => id === at)
      return task ? <Task task={task} onClose={onClose} /> : null
    }
  }
}

function Sheet({
  name,
  title,
  about,
  foot,
  onClose,
  children,
}: {
  name: SheetName
  title: React.ReactNode
  about: React.ReactNode
  foot?: React.ReactNode
  onClose: () => void
  children: React.ReactNode
}) {
  return (
    <Over
      label={HEADING}
      className={`hm-sheet hm-sheet-${name}`}
      leaveMs={LEAVE_MS}
      onClose={onClose}
    >
      {(close) => (
        <>
          <header>
            <button
              type="button"
              data-close
              aria-label="ارجع إلى لوحتي"
              onClick={close}
              className="app-square"
            >
              <Icon name="back" size={20} />
            </button>
            <div>
              <h2 id={HEADING}>{title}</h2>
              <p>{about}</p>
            </div>
          </header>
          {/* It scrolls, so the keyboard has to reach it. */}
          {/* biome-ignore lint/a11y/noNoninteractiveTabindex: it scrolls. */}
          <div tabIndex={0} className="hm-body">
            {children}
          </div>
          {foot && <footer>{foot}</footer>}
        </>
      )}
    </Over>
  )
}

/** What the server says, or why it does not. */
function Answer<T>({
  query: { data, error, refetch },
  children,
}: {
  query: UseQueryResult<T>
  children: (data: T) => React.ReactNode
}) {
  if (data) return children(data)
  if (!error) return <p role="status">جارٍ التحميل…</p>
  const lock = lockOf(error)
  if (lock) return <LockNote lock={lock} />
  return (
    <div role="alert" className="grid justify-items-start gap-3">
      <p className="app-no">{apiErrorMessage(error)}</p>
      <button type="button" className="app-key" onClick={() => refetch()}>
        حاول مرة ثانية
      </button>
    </div>
  )
}

type Props = { home: StudentHome; at?: string; onClose: () => void }

function Figure({
  name,
  value,
  of,
}: {
  name: string
  value: React.ReactNode
  of?: React.ReactNode
}) {
  return (
    <div>
      <dt>{name}</dt>
      <dd>
        {value} {of !== undefined && <small>من {of}</small>}
      </dd>
    </div>
  )
}

export function SubjectTile({ subject }: { subject: string | null }) {
  return (
    <span
      aria-hidden="true"
      style={subjectStyle(subject ?? "") as React.CSSProperties}
      className="hm-tile"
    >
      <Icon name={signOf(subject)} size={20} />
    </span>
  )
}

// --- «إجاباتك» ------------------------------------------------------------------

const RANGES: { value: "d" | "w"; name: string }[] = [
  { value: "d", name: "7 أيام" },
  { value: "w", name: "8 أسابيع" },
]
export type Range = (typeof RANGES)[number]["value"]

export const RangePick = ({
  value,
  onChange,
}: {
  value: Range
  onChange: (value: Range) => void
}) => <Seg label="المدة" options={RANGES} value={value} onChange={onChange} />

function Answers({ home, at, onClose }: Props) {
  const [range, setRange] = useState<Range>(at?.[0] === "w" ? "w" : "d")
  const period = home.practice?.[range === "w" ? "weeks" : "days"]
  if (!period) return null
  const { points, right, wrong } = period
  const pressed = at?.[0] === range ? Number(at.slice(1)) : Number.NaN
  return (
    <Sheet
      name="answers"
      title="إجاباتك"
      about={range === "w" ? "آخر 8 أسابيع" : "آخر 7 أيام"}
      foot={<Review />}
      onClose={onClose}
    >
      <RangePick value={range} onChange={setRange} />
      <dl className="hm-figures">
        <Figure name="صحيحة" value={right} />
        <Figure name="خطأ" value={wrong} />
        <Figure name="أجبت عنها" value={right + wrong} />
      </dl>
      <Stretches
        key={range}
        title={range === "w" ? "أسبوعًا بعد أسبوع" : "يومًا بيوم"}
        points={points}
        words={points.map(({ last }) =>
          range === "w" ? weekWords(last) : dayWords(last, home.today),
        )}
        start={points[pressed] ? pressed : points.length - 1}
      />
      <Alone count={period} />
      <ByLesson first={period.first} last={period.last} />
    </Sheet>
  )
}

/** The notebook of mistakes begins with Plus (D251): said on the key itself. */
function Review() {
  const { data: mine } = useQuery(myPlanQuery)
  if (!mine) return null
  const open = mine.features.some(
    (one) => one.key === "progress.mastery" && one.open,
  )
  return (
    <Link
      to="/progress/mistakes"
      data-notebook={open ? "open" : "locked"}
      className={open ? "app-key app-key-main" : "app-key"}
    >
      راجع أخطاءك
      {!open && <Plus />}
    </Link>
  )
}

function Stretches({
  title,
  points,
  words,
  start,
}: {
  title: string
  points: (AnswerCount & { first: string })[]
  words: { under: string; name: string }[]
  start: number
}) {
  const [chosen, setChosen] = useState(start)
  const most = Math.max(...points.map(({ right, wrong }) => right + wrong), 1)
  const textOf = (index: number) =>
    `${words[index].name}: ${answersText(points[index])}`
  return (
    <section>
      <h3>{title}</h3>
      <p className="hm-legend">
        <span>
          <i className="hm-right" />
          صحيحة
        </span>
        <span>
          <i className="hm-wrong" />
          خطأ
        </span>
      </p>
      <div
        className="hm-stretches"
        style={{
          gridTemplateColumns: `repeat(${points.length}, minmax(0, 1fr))`,
        }}
      >
        {points.map(({ first, right, wrong }, index) => (
          <button
            key={first}
            type="button"
            aria-pressed={index === chosen}
            aria-label={textOf(index)}
            onClick={() => setChosen(index)}
          >
            <span>
              {wrong > 0 && (
                <i
                  className="hm-wrong"
                  style={{ height: `${(wrong / most) * 100}%` }}
                />
              )}
              {right > 0 && (
                <i
                  className="hm-right"
                  style={{ height: `${(right / most) * 100}%` }}
                />
              )}
            </span>
            <em>{words[index].under}</em>
          </button>
        ))}
      </div>
      <p aria-live="polite" className="hm-chosen">
        {textOf(chosen)}
      </p>
    </section>
  )
}

function Alone({ count }: { count: AnswerCount }) {
  const { alone, with_help, wrong, solution_opened } = count
  if (alone + with_help + wrong === 0) return null
  return (
    <section>
      <h3>وحدك أم بمساعدة</h3>
      <div aria-hidden="true" className="hm-help">
        {alone > 0 && <i className="hm-right" style={{ flex: alone }} />}
        {with_help > 0 && (
          <i className="hm-helped" style={{ flex: with_help }} />
        )}
        {wrong > 0 && <i className="hm-wrong" style={{ flex: wrong }} />}
      </div>
      <ul className="hm-help-list">
        <li>
          <i className="hm-right" />
          <b>{alone}</b> صحيحة وحدك
        </li>
        <li>
          <i className="hm-helped" />
          <b>{with_help}</b> صحيحة بعد تلميح
        </li>
        <li>
          <i className="hm-wrong" />
          <b>{wrong}</b> خطأ
          {wrong > 0 && `، فتحت الحل في ${solution_opened} منها`}
        </li>
      </ul>
    </section>
  )
}

const lessonKey = ({ book_id, first_page, subject }: LessonAnswers) =>
  `${book_id} ${first_page} ${first_page === null ? subject : ""}`

/** The rows of the days, one for each lesson, the most wrong first. */
function lessonsOf({ rows }: PracticeDetail) {
  const found = new Map<string, LessonAnswers>()
  for (const { day: _, ...row } of rows) {
    const key = lessonKey(row)
    const before = found.get(key)
    found.set(
      key,
      before
        ? {
            ...before,
            right: before.right + row.right,
            wrong: before.wrong + row.wrong,
          }
        : row,
    )
  }
  return [...found.values()].sort((a, b) => b.wrong - a.wrong)
}

const lessonName = ({ lesson }: Pick<LessonAnswers, "lesson">) =>
  lesson?.lesson_name ? spoken(lesson.lesson_name) : "أسئلة بلا درس محدّد"

function ByLesson({ first, last }: { first: string; last: string }) {
  const query = useQuery({
    ...practiceDetailQuery(first, last),
    placeholderData: keepPreviousData,
  })
  return (
    <Answer query={query}>
      {(data) => {
        const all = lessonsOf(data)
        const top = data.most_wrong.filter(({ wrong }) => wrong > 0).slice(0, 3)
        const rest = all.filter(
          (one) => !top.some((each) => lessonKey(each) === lessonKey(one)),
        )
        const longest = (some: AnswerCount[]) =>
          Math.max(...some.map(({ right, wrong }) => right + wrong), 1)
        const most = longest(all)
        const subjects = data.subjects.filter(
          ({ right, wrong }) => right + wrong > 0,
        )
        return (
          <>
            {subjects.length > 0 && (
              <section>
                <h3>حسب المادة</h3>
                <ul className="hm-list">
                  {subjects.map((one) => (
                    <li key={one.subject} className="hm-list-tile">
                      <SubjectTile subject={one.subject} />
                      <span className="hm-name">
                        <b>{one.subject ?? "كتاب لم يعد هنا"}</b>
                        <small>{answersText(one)}</small>
                      </span>
                      <TwoBar {...one} most={longest(subjects)} />
                    </li>
                  ))}
                </ul>
              </section>
            )}
            {top.length > 0 && (
              <section>
                <h3>أكثر الدروس خطأً</h3>
                <ul className="hm-list">
                  {top.map((one) => (
                    <LessonRow key={lessonKey(one)} row={one} most={most}>
                      {one.can_practise && one.book_id && one.first_page && (
                        <Link
                          to="/book/$bookId/lesson/$first/test"
                          params={{
                            bookId: one.book_id,
                            first: String(one.first_page),
                          }}
                          aria-label={`تدرّب: ${lessonName(one)}`}
                          className="app-key"
                        >
                          تدرّب
                        </Link>
                      )}
                    </LessonRow>
                  ))}
                </ul>
              </section>
            )}
            {rest.length > 0 && (
              <section>
                <h3>{top.length > 0 ? "باقي الدروس" : "الدروس"}</h3>
                <ul className="hm-list">
                  {rest.map((one) => (
                    <LessonRow key={lessonKey(one)} row={one} most={most} />
                  ))}
                </ul>
              </section>
            )}
          </>
        )
      }}
    </Answer>
  )
}

function LessonRow({
  row,
  most,
  children,
}: {
  row: LessonAnswers
  most: number
  children?: React.ReactNode
}) {
  return (
    <li>
      <span className="hm-name">
        <b>{lessonName(row)}</b>
        <small>
          {[row.subject, answersText(row)].filter(Boolean).join("، ")}
        </small>
      </span>
      {children}
      <TwoBar {...row} most={most} />
    </li>
  )
}

// --- «مهام الأسبوع» -------------------------------------------------------------

function Tasks({ home, at, onClose }: Props) {
  const { first, last } = home.tasks ?? { first: "", last: "" }
  const query = useQuery(taskDetailQuery(first, last))
  return (
    <Sheet
      name="tasks"
      title="مهام الأسبوع"
      about={`من ${dayWords(first, home.today).name} إلى اليوم`}
      foot={
        <Link to="/today" className="app-key app-key-main">
          افتح خطتي
        </Link>
      }
      onClose={onClose}
    >
      <Answer query={query}>
        {(data) => <TaskDays data={data} at={at} />}
      </Answer>
    </Sheet>
  )
}

const stateWords = (task: PlanTask, today: string) => {
  if (task.state === "done") return "أنجزتها"
  if (task.state === "started") return "بدأتها"
  return task.day === today && task.state !== "missed"
    ? "لم تبدأ بعد"
    : "لم تُنجز"
}

function TaskState({ task, today }: { task: PlanTask; today: string }) {
  const done = task.state === "done"
  return (
    <span className={done ? "hm-state hm-state-done" : "hm-state"}>
      {done && <Icon name="tick" />}
      {stateWords(task, today)}
    </span>
  )
}

const taskFacts = ({ start_minute, minutes }: PlanTask) =>
  [start_minute !== null && clock(start_minute), lengthOf(minutes)]
    .filter(Boolean)
    .join("، ")

function TaskDays({ data, at }: { data: TaskDetail; at?: string }) {
  const chosen = useRef<HTMLElement>(null)
  useEffect(() => {
    const { current } = chosen
    const body = current?.closest<HTMLElement>(".hm-body")
    if (current && body) body.scrollTop = Math.max(0, current.offsetTop - 12)
  }, [])
  const days = data.days.filter(({ planned }) => planned > 0).reverse()
  return (
    <>
      <dl className="hm-figures">
        <Figure name="أنجزتها" value={data.done} of={data.planned} />
        <Figure
          name="دقائق أنجزتها"
          value={data.done_minutes}
          of={data.planned_minutes}
        />
      </dl>
      {days.length === 0 && <p className="app-soft">لا مهام في هذه الأيام.</p>}
      {days.map((day) => {
        const [name, date] = dayWords(day.day, data.today).name.split(" ")
        const on = day.day === at
        return (
          <section
            key={day.day}
            ref={on ? chosen : undefined}
            data-day={day.day}
            className={on ? "hm-day hm-day-on" : "hm-day"}
          >
            <h3>
              {name} <span>{date}</span>
              <small>
                {day.done} من {day.planned}، {day.done_minutes} من{" "}
                {lengthOf(day.planned_minutes)}
              </small>
            </h3>
            <ul className="hm-list">
              {day.tasks.map((task) => (
                <li key={task.id} className="hm-list-tile">
                  <SubjectTile subject={task.subject} />
                  <span className="hm-name">
                    <b>{taskTitle(task)}</b>
                    <small>
                      {task.subject}، {taskFacts(task)}
                    </small>
                  </span>
                  <TaskState task={task} today={data.today} />
                </li>
              ))}
            </ul>
          </section>
        )
      })}
    </>
  )
}

// --- «أين وصلت في كتبك» ---------------------------------------------------------

function Books({ home, at, onClose }: Props) {
  const opened = home.books.filter(({ place }) => place)
  const [id, setId] = useState(
    opened.find(({ book_id }) => book_id === at)?.book_id ?? opened[0]?.book_id,
  )
  const query = useQuery({ ...bookDetailQuery(id ?? ""), enabled: !!id })
  const book = opened.find(({ book_id }) => book_id === id)
  if (!book?.place) return null
  const number = book.place.printed_page_number ?? book.place.page
  return (
    <Sheet
      name="books"
      title="أين وصلت في كتبك"
      about="درسًا بعد درس"
      foot={
        <Link
          to="/book/$bookId/$page"
          params={{ bookId: book.book_id, page: String(book.place.page) }}
          className="app-key app-key-main"
        >
          كمّل من صفحة {number}
        </Link>
      }
      onClose={onClose}
    >
      <BookPick books={opened} value={book.book_id} onChange={setId} />
      <div
        data-book={book.book_id}
        style={subjectStyle(book.subject) as React.CSSProperties}
      >
        <Answer query={query}>
          {(data) => <BookLessons book={book} data={data} />}
        </Answer>
      </div>
    </Sheet>
  )
}

function BookPick({
  books,
  value,
  onChange,
}: {
  books: BookOnHome[]
  value: string
  onChange: (id: string) => void
}) {
  return (
    <div
      role="radiogroup"
      aria-label="الكتاب"
      className="hm-books"
      onKeyDown={(event) => {
        const step = {
          ArrowRight: -1,
          ArrowUp: -1,
          ArrowLeft: 1,
          ArrowDown: 1,
        }[event.key]
        if (!step) return
        event.preventDefault()
        const now = books.findIndex(({ book_id }) => book_id === value)
        const next = (now + step + books.length) % books.length
        onChange(books[next].book_id)
        event.currentTarget
          .querySelectorAll<HTMLElement>("[role=radio]")
          [next]?.focus()
      }}
    >
      {books.map(({ book_id, subject, kind }) => (
        // biome-ignore lint/a11y/useSemanticElements: a key with a picture, and no field of a form.
        <button
          key={book_id}
          type="button"
          role="radio"
          aria-checked={book_id === value}
          tabIndex={book_id === value ? 0 : -1}
          onClick={() => onChange(book_id)}
        >
          <Cover bookId={book_id} subject={subject} />
          <span className="hm-name">
            <b>{subject}</b>
            <small>{BOOK_KIND[kind]}</small>
          </span>
        </button>
      ))}
    </div>
  )
}

const LESSON_STATE: Record<LessonProgress["state"], string> = {
  done: "انتهيت منه",
  in_progress: "بدأته",
  not_started: "لم تبدأه",
}

function BookLessons({ book, data }: { book: BookOnHome; data: BookDetail }) {
  const { page = 0, share = 0, printed_page_number } = book.place ?? {}
  const units: { name: string; lessons: LessonProgress[] }[] = []
  for (const one of data.lessons) {
    const name = [
      one.unit_number && `الوحدة ${one.unit_number}`,
      one.unit_name && spoken(one.unit_name),
    ]
      .filter(Boolean)
      .join(": ")
    if (units.at(-1)?.name !== name) units.push({ name, lessons: [] })
    units.at(-1)?.lessons.push(one)
  }
  const here = data.lessons.find(
    ({ first_page, last_page }) => first_page <= page && page <= last_page,
  )
  return (
    <>
      <dl className="hm-figures">
        <Figure
          name="صفحتك"
          value={printed_page_number ?? page}
          of={book.page_count}
        />
        <Figure
          name="أسئلة كتبت فيها"
          value={data.written}
          of={data.questions}
        />
      </dl>
      <div aria-hidden="true" className="hm-way">
        <i style={{ width: `${share * 100}%` }} />
      </div>
      {units.map(({ name, lessons }) => (
        <section key={lessons[0].first_page}>
          {name && <h3>{name}</h3>}
          <ul className="hm-list">
            {lessons.map((one) => (
              <li
                key={one.first_page}
                data-state={one.state}
                className="hm-list-tile"
              >
                <Part lesson={one} />
                <span className="hm-name">
                  <b>
                    {one.lesson_name
                      ? spoken(one.lesson_name)
                      : `الدرس ${one.lesson_number ?? ""}`}
                  </b>
                  <small>
                    {one === here && "أنت هنا، "}من صفحة{" "}
                    {one.printed_page_number ?? one.first_page}
                  </small>
                </span>
                <span
                  className={
                    one.state === "done"
                      ? "hm-state hm-state-two hm-state-done"
                      : "hm-state hm-state-two"
                  }
                >
                  {LESSON_STATE[one.state]}
                  <small>
                    كتبت في {one.written} من {one.questions}
                  </small>
                </span>
              </li>
            ))}
          </ul>
        </section>
      ))}
    </>
  )
}

/** How much of the lesson was written on, and a tick once it is over. */
function Part({
  lesson: { state, written, questions },
}: {
  lesson: LessonProgress
}) {
  const share = questions ? (written / questions) * 100 : 0
  return (
    <span
      aria-hidden="true"
      className={state === "done" ? "hm-part hm-part-done" : "hm-part"}
      style={
        { "--v": `${written ? Math.max(8, share) : 0}%` } as React.CSSProperties
      }
    >
      {state === "done" && <Icon name="tick" />}
    </span>
  )
}

// --- «امتحاناتك» ----------------------------------------------------------------

function Exams({ onClose }: { onClose: () => void }) {
  const query = useQuery(examDetailsQuery)
  return (
    <Sheet
      name="exams"
      title="امتحاناتك"
      about="التي سلّمتها"
      foot={
        <Link to="/exams" className="app-key app-key-main">
          كل امتحاناتي
        </Link>
      }
      onClose={onClose}
    >
      <Answer query={query}>
        {({ exams }) =>
          exams.map((one) => <ExamPart key={one.attempt_id} exam={one} />)
        }
      </Answer>
    </Sheet>
  )
}

const OUTCOME = {
  correct: ["صحيح", "tick"],
  wrong: ["خطأ", "close"],
  blank: ["بلا جواب", "minus"],
} as const

function ExamPart({ exam }: { exam: ExamWithLessons }) {
  const questions = exam.lessons
    .flatMap(({ lesson, questions: own }) =>
      own.map((one) => ({ ...one, lesson })),
    )
    .sort((a, b) => a.number - b.number)
  const missed = questions.filter(
    ({ outcome, lesson }) => outcome !== "correct" && lesson?.lesson_name,
  )
  const title = examTitle(exam)
  return (
    <section>
      <h3>
        {title} <span>{shortDate(new Date(exam.submitted_at))}</span>
        <small className="hm-score">
          {exam.score} من {exam.total_marks}
        </small>
      </h3>
      <ol className="hm-questions">
        {questions.map(({ number, outcome }) => (
          <li key={number} data-outcome={outcome}>
            <b>{number}</b>
            <span className="sr-only">{OUTCOME[outcome][0]}</span>
            <Icon name={OUTCOME[outcome][1]} />
          </li>
        ))}
      </ol>
      {missed.map(({ number, lesson }) => (
        <p key={number} className="hm-missed">
          <b>السؤال {number}</b> من درس «{spoken(lesson?.lesson_name ?? "")}»
        </p>
      ))}
      {exam.wrong + exam.blank === 0 && (
        <p className="hm-missed">كل إجاباتك صحيحة.</p>
      )}
      <Link
        to="/result/$attemptId"
        params={{ attemptId: exam.attempt_id }}
        aria-label={`نتيجة الامتحان: ${title}`}
        className="app-key"
      >
        نتيجة الامتحان
      </Link>
    </section>
  )
}

// --- a task of today --------------------------------------------------------------

function Task({ task, onClose }: { task: PlanTask; onClose: () => void }) {
  const begin = useStart()
  const { data: book } = useQuery(bookDetailQuery(task.book_id))
  const [failed, setFailed] = useState(false)
  const lesson = book?.lessons.find(
    ({ first_page }) => first_page === task.lesson?.first_page,
  )
  const number = task.printed_page_number ?? task.page
  const facts: [string, React.ReactNode][] = [
    ["المادة", `${task.subject}، ${BOOK_KIND[task.book_kind]}`],
    ["من صفحة", number],
    ["الوقت", taskFacts(task)],
    ["الحالة", stateWords(task, task.day ?? "")],
    ...(lesson
      ? ([["أسئلة كتبت فيها", `${lesson.written} من ${lesson.questions}`]] as [
          string,
          string,
        ][])
      : []),
  ]
  return (
    <Sheet
      name="task"
      title={taskTitle(task)}
      about="مهمة اليوم"
      foot={
        <Link
          {...taskLink(task)}
          onClick={() => begin(task)}
          className="app-key app-key-main"
        >
          {beginWord(task)}
        </Link>
      }
      onClose={onClose}
    >
      <div className={failed ? "hm-task hm-task-alone" : "hm-task"}>
        {!failed && (
          <img
            src={pagePictureUrl(task.book_id, task.page, 828)}
            alt={`صفحة ${number} من كتاب ${task.subject}`}
            draggable={false}
            onError={() => setFailed(true)}
          />
        )}
        <dl>
          {facts.map(([name, value]) => (
            <div key={name}>
              <dt>{name}</dt>
              <dd>{value}</dd>
            </div>
          ))}
        </dl>
      </div>
    </Sheet>
  )
}

export const beginWord = ({ state }: PlanTask) =>
  state === "done" ? "راجعها" : state === "started" ? "كمّل" : "ابدأ"
