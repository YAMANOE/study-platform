import { Link } from "@tanstack/react-router"
import { useState } from "react"

import { ExamText } from "@/components/exam/question"
import { Mark } from "@/components/plan/parts"
import type { IdeaRecord, SubjectRecord } from "@/lib/api"
import { addDays, dayKey, shortDate, weekRange, weekStart } from "@/lib/dates"
import { spoken, subjectStyle } from "@/lib/library"
import { ideasText, shortTally } from "@/lib/progress"

const WEEKS = 5
/** The tallest bar, and the most that one idea adds to it. */
const TALLEST = 120
const TALLEST_IDEA = 16

type Met = {
  subject: SubjectRecord
  idea: IdeaRecord
  /** The week of the first right answer, if there is one. */
  solved?: string
}

const weekOf = (iso: string) => dayKey(weekStart(new Date(iso)))

/**
 * Ideas solved alone, week after week. An idea counts once, from its first
 * right answer, so the total only grows and is never a reproach.
 */
export function Weeks({ subjects }: { subjects: SubjectRecord[] }) {
  const thisWeek = weekStart(new Date())
  const [open, setOpen] = useState(dayKey(thisWeek))
  const met: Met[] = subjects.flatMap((subject) =>
    subject.ideas.map((idea) => {
      const first = idea.tries.find(({ outcome }) => outcome === "correct")
      return { subject, idea, solved: first && weekOf(first.submitted_at) }
    }),
  )
  const weeks = Array.from({ length: WEEKS }, (_, index) => {
    const start = addDays(thisWeek, (index - WEEKS + 1) * 7)
    const key = dayKey(start)
    return {
      start,
      key,
      fresh: met.filter(({ solved }) => solved === key).length,
      before: met.filter(({ solved }) => solved && solved < key).length,
    }
  })
  const most = Math.max(...weeks.map(({ fresh, before }) => fresh + before), 1)
  const unit = Math.min(TALLEST / most, TALLEST_IDEA)
  const shown = weeks.find(({ key }) => key === open) ?? weeks[WEEKS - 1]
  const tried = met.filter(
    ({ idea, solved }) =>
      solved !== shown.key &&
      idea.tries.some(({ submitted_at }) => weekOf(submitted_at) === shown.key),
  )
  const solved = met.filter((one) => one.solved === shown.key)

  return (
    <section aria-labelledby="alone" className="app-part">
      <h2 id="alone" className="pl-t20">
        أفكار حلّيتها وحدك
      </h2>
      <p className="app-soft">كل عمود أسبوع. اضغطه لترى أفكاره.</p>
      <fieldset
        aria-label="أفكار حلّيتها وحدك، أسبوعًا بعد أسبوع"
        className="pl-bars"
      >
        {weeks.map(({ start, key, fresh, before }) => (
          <button
            key={key}
            type="button"
            data-week={key}
            aria-pressed={key === shown.key}
            aria-label={`أسبوع ${shortDate(start)}: ${ideasText(fresh + before)}، منها ${ideasText(fresh)} جديدة`}
            onClick={() => setOpen(key)}
            className="pl-bar"
          >
            <b>{fresh + before}</b>
            {fresh > 0 && (
              <i className="pl-new" style={{ height: fresh * unit }} />
            )}
            {before > 0 && (
              <i className="pl-before" style={{ height: before * unit }} />
            )}
            <span>{shortDate(start)}</span>
          </button>
        ))}
      </fieldset>
      <p aria-hidden="true" className="pl-legend">
        <span>
          <i className="pl-new" />
          جديدة في أسبوعها
        </span>
        <span>
          <i className="pl-before" />
          من قبل
        </span>
      </p>
      <div aria-live="polite" className="mt-6">
        <h3 className="app-strong">{weekRange(shown.start)}</h3>
        {solved.length + tried.length === 0 ? (
          <p data-empty-week className="app-soft">
            لا إجابات في هذا الأسبوع.
          </p>
        ) : (
          <div className="pl-columns">
            <Ideas name="جديدة، حلّيتها وحدك" met={solved} week={shown.key} />
            <Ideas name="جرّبتها أيضًا" met={tried} week={shown.key} />
          </div>
        )}
      </div>
    </section>
  )
}

function Ideas({
  name,
  met,
  week,
}: {
  name: string
  met: Met[]
  week: string
}) {
  if (met.length === 0) return null
  return (
    <div>
      <p className="app-t14 app-soft">{name}</p>
      <ul>
        {met.map(({ subject: { subject, grade }, idea, solved }) => {
          const tries = idea.tries.filter(
            ({ submitted_at }) => weekOf(submitted_at) === week,
          )
          const right = tries.filter(({ outcome }) => outcome === "correct")
          return (
            <li
              key={`${grade} ${subject} ${idea.idea}`}
              data-idea
              style={subjectStyle(subject) as React.CSSProperties}
            >
              <Link
                to="/progress/$grade/$title"
                params={{ grade: String(grade), title: subject }}
                aria-label={`${spoken(idea.idea)}، ${subject}`}
                className="pl-line"
              >
                <Mark done={solved && solved <= week ? "tick" : undefined} />
                <div className="pl-words">
                  <ExamText text={idea.idea} />
                  <div>{subject}</div>
                </div>
                <span className="pl-end app-t14 app-soft">
                  {shortTally({
                    correct: right.length,
                    wrong: tries.length - right.length,
                  })}
                </span>
              </Link>
            </li>
          )
        })}
      </ul>
    </div>
  )
}
