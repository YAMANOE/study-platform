import { Link } from "@tanstack/react-router"
import { useState } from "react"

import { Card } from "@/components/app/page"
import { useSmall } from "@/components/app/small"
import { ExamText } from "@/components/exam/question"
import { Mark } from "@/components/plan/parts"
import type { IdeaRecord, SubjectRecord } from "@/lib/api"
import { addDays, dayKey, shortDate, weekRange, weekStart } from "@/lib/dates"
import { spoken, subjectStyle } from "@/lib/library"
import { ideasText, shortTally } from "@/lib/progress"

const WEEKS = 5
/** One idea alone is no tall column: a chart has room for at least so many. */
const ROOM = 8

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
export function Weeks({
  subjects,
  beside,
}: {
  subjects: SubjectRecord[]
  /** What stands beside the chart, and on a phone after its ideas. */
  beside: React.ReactNode
}) {
  const small = useSmall()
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
  const most = Math.max(
    ...weeks.map(({ fresh, before }) => fresh + before),
    ROOM,
  )
  const high = (count: number) => ({ height: `${(count / most) * 100}%` })
  const shown = weeks.find(({ key }) => key === open) ?? weeks[WEEKS - 1]
  const tried = met.filter(
    ({ idea, solved }) =>
      solved !== shown.key &&
      idea.tries.some(({ submitted_at }) => weekOf(submitted_at) === shown.key),
  )
  const solved = met.filter((one) => one.solved === shown.key)

  const chart = (
    <Card aria-labelledby="alone">
      <h2 id="alone">أفكار حلّيتها وحدك</h2>
      <p className="app-soft">كل عمود أسبوع. اضغطه لترى أفكاره.</p>
      <p aria-hidden="true" className="hm-legend">
        <span>
          <i className="hm-right" />
          جديدة في أسبوعها
        </span>
        <span>
          <i className="hm-helped" />
          من قبل
        </span>
      </p>
      {/* Time runs from left to right, as on the charts of «لوحتي». */}
      <fieldset
        aria-label="أفكار حلّيتها وحدك، أسبوعًا بعد أسبوع"
        className="hm-stretches pl-weeks-chart"
      >
        {weeks.map(({ start, key, fresh, before }) => (
          <button
            key={key}
            type="button"
            data-week={key}
            aria-pressed={key === shown.key}
            aria-label={`أسبوع ${shortDate(start)}: ${ideasText(fresh + before)}، منها ${ideasText(fresh)} جديدة`}
            onClick={() => setOpen(key)}
          >
            <span>
              <b>{fresh + before}</b>
              {fresh > 0 && <i className="hm-right" style={high(fresh)} />}
              {before > 0 && <i className="hm-helped" style={high(before)} />}
            </span>
            <em>{shortDate(start)}</em>
          </button>
        ))}
      </fieldset>
    </Card>
  )
  const ideas = (
    <Card aria-live="polite">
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
    </Card>
  )
  if (small)
    return (
      <>
        {chart}
        {ideas}
        {beside}
      </>
    )
  return (
    <>
      <div className="pg-two">
        {chart}
        {beside}
      </div>
      {ideas}
    </>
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
