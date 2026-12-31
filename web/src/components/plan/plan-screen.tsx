import { useSuspenseQuery } from "@tanstack/react-query"
import { Link } from "@tanstack/react-router"
import { useId } from "react"

import { AppSheet } from "@/components/app/frame"
import { Icon } from "@/components/app/icon"
import { useSmall } from "@/components/app/small"
import { Title } from "@/components/plan/parts"
import {
  placesIn,
  StartLead,
  StoppedLead,
  StoppedToo,
} from "@/components/plan/stopped"
import { RecoveryReminder } from "@/components/recovery"
import {
  addDays,
  DAYS,
  dayKey,
  longDay,
  monthName,
  weekRange,
  weekStart,
} from "@/lib/dates"
import { booksQuery } from "@/lib/library"
import { placesQuery } from "@/lib/practice"
import { usePageTitle } from "@/lib/use-page-title"
import { cn } from "@/lib/utils"

/**
 * «خطتي», a day or a week of it. Nothing makes a plan yet (D143 to D145), so it
 * shows what is known: the days, where the student stopped, and that no plan is
 * there. Studying never waits for one (D121).
 */
export function PlanScreen({ day, week }: { day: Date; week?: boolean }) {
  const { data: places } = useSuspenseQuery(placesQuery)
  const { data: books } = useSuspenseQuery(booksQuery)
  const small = useSmall()
  const [first, second] = placesIn(places, books)
  const today = new Date()
  const start = weekStart(day)
  usePageTitle(week ? "خطتي، الأسبوع" : "خطتي")
  return (
    <>
      <Title
        beside={
          week ? (
            small ? (
              <p className="pl-date">{weekRange(start, false)}</p>
            ) : (
              <Weeks start={start} />
            )
          ) : (
            <p className="pl-date">
              {dayKey(day) === dayKey(today)
                ? longDay(day)
                : `${day.getDate()} ${monthName(day)}`}
            </p>
          )
        }
        tool={
          <nav aria-label="العرض" className="pl-two">
            <Link
              to="/"
              search={{}}
              activeOptions={{ exact: true, includeSearch: false }}
            >
              يوم
            </Link>
            <Link to="/week" activeOptions={{ includeSearch: false }}>
              أسبوع
            </Link>
          </nav>
        }
      >
        {week
          ? small
            ? "الأسبوع"
            : `${monthName(addDays(start, 3))} ${addDays(start, 3).getFullYear()}`
          : dayKey(day) === dayKey(today)
            ? "اليوم"
            : DAYS[day.getDay()]}
      </Title>
      <AppSheet>
        <section aria-label="التالي" className="app-panel">
          {first ? (
            <>
              <StoppedLead {...first} />
              <Link
                to="/left/$bookId"
                params={{ bookId: first.book.id }}
                className="pl-go"
              >
                تفاصيل ما تركته
              </Link>
            </>
          ) : (
            <StartLead />
          )}
          {second && <StoppedToo {...second} />}
        </section>
        <section
          aria-label={week ? "أيام الأسبوع" : "خطة اليوم"}
          className="app-canvas"
        >
          {week && small && <Weeks start={start} />}
          <Strip start={start} day={week ? undefined : day} today={today} />
          <NoPlan open={!!first} />
          <RecoveryReminder />
        </section>
      </AppSheet>
    </>
  )
}

/** Seven equal days. A day pressed is the day on the screen. */
function Strip({
  start,
  day,
  today,
}: {
  start: Date
  day?: Date
  today: Date
}) {
  return (
    <nav aria-label="أيام الأسبوع" className="pl-strip">
      {DAYS.map((name, index) => {
        const at = addDays(start, index)
        const now = dayKey(at) === dayKey(today)
        return (
          <Link
            key={name}
            to="/"
            search={now ? {} : { day: dayKey(at) }}
            data-day={dayKey(at)}
            aria-current={
              day && dayKey(at) === dayKey(day) ? "date" : undefined
            }
            aria-label={`${longDay(at)}${now ? "، اليوم" : ""}`}
            className={cn("pl-day", now && "pl-today")}
          >
            <span>{name}</span>
            <b>{at.getDate()}</b>
          </Link>
        )
      })}
    </nav>
  )
}

function Weeks({ start }: { start: Date }) {
  const to = (days: number) => ({
    to: "/week" as const,
    search: { from: dayKey(addDays(start, days)) },
  })
  return (
    <nav aria-label="التنقّل بين الأسابيع" className="pl-weeks">
      <Link {...to(-7)} aria-label="الأسبوع السابق" className="app-square">
        <Icon name="previous" size={24} />
      </Link>
      <Link to="/week" search={{}} className="pl-this-week">
        اليوم
      </Link>
      <Link {...to(7)} aria-label="الأسبوع التالي" className="app-square">
        <Icon name="next" size={24} />
      </Link>
    </nav>
  )
}

function NoPlan({ open }: { open: boolean }) {
  const id = useId()
  return (
    <div data-no-plan className="pl-none">
      <h2 className="pl-t20">لا خطة بعد، وكتبك مفتوحة.</h2>
      <p>ادرس وتدرّب كما تريد. الخطة ترتّب وقتك فقط.</p>
      <div className="pl-pair">
        {["أنشئ خطتي", "أضف مهمة بيدك"].map((name) => (
          <button
            key={name}
            type="button"
            aria-disabled="true"
            aria-describedby={id}
            className="app-key"
          >
            {name}
          </button>
        ))}
      </div>
      <p id={id} data-not-ready className="app-t14 app-soft">
        إعداد الخطة وإضافة المهام غير جاهزين بعد.
      </p>
      {/* Without a place, the blue key already leads there. */}
      {open && (
        <Link to="/subjects" className="pl-go">
          افتح موادي
        </Link>
      )}
    </div>
  )
}
