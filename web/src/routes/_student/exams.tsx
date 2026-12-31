import { useSuspenseQuery } from "@tanstack/react-query"
import { createFileRoute, Link } from "@tanstack/react-router"
import { useState } from "react"

import { AppSheet, Lead, TitleRow } from "@/components/app/frame"
import { Icon } from "@/components/app/icon"
import { Sign } from "@/components/exam/icon"
import { useTell } from "@/components/exam/not-ready"
import { ExamError } from "@/components/exam/refused"
import {
  clockAt,
  dayOf,
  minutes,
  questions,
  timeWords,
  typeOf,
} from "@/components/exam/words"
import "@/styles/exams.css"
import type { Exam } from "@/lib/api"
import { examsQuery } from "@/lib/exam"
import { subjectStyle } from "@/lib/library"
import { usePageTitle } from "@/lib/use-page-title"
import { cn } from "@/lib/utils"

/** «امتحاناتي» (D135): the exams there are, and what the student did in each. */
export const Route = createFileRoute("/_student/exams")({
  loader: ({ context: { queryClient } }) => queryClient.fetchQuery(examsQuery),
  errorComponent: ExamError,
  component: ExamsPage,
})

const NEW_KINDS = [
  "امتحان الدرس",
  "امتحان الوحدة",
  "امتحان مخصّص",
  "محاكاة وزارية كاملة",
]
const running = ({ attempt }: Exam) => attempt?.state === "in_progress"
const submitted = ({ attempt }: Exam) => attempt?.state === "submitted"
const later = (a: Exam, b: Exam) =>
  Date.parse(b.attempt?.submitted_at ?? "") -
  Date.parse(a.attempt?.submitted_at ?? "")

function ExamsPage() {
  const { data: exams } = useSuspenseQuery({
    ...examsQuery,
    // The time left is the server's word, read again while one runs.
    refetchInterval: ({ state }) =>
      state.data?.some(running) ? 30_000 : false,
  })
  const { tell, line } = useTell()
  const [subject, setSubject] = useState("")
  usePageTitle("امتحاناتي")

  const open = [
    ...exams.filter(running),
    ...exams.filter(({ attempt }) => !attempt),
  ]
  const done = exams.filter(submitted).sort(later)
  const subjects = [...new Set(done.map((one) => one.subject))]
  const [last] = done
  const justNow = last && dayOf(last.attempt?.submitted_at ?? "") === "اليوم"
  // What the panel is about: the one under way, today's result, the next one.
  const first = open.find(running) ?? (justNow ? last : (open[0] ?? last))

  return (
    <>
      <TitleRow
        back={
          <Link
            to="/progress"
            aria-label="ارجع إلى تقدّمي"
            className="app-square"
          >
            <Icon name="back" size={24} />
          </Link>
        }
      >
        امتحاناتي
      </TitleRow>
      <AppSheet className="xm-page">
        <section aria-label="التالي" className="app-panel">
          <div className="xm-first">
            {first ? (
              <First exam={first} only={done.length === 0} />
            ) : (
              <p>لا توجد امتحانات لصفّك بعد.</p>
            )}
          </div>
          <div className="app-part xm-last">
            <h2 className="app-strong">جهّز امتحانًا جديدًا</h2>
            {NEW_KINDS.map((kind) => (
              <button
                key={kind}
                type="button"
                className="app-act"
                onClick={() => tell("تجهيز امتحان جديد غير جاهز بعد.")}
              >
                <Sign name="exam" />
                {kind}
                <Icon name="next" className="xm-end" />
              </button>
            ))}
          </div>
        </section>
        <div className="app-canvas">
          {open.length > 0 && (
            <section aria-labelledby="open">
              <h2 id="open" className="xm-t20">
                مفتوحة لك
              </h2>
              <ul className="xm-blocks">
                {open.map((exam) => (
                  <li key={exam.id}>
                    <Block exam={exam} current={exam === first} />
                  </li>
                ))}
              </ul>
            </section>
          )}
          <section
            aria-labelledby="done"
            className={cn(open.length > 0 && "app-part")}
          >
            <div className="xm-head">
              <h2 id="done" className="xm-t20">
                سلّمتها
              </h2>
              {done.length > 0 && (
                <label className="xm-select">
                  <span className="sr-only">المادة</span>
                  <select
                    value={subject}
                    data-set={!!subject}
                    onChange={(event) => setSubject(event.target.value)}
                  >
                    <option value="">كل المواد</option>
                    {subjects.map((name) => (
                      <option key={name}>{name}</option>
                    ))}
                  </select>
                  <Icon name="down" />
                </label>
              )}
            </div>
            {done.length === 0 ? (
              <p className="app-soft">كل امتحان تسلّمه تبقى نتيجته هنا.</p>
            ) : (
              <>
                <div aria-hidden="true" className="xm-row xm-row-head">
                  <span>الامتحان</span>
                  <span className="xm-type">النوع</span>
                  <span>التاريخ</span>
                  <span>العلامة</span>
                </div>
                <ul>
                  {done
                    .filter((one) => !subject || one.subject === subject)
                    .map((exam) => (
                      <li key={exam.id}>
                        <Done exam={exam} />
                      </li>
                    ))}
                </ul>
              </>
            )}
          </section>
        </div>
      </AppSheet>
      {line}
    </>
  )
}

const colour = (subject: string) => subjectStyle(subject)["--subject-edge"]

/** The one thing to do now, with the page's blue key. */
function First({ exam, only }: { exam: Exam; only: boolean }) {
  const { attempt, subject, title } = exam
  const main = "app-key app-key-main"
  const type = `${subject}، ${typeOf(exam)}`
  if (attempt?.running) {
    const { running } = attempt
    return (
      <>
        <Lead
          state="امتحان جارٍ، والوقت محسوب"
          title={title}
          about={
            running.stopped_by_fault
              ? timeWords(running.remaining_ms)
              : `${timeWords(running.remaining_ms)}، ينتهي عند ${clockAt(running.ends_at)}`
          }
          more={`أجبت عن ${running.answered} من ${exam.question_count}`}
        />
        {running.other_device ? (
          <Link
            to="/exams/$examId"
            params={{ examId: exam.id }}
            className={main}
          >
            أكمل الامتحان
          </Link>
        ) : (
          <Link
            to="/exam/$attemptId"
            params={{ attemptId: attempt.id }}
            className={main}
          >
            أكمل الامتحان
          </Link>
        )}
      </>
    )
  }
  if (attempt)
    return (
      <>
        <Lead
          state="آخر امتحان سلّمته"
          title={`${attempt.score} من ${exam.total_marks}`}
          about={type}
          colour={colour(subject)}
          more={`${dayOf(attempt.submitted_at ?? "")}، وعلامتك لا تتغيّر بالمراجعة`}
        />
        <Link
          to="/result/$attemptId"
          params={{ attemptId: attempt.id }}
          className={main}
        >
          راجع النتيجة
        </Link>
      </>
    )
  return (
    <>
      <Lead
        state={only ? "أول امتحان لك" : "مفتوح لك الآن"}
        title={title}
        about={type}
        colour={colour(subject)}
        more={`${questions(exam.question_count)}، ${minutes(exam.duration_minutes)}`}
      />
      <Link to="/exams/$examId" params={{ examId: exam.id }} className={main}>
        افتح الامتحان
      </Link>
    </>
  )
}

/** One that can be opened is a block of its subject's colour. */
function Block({ exam, current }: { exam: Exam; current: boolean }) {
  const now = exam.attempt?.running
  return (
    <Link
      to="/exams/$examId"
      params={{ examId: exam.id }}
      data-exam={exam.id}
      style={subjectStyle(exam.subject) as object}
      className={cn("xm-block", current && "xm-block-now")}
    >
      <b className="xm-t20">{exam.title}</b>
      <span>
        {exam.subject}، {typeOf(exam)}
      </span>
      <span className="xm-block-end">
        {now
          ? `جارٍ الآن، ${timeWords(now.remaining_ms)}`
          : `${questions(exam.question_count)}، ${minutes(exam.duration_minutes)}`}
      </span>
    </Link>
  )
}

function Done({ exam }: { exam: Exam }) {
  const { attempt } = exam
  if (!attempt) return null
  return (
    <Link
      to="/result/$attemptId"
      params={{ attemptId: attempt.id }}
      data-exam={exam.id}
      style={subjectStyle(exam.subject) as object}
      className="xm-row"
    >
      <span className="xm-row-name">
        <i aria-hidden="true" className="xm-disc" />
        <span className="grid min-w-0">
          <b className="app-strong">{exam.title}</b>
          <span className="app-t14 app-soft">{exam.subject}</span>
        </span>
      </span>
      <span className="xm-type">{typeOf(exam)}</span>
      <span>{dayOf(attempt.submitted_at ?? "")}</span>
      <span className="app-strong whitespace-nowrap">
        {attempt.score} من&nbsp;{exam.total_marks}
      </span>
      <Icon name="next" className="app-soft" />
    </Link>
  )
}
