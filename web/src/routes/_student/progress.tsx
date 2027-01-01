import { useQuery, useSuspenseQuery } from "@tanstack/react-query"
import { createFileRoute, Link } from "@tanstack/react-router"

import { Icon } from "@/components/app/icon"
import { Card, Page, PageTop } from "@/components/app/page"
import { HelpClosed } from "@/components/exam/help-closed"
import { NotReady, Plus } from "@/components/plan/parts"
import { placesIn, StoppedTop } from "@/components/plan/stopped"
import { ExamResults } from "@/components/progress/exam-results"
import { ProgressRefused } from "@/components/progress/refused"
import { Weeks } from "@/components/progress/weeks"
import type { SubjectRecord } from "@/lib/api"
import { booksQuery, subjectStyle, subjectsOf } from "@/lib/library"
import { examIn } from "@/lib/notices"
import { lockOf } from "@/lib/plan"
import { placesQuery } from "@/lib/practice"
import {
  aloneIn,
  answered,
  examsText,
  ideasText,
  mistakesQuery,
  mistakesText,
  recordQuery,
} from "@/lib/progress"
import { meQuery } from "@/lib/student"
import { usePageTitle } from "@/lib/use-page-title"

/**
 * «تقدّمي»: what the student answered right and wrong, from exams they handed
 * in. Counts and marks only: no share of readiness and no guess (D142).
 */
export const Route = createFileRoute("/_student/progress")({
  loader: ({ context: { queryClient } }) =>
    Promise.all([
      queryClient.fetchQuery(recordQuery),
      queryClient.ensureQueryData(booksQuery),
      queryClient.fetchQuery(placesQuery),
      // Locked for some, which is no reason to keep the record back.
      queryClient.prefetchQuery(mistakesQuery({ state: "active" })),
    ]),
  errorComponent: ({ error }) => (
    <ProgressRefused error={error} title="تقدّمي" />
  ),
  component: ProgressPage,
})

function ProgressPage() {
  const { data: subjects } = useSuspenseQuery(recordQuery)
  const { data: places } = useSuspenseQuery(placesQuery)
  const { data: books } = useSuspenseQuery(booksQuery)
  const [stopped] = placesIn(places, books)
  usePageTitle("تقدّمي")
  const exams = subjects.reduce((sum, one) => sum + one.exams.length, 0)
  return (
    <Page>
      {stopped ? (
        <StoppedTop {...stopped} title="تقدّمي" />
      ) : subjects.length > 0 ? (
        <PageTop
          title="تقدّمي"
          lead="اختر مادة"
          facts={["افتح أي درس تريده.", "نحفظ مكانك عندما تتوقف."]}
        >
          <Link to="/subjects" className="app-key app-key-main">
            افتح موادي
          </Link>
        </PageTop>
      ) : (
        <PageTop
          title="تقدّمي"
          lead="أول امتحان"
          facts={["سجلّك يبدأ من هنا", "كل ما تجيب عنه فيه يظهر هنا."]}
        >
          <Link to="/subjects" className="app-key app-key-main">
            اختر مادة وابدأ
          </Link>
        </PageTop>
      )}
      <nav aria-label="أقسام تقدّمي" className="pl-entries">
        <Link to="/exams" className="app-act">
          <Icon name="exam" size={20} />
          <span>امتحاناتي</span>
          {exams > 0 ? (
            <span className="app-soft">{examsText(exams)}</span>
          ) : (
            <Icon name="next" />
          )}
        </Link>
        <Notebook />
        <NotReady icon="ready">جاهزيتي للامتحان</NotReady>
      </nav>
      {subjects.length > 0 ? (
        <Has subjects={subjects} />
      ) : (
        <>
          <Nothing />
          <ExamResults subjects={subjects} />
        </>
      )}
    </Page>
  )
}

/** The way to «دفتر أخطائي», which begins with Plus (D251). */
function Notebook() {
  const { data, error } = useQuery(mistakesQuery({ state: "active" }))
  const exam = examIn(error)
  if (exam) return <HelpClosed exam={exam} />
  return (
    <Link
      to="/progress/mistakes"
      data-notebook={lockOf(error) ? "locked" : "open"}
      className="app-act"
    >
      <Icon name="notebook" size={20} />
      <span>دفتر أخطائي</span>
      {data ? (
        data.active > 0 ? (
          <span className="app-soft">{mistakesText(data.active)}</span>
        ) : (
          <Icon name="next" />
        )
      ) : (
        <Plus />
      )}
    </Link>
  )
}

function Has({ subjects }: { subjects: SubjectRecord[] }) {
  const { data: books } = useSuspenseQuery(booksQuery)
  const { data: me } = useQuery(meQuery)
  // All of the student's subjects, and those of another grade with a record.
  const own = me ? subjectsOf(books, me.grade) : []
  const rows = [
    ...own.map(({ title, grade }) => ({
      title,
      grade,
      record: subjects.find(
        (one) => one.subject === title && one.grade === grade,
      ),
    })),
    ...subjects
      .filter(
        (one) =>
          !own.some(
            ({ title, grade }) => title === one.subject && grade === one.grade,
          ),
      )
      .map((record) => ({
        title: record.subject,
        grade: record.grade,
        record,
      })),
  ]
  return (
    <>
      <Card aria-labelledby="subjects">
        <h2 id="subjects">موادك</h2>
        {/* «لوحتي» counts every first answer, and this page does not. */}
        <p data-counts className="app-soft">
          صح وخطأ من الامتحانات التي سلّمتها وحدها.
        </p>
        <div aria-hidden="true" className="pl-row pl-row-head">
          <span>المادة</span>
          <span>إجابات صحيحة</span>
          <span>إجابات خاطئة</span>
          <span>حلّيتها وحدك</span>
        </div>
        <ul>
          {rows.map(({ title, grade, record }) => (
            <li
              key={`${grade} ${title}`}
              style={subjectStyle(title) as React.CSSProperties}
            >
              <Link
                to="/progress/$grade/$title"
                params={{ grade: String(grade), title }}
                data-subject={title}
                className="pl-row"
              >
                <span className="pl-row-name">
                  <i aria-hidden="true" className="pl-dot" />
                  {title}
                </span>
                {record && answered(record) ? (
                  <>
                    <span>
                      <span className="sr-only">إجابات صحيحة: </span>
                      {record.correct}
                    </span>
                    <span>
                      <span className="sr-only">إجابات خاطئة: </span>
                      {record.wrong}
                    </span>
                    <span>
                      <span className="sr-only">حلّيتها وحدك: </span>
                      {aloneIn(record.ideas)
                        ? ideasText(aloneIn(record.ideas))
                        : "لا يوجد"}
                    </span>
                  </>
                ) : (
                  <span className="pl-row-none app-soft">
                    لا إجابات مسجّلة بعد
                  </span>
                )}
                <Icon name="next" className="app-soft" />
              </Link>
            </li>
          ))}
        </ul>
      </Card>
      {subjects.some(({ ideas }) => ideas.length > 0) ? (
        <Weeks
          subjects={subjects}
          beside={<ExamResults subjects={subjects} />}
        />
      ) : (
        <ExamResults subjects={subjects} />
      )}
    </>
  )
}

const FIRST = [
  ["ما أجبت عنه في كل مادة", "صح وخطأ، من الامتحانات التي تسلّمها."],
  ["ما تحلّه وحدك", "يظهر من أول امتحان تسلّمه."],
  ["أين فتحت تلميحًا أو حلًّا", "تجده عند كل درس، ولا يُحسب ضعفًا."],
]

function Nothing() {
  return (
    <Card data-nothing-yet aria-labelledby="first">
      <h2 id="first">ثلاثة أشياء تراها هنا لكل مادة</h2>
      <ul className="pl-first">
        {FIRST.map(([name, words]) => (
          <li key={name}>
            <h3 className="app-strong">{name}</h3>
            <p className="app-soft">{words}</p>
          </li>
        ))}
      </ul>
      <p className="app-soft">
        كل واحد منها منفصل عن الآخر، ولا نجمعها في رقم.
      </p>
    </Card>
  )
}
