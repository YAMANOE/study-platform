import { zodResolver } from "@hookform/resolvers/zod"
import {
  useMutation,
  useQueryClient,
  useSuspenseQuery,
} from "@tanstack/react-query"
import { createFileRoute, Link } from "@tanstack/react-router"
import { useState } from "react"
import { useForm } from "react-hook-form"

import { FormError } from "@/components/auth-screen"
import { Arrow } from "@/components/book/arrow"
import { ConsentText, LinkToKeep } from "@/components/consent"
import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import {
  ApiError,
  type ConsentStatus,
  consentAsAdult,
  createConsentLink,
  withdrawConsent,
} from "@/lib/api"
import { consentQuery, standingChanged } from "@/lib/plan"
import { useOperationId } from "@/lib/use-operation-id"
import { usePageTitle } from "@/lib/use-page-title"
import { dayAndTime } from "@/lib/utils"
import { apiErrorMessage, birthDateSchema } from "@/lib/validation"

/** The student's side of consent (D246): asking for it, giving it, ending it. */
export const Route = createFileRoute("/_student/plan_/consent")({
  loader: ({ context: { queryClient } }) =>
    queryClient.fetchQuery(consentQuery),
  component: ConsentPage,
})

const REASONS: Record<string, string | undefined> = {
  consent_already_given: "سُجّلت الموافقة على حسابك من قبل.",
  consent_text_changed: "تغيّر النص بعد أن فتحت الصفحة. اقرأه من جديد ثم وافق.",
  guardian_consent_required:
    "عمرك أقل من 18 سنة حسب هذا التاريخ، فنحتاج موافقة ولي أمرك. أنشئ له الرابط.",
  no_consent: "سُحبت الموافقة من قبل.",
}

const messageOf = (error: unknown) =>
  (error instanceof ApiError && REASONS[error.code ?? ""]) ||
  apiErrorMessage(error)

/** What is on the screen is old once the server has answered with one of these. */
function useConsentChange<T, V>(change: (asked: V) => Promise<T>) {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: change,
    onSuccess: () => standingChanged(queryClient),
    onError: (error) => {
      if (error instanceof ApiError && REASONS[error.code ?? ""])
        queryClient.invalidateQueries(consentQuery)
    },
  })
}

function ConsentPage() {
  usePageTitle("الموافقة")
  // Read again when the student comes back to the tab: the guardian may have
  // agreed meanwhile.
  const { data } = useSuspenseQuery(consentQuery)
  return (
    <div className="flex w-full max-w-140 flex-col gap-5 lg:mx-auto">
      <div className="flex items-center gap-1">
        <Link
          to="/plan"
          aria-label="رجوع"
          className="-ms-2.5 grid size-11 flex-none place-items-center rounded-chip"
        >
          <Arrow d="M4 12h16M14 6l6 6-6 6" />
        </Link>
        <h1 className="text-title">الموافقة</h1>
      </div>
      {data.in_force ? <InForce status={data} /> : <Missing status={data} />}
    </div>
  )
}

function InForce({ status: { consent } }: { status: ConsentStatus }) {
  const operationId = useOperationId()
  const [asked, setAsked] = useState(false)
  const withdrawal = useConsentChange(() =>
    withdrawConsent(operationId("withdraw")),
  )
  if (!consent) return null
  return (
    <>
      <p
        data-consent={consent.kind}
        className="rounded-task bg-correct-tint p-3.5 text-body"
      >
        {consent.kind === "guardian" ? "وافق ولي أمرك" : "وافقت بنفسك"} في{" "}
        {dayAndTime(consent.given_at)}.
      </p>
      <Button asChild className="grid place-items-center text-center">
        <Link to="/plan">افتح باقتي</Link>
      </Button>
      <Details name="نص الموافقة">
        <p className="whitespace-pre-line text-body">{consent.text}</p>
      </Details>
      {asked ? (
        <div className="flex flex-col gap-1 rounded-task bg-warning-tint p-3.5">
          <p className="text-body">
            بعد السحب يبقى الدرس التجريبي فقط متاحًا، حتى لو كانت باقتك سارية. هل
            تسحب الموافقة؟
          </p>
          <div className="flex flex-wrap gap-x-5">
            <Button
              variant="quiet"
              aria-disabled={withdrawal.isPending}
              onClick={() => {
                if (!withdrawal.isPending) withdrawal.mutate(undefined)
              }}
            >
              نعم، اسحب الموافقة
            </Button>
            <Button variant="quiet" onClick={() => setAsked(false)}>
              لا، أبقِها
            </Button>
          </div>
        </div>
      ) : (
        <Button variant="quiet" onClick={() => setAsked(true)}>
          اسحب الموافقة
        </Button>
      )}
      <FormError>
        {withdrawal.isError ? messageOf(withdrawal.error) : undefined}
      </FormError>
    </>
  )
}

function Missing({ status }: { status: ConsentStatus }) {
  // Another link is another operation; a retry of one is not.
  const [turn, setTurn] = useState(0)
  const operationId = useOperationId()
  const creating = useMutation({
    mutationFn: (one: number) => createConsentLink(operationId({ link: one })),
  })
  const create = (one: number) => {
    if (creating.isPending) return
    setTurn(one)
    creating.mutate(one)
  }
  return (
    <>
      <p className="text-body">
        {status.consent?.withdrawn_at
          ? `سُحبت الموافقة في ${dayAndTime(status.consent.withdrawn_at)}. الدرس التجريبي ما زال مفتوحًا لك.`
          : "قبل الموافقة يُفتح لك الدرس التجريبي فقط."}
      </p>
      <section aria-labelledby="guardian" className="flex flex-col gap-3">
        <h2 id="guardian" className="text-section">
          موافقة ولي الأمر
        </h2>
        <p className="text-body">
          أنشئ رابطًا وأرسله أنت إلى ولي أمرك، فالمنصة لا ترسل شيئًا. يفتحه ولي
          أمرك دون حساب، ولا يرى علاماتك ولا محادثاتك.
        </p>
        {creating.data ? (
          <>
            <LinkToKeep
              key={creating.data.link}
              label="الرابط لولي أمرك"
              link={creating.data.link}
            />
            <p className="text-meta text-ink-secondary">
              يعمل مرة واحدة، حتى {dayAndTime(creating.data.expires_at)}. بعد
              الموافقة ارجع إلى هذه الصفحة.
            </p>
            <Button variant="quiet" onClick={() => create(turn + 1)}>
              أنشئ رابطًا آخر
            </Button>
          </>
        ) : (
          <Button
            aria-disabled={creating.isPending}
            onClick={() => create(turn)}
          >
            {creating.isPending ? "جارٍ الإنشاء…" : "أنشئ الرابط"}
          </Button>
        )}
        <FormError>
          {creating.isError ? messageOf(creating.error) : undefined}
        </FormError>
      </section>
      <Details name="أتممت 18 سنة؟ وافق بنفسك">
        <Adult status={status} />
      </Details>
    </>
  )
}

function Adult({ status }: { status: ConsentStatus }) {
  const operationId = useOperationId()
  const form = useForm({
    resolver: zodResolver(birthDateSchema),
    defaultValues: { day: "", month: "", year: "" },
  })
  const giving = useConsentChange((birth_date: string) => {
    const data = { birth_date, text_version: status.text_version }
    return consentAsAdult(data, operationId(data))
  })
  const { errors } = form.formState
  const problem = errors.day?.message
  return (
    <form
      noValidate
      className="flex flex-col gap-3"
      onSubmit={form.handleSubmit(({ birth_date }) => {
        if (!giving.isPending) giving.mutate(birth_date)
      })}
    >
      <ConsentText text={status.adult_text} version={status.text_version} />
      <fieldset
        aria-describedby={problem ? "birth-error" : undefined}
        className="flex flex-col gap-1.5"
      >
        <legend className="pb-1.5 text-section">تاريخ ميلادك</legend>
        <div className="grid grid-cols-3 gap-2">
          {PARTS.map(({ name, label, complete }) => (
            <div key={name} className="flex flex-col gap-1">
              <label htmlFor={`birth-${name}`} className="text-meta">
                {label}
              </label>
              <Input
                id={`birth-${name}`}
                inputMode="numeric"
                autoComplete={complete}
                aria-invalid={!!problem}
                {...form.register(name)}
              />
            </div>
          ))}
        </div>
      </fieldset>
      <p
        id="birth-error"
        aria-live="polite"
        className="text-meta text-wrong empty:hidden"
      >
        {problem}
      </p>
      <FormError>
        {giving.isError ? messageOf(giving.error) : undefined}
      </FormError>
      <Button
        type="submit"
        variant="quiet"
        className="min-w-11 justify-center"
        aria-disabled={giving.isPending}
      >
        {giving.isPending ? "جارٍ التسجيل…" : "أوافق"}
      </Button>
    </form>
  )
}

const PARTS = [
  { name: "day", label: "اليوم", complete: "bday-day" },
  { name: "month", label: "الشهر", complete: "bday-month" },
  { name: "year", label: "السنة", complete: "bday-year" },
] as const

function Details({
  name,
  children,
}: {
  name: string
  children: React.ReactNode
}) {
  return (
    <details className="group">
      <summary className="flex min-h-11 cursor-pointer list-none items-center gap-3 rounded-task bg-brand-tint px-3.5 py-2 text-section [&::-webkit-details-marker]:hidden">
        <span className="min-w-0 flex-1">{name}</span>
        <span className="flex-none text-brand-link group-open:rotate-180">
          <Arrow d="M7 10l5 5 5-5" />
        </span>
      </summary>
      <div className="px-3.5 pt-3">{children}</div>
    </details>
  )
}
