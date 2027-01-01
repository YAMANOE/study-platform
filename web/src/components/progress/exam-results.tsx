import { Link } from "@tanstack/react-router"

import { Card } from "@/components/app/page"
import { Marks } from "@/components/home/charts"
import type { SubjectRecord } from "@/lib/api"
import { shortDate } from "@/lib/dates"
import { subjectStyle } from "@/lib/library"

/** The rest are in «امتحاناتي». */
const SHOWN = 3

/** The last marks, each as it was given, a piece for each mark. */
export function ExamResults({ subjects }: { subjects: SubjectRecord[] }) {
  const exams = subjects
    .flatMap(({ subject, exams }) => exams.map((one) => ({ subject, ...one })))
    .sort((a, b) => b.submitted_at.localeCompare(a.submitted_at))
  return (
    <Card aria-labelledby="results">
      <h2 id="results">نتائج امتحاناتك</h2>
      {exams.length === 0 ? (
        <p className="app-soft mt-2">كل امتحان تسلّمه تبقى نتيجته هنا.</p>
      ) : (
        <ul className="pl-results">
          {exams.slice(0, SHOWN).map((one) => (
            <li
              key={one.attempt_id}
              style={subjectStyle(one.subject) as React.CSSProperties}
            >
              <Link
                to="/result/$attemptId"
                params={{ attemptId: one.attempt_id }}
                data-result={one.attempt_id}
              >
                <span className="pl-result-head">
                  <b>{one.subject}</b>
                  <b>
                    {one.score} من {one.total_marks}
                  </b>
                </span>
                <small>
                  {one.title}، {shortDate(new Date(one.submitted_at))}
                </small>
                <Marks score={one.score} total={one.total_marks} pieces={20} />
              </Link>
            </li>
          ))}
        </ul>
      )}
    </Card>
  )
}
