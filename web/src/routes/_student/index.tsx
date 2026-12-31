import { useQuery, useSuspenseQuery } from "@tanstack/react-query"
import { createFileRoute, Link } from "@tanstack/react-router"
import { useState } from "react"
import { z } from "zod"

import { Icon } from "@/components/app/icon"
import {
  AnswersLine,
  CountUp,
  Marks,
  Ring,
  TaskBars,
} from "@/components/home/charts"
import { Cover } from "@/components/home/cover"
import {
  beginWord,
  Details,
  type Range,
  RangePick,
  SubjectTile,
} from "@/components/home/sheets"
import { LockNote } from "@/components/locked"
import { RecoveryReminder } from "@/components/recovery"
import "@/styles/home.css"
import type { StudentHome } from "@/lib/api"
import { dayOf, longDay } from "@/lib/dates"
import {
  byHour,
  dayWords,
  examTitle,
  homeQuery,
  loadHome,
  pagePictureUrl,
  SHEETS,
  type SheetName,
  weekWords,
} from "@/lib/home"
import {
  BOOK_KIND,
  booksQuery,
  spoken,
  subjectColours,
  subjectStyle,
} from "@/lib/library"
import { type Lock, lockOf } from "@/lib/plan"
import { clock, taskLink, taskTitle, useStart } from "@/lib/planner"
import { meQuery, newCodeQuery } from "@/lib/student"
import { searchOf } from "@/lib/subjects"
import { usePageTitle } from "@/lib/use-page-title"
import { cn } from "@/lib/utils"

/** «لوحتي» (board J99): the first page after the log-in. */
export const Route = createFileRoute("/_student/")({
  // The open sheet stands in the address, so that a phone's back button closes it.
  validateSearch: z.object({
    sheet: z.enum(SHEETS).optional().catch(undefined),
    at: z.string().optional().catch(undefined),
  }),
  loader: async ({ context: { queryClient, visitor } }) => {
    // A visitor sees the landing page at this address, and has no home.
    if (visitor) return {}
    const [lock] = await Promise.all([
      loadHome(queryClient).then(
        () => undefined,
        (error) => {
          const found = lockOf(error)
          if (!found) throw error
          return found
        },
      ),
      queryClient.ensureQueryData(booksQuery),
    ])
    return { lock }
  },
  component: HomePage,
})

/** Before the consent nothing is recorded, and nothing is asked for (D246). */
function HomePage() {
  const { lock } = Route.useLoaderData()
  usePageTitle("لوحتي")
  return lock ? <Locked lock={lock} /> : <Opened />
}

function Locked({ lock }: { lock: Lock }) {
  return (
    <Frame today={new Date()} note={<LockNote lock={lock} />}>
      <Begin />
      <Today />
      <NothingYet />
    </Frame>
  )
}

function Opened() {
  const { data: home } = useSuspenseQuery(homeQuery)
  const { sheet, at } = Route.useSearch()
  const navigate = Route.useNavigate()
  const open = (name: SheetName, which?: string) =>
    navigate({ search: { sheet: name, at: which }, resetScroll: false })
  const opened = home.books.filter(({ place }) => place)
  const begun =
    home.practice || home.tasks || opened.length || home.exams.length
  return (
    <Frame today={dayOf(home.today) ?? new Date()}>
      {home.stopped ? <GoOn stopped={home.stopped} /> : <Begin />}
      <Today home={home} onOpen={open} />
      {begun ? (
        <>
          {home.practice ? (
            <AnswersCard
              practice={home.practice}
              today={home.today}
              onOpen={open}
            />
          ) : (
            <NothingYet />
          )}
          {home.tasks && (
            <WeekCard tasks={home.tasks} today={home.today} onOpen={open} />
          )}
          {opened.length > 0 && <BooksCard books={opened} onOpen={open} />}
          {home.exams.length > 0 && (
            <ExamsCard exams={home.exams} onOpen={open} />
          )}
        </>
      ) : (
        <NothingYet />
      )}
      {sheet && (
        <Details
          key={`${sheet} ${at}`}
          sheet={sheet}
          at={at}
          home={home}
          onClose={() =>
            navigate({ search: {}, replace: true, resetScroll: false })
          }
        />
      )}
    </Frame>
  )
}

function Frame({
  today,
  note,
  children,
}: {
  today: Date
  note?: React.ReactNode
  children: React.ReactNode
}) {
  const { data: me } = useQuery(meQuery)
  const { data: code } = useQuery(newCodeQuery)
  return (
    <main className="hm-page">
      <header className="app-title hm-title">
        <div>
          <h1 tabIndex={-1}>
            أهلًا <bdi>{me?.name}</bdi>
          </h1>
          <p>{longDay(today)}</p>
        </div>
      </header>
      <div className="hm-in">
        {note}
        {/* A code is on the screen this once, so it comes before all else. */}
        {code && <RecoveryReminder />}
        <div className="hm-cards">{children}</div>
        {!code && <RecoveryReminder />}
      </div>
    </main>
  )
}

type Open = (sheet: SheetName, at?: string) => void

/** A card whose name is its key: the whole of it answers. */
function Card({
  sheet,
  title,
  onOpen,
  className,
  children,
}: {
  sheet: SheetName
  title: string
  onOpen: Open
  className?: string
  children: React.ReactNode
}) {
  return (
    <section data-card={sheet} className={cn("hm-card", className)}>
      <header>
        <h2>
          <button
            type="button"
            aria-haspopup="dialog"
            onClick={() => onOpen(sheet)}
            className="hm-open"
          >
            {title}
          </button>
        </h2>
        <span aria-hidden="true" className="hm-more">
          التفاصيل
          <Icon name="next" />
        </span>
      </header>
      {children}
    </section>
  )
}

// --- the two first things ---------------------------------------------------------

const Lines = () => (
  <svg
    aria-hidden="true"
    viewBox="0 0 600 260"
    preserveAspectRatio="xMidYMid slice"
    className="hm-art"
  >
    {Array.from({ length: 7 }, (_, i) => (
      <path
        key={i}
        d={`M-20 ${210 - i * 9}C90 ${200 - i * 8} 120 ${40 + i * 16} 230 ${60 + i * 14}S360 ${230 - i * 4} 440 ${150 - i * 2} 540 ${20 + i * 12} 640 ${50 + i * 10}`}
      />
    ))}
  </svg>
)

function GoOn({ stopped }: { stopped: NonNullable<StudentHome["stopped"]> }) {
  const { book_id, subject, kind, place, lesson, activity, view } = stopped
  const [failed, setFailed] = useState(false)
  const number = place.printed_page_number ?? place.page
  const maths = subjectColours(subject).startsWith("bg-math")
  return (
    <section
      data-card="stopped"
      style={subjectStyle(subject) as React.CSSProperties}
      className={cn("hm-hero", maths && "hm-hero-maths")}
    >
      <Lines />
      <div className="hm-hero-words">
        <h2>كمّل من مكانك</h2>
        <p className="hm-where">
          {lesson?.lesson_name ? spoken(lesson.lesson_name) : BOOK_KIND[kind]}
        </p>
        <p>
          {subject}، صفحة {number}
        </p>
        <Link
          to="/book/$bookId/$page"
          params={{ bookId: book_id, page: String(place.page) }}
          search={searchOf({
            ...place,
            book_id,
            lesson_name: null,
            activity_id: activity?.activity_id ?? null,
            view,
          })}
          aria-label={`كمّل من صفحة ${number}`}
          className="app-key app-key-main"
        >
          كمّل
        </Link>
      </div>
      {!failed && (
        <span className="hm-hero-page">
          <img
            src={pagePictureUrl(book_id, place.page, 828)}
            alt={`صفحة ${number} من كتاب ${subject}`}
            draggable={false}
            onError={() => setFailed(true)}
          />
        </span>
      )}
    </section>
  )
}

/** Before any book was opened. */
function Begin() {
  const { data: books } = useSuspenseQuery(booksQuery)
  const { data: me } = useQuery(meQuery)
  const own = books.filter(({ grade }) => grade === me?.grade).slice(0, 3)
  return (
    <section data-card="begin" className="hm-hero hm-hero-new">
      <div className="hm-hero-words">
        <h2>اختر كتابك</h2>
        <p className="hm-where">ابدأ من أي صفحة</p>
        <p>كتبك جاهزة في «موادي».</p>
        <Link to="/subjects" className="app-key app-key-main">
          موادي
        </Link>
      </div>
      <div aria-hidden="true" className="hm-fan" data-count={own.length}>
        {[...own].reverse().map(({ id, title, kind }) => (
          <Cover key={id} bookId={id} subject={title} kind={BOOK_KIND[kind]} />
        ))}
      </div>
    </section>
  )
}

/** More than this are in «خطتي». */
const ON_CARD = 4

function Today({ home, onOpen }: { home?: StudentHome; onOpen?: Open }) {
  const begin = useStart()
  const tasks = [...(home?.today_tasks ?? [])].sort(byHour).slice(0, ON_CARD)
  return (
    <section data-card="today" className="hm-card">
      <header>
        <h2>مهام اليوم</h2>
        {home?.tasks && (
          <Link to="/today" className="app-quiet">
            كل الخطة
          </Link>
        )}
      </header>
      {tasks.length > 0 ? (
        <ul className="hm-tasks">
          {tasks.map((task) => {
            const done = task.state === "done"
            return (
              <li key={task.id} className={cn(done && "hm-task-done")}>
                <SubjectTile subject={task.subject} />
                <span className="hm-name">
                  <b>
                    <button
                      type="button"
                      aria-haspopup="dialog"
                      onClick={() => onOpen?.("task", task.id)}
                      className="hm-open"
                    >
                      {taskTitle(task)}
                    </button>
                  </b>
                  <small>
                    {[
                      task.subject,
                      task.start_minute !== null && clock(task.start_minute),
                    ]
                      .filter(Boolean)
                      .join("، ")}
                  </small>
                </span>
                {done ? (
                  <span className="hm-ticked">
                    <Icon name="tick" />
                    <span className="sr-only">أنجزتها</span>
                  </span>
                ) : (
                  <Link
                    {...taskLink(task)}
                    onClick={() => begin(task)}
                    aria-label={`${beginWord(task)}: ${taskTitle(task)}`}
                    className="app-quiet"
                  >
                    {beginWord(task)}
                  </Link>
                )}
              </li>
            )
          })}
        </ul>
      ) : (
        <div className="hm-empty">
          {home?.tasks ? (
            <p>لا مهام لهذا اليوم.</p>
          ) : (
            <>
              <p>لا خطة بعد. الدراسة مفتوحة من دونها.</p>
              <Link to="/arrange" className="app-key">
                أنشئ خطتي
              </Link>
            </>
          )}
        </div>
      )}
    </section>
  )
}

function NothingYet() {
  return (
    <section data-card="nothing" className="hm-card hm-nothing">
      <h2>تقدّمك</h2>
      <div aria-hidden="true">
        <i />
        <i />
        <i />
        <i />
        <span>
          <Icon name="progress" size={40} />
        </span>
      </div>
      <p>تظهر رسوم تقدّمك هنا من أول سؤال تحلّه.</p>
    </section>
  )
}

// --- the charts -------------------------------------------------------------------

function Change({ change }: { change: number | null }) {
  if (change === null) return null
  if (change === 0) return <span>مثل الأسبوع الماضي</span>
  return (
    <span className={cn("hm-change", change > 0 && "hm-change-up")}>
      <Icon name={change > 0 ? "rise" : "fall"} />
      {Math.abs(change)} {change > 0 ? "أكثر" : "أقل"} من الأسبوع الماضي
    </span>
  )
}

function AnswersCard({
  practice,
  today,
  onOpen,
}: {
  practice: NonNullable<StudentHome["practice"]>
  today: string
  onOpen: Open
}) {
  const [range, setRange] = useState<Range>("d")
  const { points } = practice[range === "w" ? "weeks" : "days"]
  return (
    <Card sheet="answers" title="إجاباتك الصحيحة" onOpen={onOpen}>
      <div className="hm-lead">
        <b>
          <CountUp value={practice.days.right} />
        </b>
        <span>هذا الأسبوع</span>
        <Change change={practice.days.change} />
        <RangePick value={range} onChange={setRange} />
      </div>
      <AnswersLine
        key={range}
        points={points}
        words={points.map(({ last }) =>
          range === "w" ? weekWords(last) : dayWords(last, today),
        )}
        onOpen={(index) => onOpen("answers", `${range}${index}`)}
      />
    </Card>
  )
}

function WeekCard({
  tasks,
  today,
  onOpen,
}: {
  tasks: NonNullable<StudentHome["tasks"]>
  today: string
  onOpen: Open
}) {
  return (
    <Card sheet="tasks" title="مهام الأسبوع" onOpen={onOpen}>
      <p className="hm-lead">
        <b>
          <CountUp value={tasks.done} />
        </b>
        <span>من {tasks.planned} مهمة</span>
      </p>
      <TaskBars
        days={tasks.days}
        words={tasks.days.map(({ day }) => dayWords(day, today))}
        onOpen={(index) => onOpen("tasks", tasks.days[index].day)}
      />
      <p className="hm-legend">
        <span>
          <i className="hm-done" />
          أنجزتها
        </span>
        <span>
          <i className="hm-planned" />
          في خطتك
        </span>
      </p>
    </Card>
  )
}

function BooksCard({
  books,
  onOpen,
}: {
  books: StudentHome["books"]
  onOpen: Open
}) {
  return (
    <Card sheet="books" title="أين وصلت في كتبك" onOpen={onOpen}>
      <div className="hm-rings">
        {books
          .slice(0, 3)
          .map(({ book_id, subject, kind, page_count, place }, index) => (
            <button
              key={book_id}
              type="button"
              data-ring={book_id}
              aria-haspopup="dialog"
              onClick={() => onOpen("books", book_id)}
              style={subjectStyle(subject) as React.CSSProperties}
            >
              <Ring share={place?.share ?? 0} index={index}>
                {place?.printed_page_number ?? place?.page}
              </Ring>
              <span className="hm-name">
                <b>{subject}</b>
                <small>{BOOK_KIND[kind]}</small>
                <small>من {page_count} صفحة</small>
              </span>
            </button>
          ))}
      </div>
    </Card>
  )
}

function ExamsCard({
  exams,
  onOpen,
}: {
  exams: StudentHome["exams"]
  onOpen: Open
}) {
  return (
    <Card sheet="exams" title="امتحاناتك" onOpen={onOpen}>
      <ul className="hm-exams">
        {exams.slice(0, 3).map((exam) => (
          <li
            key={exam.attempt_id}
            style={subjectStyle(exam.subject) as React.CSSProperties}
          >
            <span>
              <b>{examTitle(exam)}</b>
              <span>
                {exam.score} من {exam.total_marks}
              </span>
            </span>
            <Marks score={exam.score} total={exam.total_marks} />
          </li>
        ))}
      </ul>
    </Card>
  )
}
