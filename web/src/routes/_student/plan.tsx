import { useQuery, useSuspenseQuery } from "@tanstack/react-query"
import { createFileRoute, Link } from "@tanstack/react-router"

import { Arrow } from "@/components/book/arrow"
import { Button } from "@/components/ui/button"
import type { Allowance, Feature, MyPlan } from "@/lib/api"
import { booksQuery } from "@/lib/library"
import { myPlanQuery, plansQuery } from "@/lib/plan"
import { meQuery } from "@/lib/student"
import { usePageTitle } from "@/lib/use-page-title"
import { dayAndTime } from "@/lib/utils"

/** «باقتي»: what the student has, what it opens, and the plans there are. */
export const Route = createFileRoute("/_student/plan")({
  loader: ({ context: { queryClient } }) =>
    Promise.all([
      // Asked for at every visit: a plan can begin or end meanwhile.
      queryClient.fetchQuery(myPlanQuery),
      queryClient.ensureQueryData(plansQuery),
      queryClient.ensureQueryData(booksQuery),
    ]),
  component: PlanPage,
})

function PlanPage() {
  const { data: mine } = useSuspenseQuery(myPlanQuery)
  const { data: books } = useSuspenseQuery(booksQuery)
  const { data: me } = useQuery(meQuery)
  usePageTitle("باقتي")
  const trial = books.some(
    ({ grade, trial_lesson }) => trial_lesson && grade === me?.grade,
  )
  const open = mine.features.filter((one) => one.open)
  return (
    <div className="flex w-full max-w-160 flex-col gap-5 lg:mx-auto">
      <div className="flex flex-col gap-3">
        <h1 className="text-title">باقتي</h1>
        <Period mine={mine} trial={trial} />
        <Consent consented={mine.consented} />
      </div>
      <Allowances mine={mine} />
      {open.length > 0 && (
        <section aria-labelledby="open" className="flex flex-col gap-2">
          <h2 id="open" className="text-section">
            ما تفتحه باقتك
          </h2>
          {bySection(open).map(([section, features]) => (
            <Features key={section} name={section} features={features} />
          ))}
        </section>
      )}
      <Plans current={mine.current?.plan} />
    </div>
  )
}

function Period({
  mine: { current, next, consented },
  trial,
}: {
  mine: MyPlan
  /** Whether a subject of the student's grade has its trial lesson. */
  trial: boolean
}) {
  return (
    <div
      data-plan={current?.plan ?? "none"}
      className="rounded-current-task bg-brand-tint p-4"
    >
      {current ? (
        <>
          <p className="text-title">
            <bdi>{current.title}</bdi>
          </p>
          <p className="text-body">
            من {dayAndTime(current.starts_at)} حتى {dayAndTime(current.ends_at)}
            .
          </p>
          {!consented && (
            <p className="text-body">
              باقتك سارية، ولا تفتح شيئًا قبل الموافقة.
            </p>
          )}
        </>
      ) : (
        <>
          <p className="text-section">لا توجد لك باقة سارية الآن.</p>
          {trial && (
            <>
              <p className="text-body">
                الدرس التجريبي مفتوح لك. تجده في فهرس الدروس.
              </p>
              <Button asChild variant="quiet">
                <Link to="/subjects">افتح موادي</Link>
              </Button>
            </>
          )}
        </>
      )}
      {next && (
        <p className="text-body">
          الباقة التالية <bdi>{next.title}</bdi>، تبدأ{" "}
          {dayAndTime(next.starts_at)}.
        </p>
      )}
    </div>
  )
}

function Consent({ consented }: { consented: boolean }) {
  if (consented)
    return (
      <Button asChild variant="quiet">
        <Link to="/plan/consent">الموافقة على حسابك</Link>
      </Button>
    )
  return (
    <div className="flex flex-col gap-3 rounded-task bg-warning-tint p-3.5">
      <p className="text-body">
        لا توجد موافقة على حسابك. قبلها يُفتح الدرس التجريبي فقط.
      </p>
      <Button asChild className="grid place-items-center text-center">
        <Link to="/plan/consent">اطلب الموافقة</Link>
      </Button>
    </div>
  )
}

const UNITS: Record<Allowance["unit"], string> = {
  image: "الصور",
  reply: "الردود",
  review: "المراجعات",
  minute: "الدقائق",
  page: "الصفحات",
}

/** Only the features whose use is counted (D195, D245). */
function Allowances({ mine }: { mine: MyPlan }) {
  const counted = mine.features.filter(({ allowance }) => allowance)
  if (counted.length === 0) return null
  return (
    <section aria-labelledby="allowances" className="flex flex-col gap-2">
      <h2 id="allowances" className="text-section">
        الخدمات التي يُحسب استعمالها
      </h2>
      <ul className="flex flex-col gap-2">
        {counted.map(({ key, title, allowance }) => (
          <li
            key={key}
            data-allowance={key}
            className="rounded-task border border-border px-3.5 py-2.5"
          >
            <p className="text-body">{title}</p>
            {allowance && <Used {...allowance} />}
          </li>
        ))}
      </ul>
    </section>
  )
}

function Used({ unit, used, limit, remaining, near_limit }: Allowance) {
  return (
    <>
      <p className="text-meta text-ink-secondary">
        المستعمل من {UNITS[unit]}: {used}
        {limit === null
          ? " · الحد لم يُحدَّد بعد"
          : ` · الباقي ${remaining} من ${limit}`}
      </p>
      {near_limit && (
        <p className="text-meta font-bold text-warning">
          {remaining === 0
            ? "انتهت حصتك في هذه الفترة. بقية مزايا باقتك متاحة."
            : "اقتربت من نهاية حصتك في هذه الفترة."}
        </p>
      )}
    </>
  )
}

/** The three of them side by side. No price and no way to buy (D245). */
function Plans({ current }: { current?: string }) {
  const { data } = useSuspenseQuery(plansQuery)
  return (
    <section aria-labelledby="plans" className="flex flex-col gap-2">
      <h2 id="plans" className="text-section">
        الباقات
      </h2>
      <p
        data-not-sold
        className="rounded-task bg-info-tint px-3.5 py-2.5 text-body"
      >
        لم يُفتح البيع بعد، ولم يُحدَّد السعر. بعض المزايا ما زالت قيد التجهيز.
      </p>
      {data.plans.map(({ key, title, feature_count, added_count }, index) => {
        const before = data.plans[index - 1]
        return (
          <Features
            key={key}
            name={title}
            note={[
              key === current && "باقتك الآن",
              before
                ? `كل ما في ${before.title}، ويزيد ${added_count}`
                : undefined,
            ]
              .filter(Boolean)
              .join(" · ")}
            count={feature_count}
            features={data.features.filter(({ plans }) => plans[0] === key)}
          />
        )
      })}
    </section>
  )
}

function bySection(features: Feature[]) {
  const found = new Map<string, Feature[]>()
  for (const one of features)
    found.set(one.section, [...(found.get(one.section) ?? []), one])
  return [...found]
}

function Features({
  name,
  note,
  features,
  count = features.length,
}: {
  name: string
  note?: string
  features: Feature[]
  count?: number
}) {
  return (
    <details data-features={name} className="group">
      <summary className="flex min-h-11 cursor-pointer list-none items-center gap-3 rounded-task bg-brand-tint px-3.5 py-2 [&::-webkit-details-marker]:hidden">
        <span className="min-w-0 flex-1">
          <span className="block text-section">
            <bdi>{name}</bdi>
          </span>
          {note && (
            <span className="block text-meta text-ink-secondary">{note}</span>
          )}
        </span>
        <span className="flex-none text-meta font-bold">
          عدد المزايا: {count}
        </span>
        <span className="flex-none text-brand-link group-open:rotate-180">
          <Arrow d="M7 10l5 5 5-5" />
        </span>
      </summary>
      <ul className="px-3.5">
        {features.map(({ key, title }) => (
          <li
            key={key}
            data-feature={key}
            className="border-b border-border py-2 text-body"
          >
            {title}
          </li>
        ))}
      </ul>
    </details>
  )
}
