import { Link } from "@tanstack/react-router"

import { Mark } from "@/components/plan/parts"
import type { SubjectRecord } from "@/lib/api"
import { shortDate } from "@/lib/dates"
import { subjectStyle } from "@/lib/library"

/** The rest are in «امتحاناتي». */
const SHOWN = 3

/** The last marks, each as it was given. */
export function ExamResults({ subjects }: { subjects: SubjectRecord[] }) {
  const exams = subjects
    .flatMap(({ subject, exams }) => exams.map((one) => ({ subject, ...one })))
    .sort((a, b) => b.submitted_at.localeCompare(a.submitted_at))
  return (
    <section aria-labelledby="results" className="app-part pl-late">
      <h2 id="results" className="app-strong">
        نتائج امتحاناتك
      </h2>
      {exams.length === 0 ? (
        <p className="app-soft">كل امتحان تسلّمه تبقى نتيجته هنا.</p>
      ) : (
        <ul className="mt-1">
          {exams.slice(0, SHOWN).map((one) => (
            <li
              key={one.attempt_id}
              style={subjectStyle(one.subject) as React.CSSProperties}
            >
              <Link
                to="/result/$attemptId"
                params={{ attemptId: one.attempt_id }}
                data-result={one.attempt_id}
                className="pl-line"
              >
                <Mark done="full" />
                <span className="pl-words grid">
                  <span>{one.subject}</span>
                  <span>
                    {one.title}، {shortDate(new Date(one.submitted_at))}
                  </span>
                </span>
                <span className="pl-end app-strong">
                  {one.score} من {one.total_marks}
                </span>
              </Link>
            </li>
          ))}
        </ul>
      )}
    </section>
  )
}
