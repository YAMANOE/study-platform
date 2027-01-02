import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import { createFileRoute, redirect, useNavigate } from "@tanstack/react-router"
import { type FormEvent, useRef, useState } from "react"

import { Choice, type Option, Tick } from "@/components/entry/choice"
import { AT_REST, bad, Field, Note, type Say } from "@/components/entry/field"
import { Shelf, StudyPlanEdition } from "@/components/entry/shelf"
import {
  FormProblem,
  GoButton,
  LoginDoor,
  Stage,
  Steps,
  StepTitle,
  TopBar,
} from "@/components/entry/stage"
import {
  ApiError,
  finishSignup,
  login,
  type SignupProfile,
  takeRecoveryCode,
} from "@/lib/api"
import { studyFieldsQuery } from "@/lib/fields"
import {
  changeDraft,
  cleanName,
  forgetDraft,
  getDraft,
  getPassword,
  nameFault,
  nameIsWhole,
  SENDS_BACK,
  sendBack,
  useDraft,
} from "@/lib/signup"
import { meQuery, newCodeQuery } from "@/lib/student"
import { useOperationId } from "@/lib/use-operation-id"
import { usePageTitle } from "@/lib/use-page-title"
import { apiErrorMessage } from "@/lib/validation"

export const Route = createFileRoute("/signup/class")({
  beforeLoad: () => {
    const { sent } = getDraft()
    if (!sent) throw redirect({ to: "/signup", replace: true })
    if (!sent.verified) throw redirect({ to: "/signup/verify", replace: true })
  },
  // Not waited for: the name and the grade come before it.
  loader: ({ context: { queryClient } }) => {
    queryClient.prefetchQuery(studyFieldsQuery)
  },
  component: ClassStep,
})

const GRADES: Option<"11" | "12">[] = [
  { value: "11", number: "11", text: "الحادي عشر" },
  { value: "12", number: "12", text: "الثاني عشر" },
]

function nameSay(typed: string, left: boolean): Say {
  const name = cleanName(typed)
  const fault = nameFault(name)
  if (fault) return bad(fault)
  if (nameIsWhole(name)) return { key: "rules", look: "good" }
  return left && name ? bad("short") : AT_REST
}

const problemOf = (error: unknown) =>
  error instanceof ApiError && error.status === 422
    ? "لم تُقبل هذه البيانات. راجع اسمك وصفّك وحقلك، ثم حاول مرة ثانية."
    : apiErrorMessage(error)

/** Step 3 of 4: name, grade, field and age. The account is made here. */
function ClassStep() {
  usePageTitle("صفّك")
  const navigate = useNavigate()
  const queryClient = useQueryClient()
  const operationId = useOperationId()
  const area = useRef<HTMLDivElement>(null)
  const nameField = useRef<HTMLInputElement>(null)
  const { username, name, grade, adult, sent, ...draft } = useDraft()
  const fields = useQuery(studyFieldsQuery)
  // One the server no longer offers is as good as none.
  const field = fields.data?.find(({ key }) => key === draft.field)?.key ?? ""
  const [say, setSay] = useState<Say>(() => nameSay(name, true))
  const [missed, setMissed] = useState({ grade: false, field: false })

  const named = nameIsWhole(cleanName(name))
  const whole = grade === "11" || (grade === "12" && !!field)
  const ready = named && whole

  const creating = useMutation({
    mutationFn: async (data: SignupProfile & { signup_token: string }) => {
      await finishSignup(data, operationId(data))
      const password = getPassword()
      if (!password) return "log in" as const
      await login({ username, password })
      await queryClient.fetchQuery({ ...meQuery, staleTime: 0 })
      // D158: every student gets one here. When it does not arrive the account
      // is there all the same, and «خطتي» says that a code is missing.
      const code = await takeRecoveryCode(password, crypto.randomUUID()).catch(
        () => null,
      )
      queryClient.setQueryData(newCodeQuery.queryKey, code)
      return code ? ("code" as const) : ("home" as const)
    },
    onSuccess: async (next) => {
      if (next === "log in") {
        // A refresh took the password. The log-in page asks for it, and the
        // recovery code comes after that.
        changeDraft({ made: true, sent: null, code: "" })
        return navigate({ to: "/login", replace: true })
      }
      const to = next === "code" ? "/signup/code" : "/"
      await navigate({ to, replace: true })
      forgetDraft()
    },
    onError: (error) => {
      const code = (error instanceof ApiError && error.code) || ""
      if (error instanceof ApiError && error.status === 422) fields.refetch()
      const reason = SENDS_BACK[code]
      if (!reason) return
      sendBack(reason)
      if (reason === "over") changeDraft({ sent: null, code: "" })
      navigate({ to: reason === "code" ? "/signup/verify" : "/signup" })
    },
  })

  const submit = (event: FormEvent) => {
    event.preventDefault()
    if (creating.isPending || creating.isSuccess) return
    if (!named) setSay(name.trim() ? nameSay(name, true) : bad("empty"))
    setMissed({ grade: !grade, field: grade === "12" && !field })
    if (!named) return nameField.current?.focus()
    if (!grade) return document.getElementById("grade-11")?.focus()
    if (grade === "12" && !fields.data) return fields.refetch()
    if (!whole)
      return document.querySelector<HTMLElement>("[name=field]")?.focus()

    if (!sent) return
    creating.mutate({
      signup_token: sent.token,
      name: cleanName(name),
      grade: Number(grade),
      adult,
      ...(grade === "12" && field && { track: field }),
    })
  }

  return (
    <Stage
      look="at-class"
      ref={area}
      state={{ named, has: !!grade, whole, ready }}
    >
      <TopBar back="/signup/verify" backText="رجوع">
        <LoginDoor />
      </TopBar>
      <main className="two">
        <section className="form">
          <Steps
            now={3}
            done={(Number(named) + Number(!!grade) + Number(whole)) / 3}
          />
          <StepTitle>جهّز رفّك</StepTitle>
          <form noValidate autoComplete="on" onSubmit={submit}>
            <Field
              ref={nameField}
              id="name"
              label="اسمك"
              dir="rtl"
              sign
              autoComplete="name"
              maxLength={40}
              enterKeyHint="next"
              value={name}
              onType={(typed) => {
                changeDraft({ name: typed })
                setSay(nameSay(typed, false))
              }}
              onLeave={() => {
                if (cleanName(name)) setSay(nameSay(name, true))
              }}
              say={say}
              texts={{
                rules: <Note>الاسم الأول يكفي.</Note>,
                empty: "اكتب اسمك.",
                letters: "اكتب الاسم بالحروف فقط.",
                long: "الاسم طويل. اختصره إلى 30 خانة.",
                short: "أكمل اسمك إلى حرفين على الأقل.",
              }}
            />
            <Choice
              id="grade"
              label="الصف"
              big
              options={GRADES}
              value={grade}
              onChoose={(value) => {
                changeDraft({ grade: value })
                setMissed({ grade: false, field: false })
              }}
              error={missed.grade ? "اختر صفّك." : undefined}
              side={<StudyPlanEdition className="only-p" />}
            />
            {grade === "12" && (
              <Choice
                id="field"
                label="الحقل"
                className="fields"
                options={(fields.data ?? []).map(({ key, name }) => ({
                  value: key,
                  text: name,
                }))}
                value={field}
                onChoose={(value) => {
                  changeDraft({ field: value })
                  setMissed({ grade: false, field: false })
                }}
                error={
                  fields.isError
                    ? "لم تصل قائمة الحقول. اضغط «أنشئ الحساب» لنطلبها مرة ثانية."
                    : missed.field && fields.data
                      ? "اختر حقلك."
                      : undefined
                }
              />
            )}
            <Tick
              id="adult"
              checked={adult}
              onTick={(checked) => changeDraft({ adult: checked })}
              text="عمري 18 سنة أو أكثر"
              small="إذا كنت أصغر، يوافق وليّ أمرك على الحساب لاحقًا."
            />
            <FormProblem>
              {creating.isError ? problemOf(creating.error) : undefined}
            </FormProblem>
            <GoButton
              ready={ready}
              busy={(creating.isPending || creating.isSuccess) && "ننشئ حسابك…"}
            >
              أنشئ الحساب
            </GoButton>
          </form>
        </section>
        <Shelf
          area={area}
          name={cleanName(name) || username}
          grade={grade}
          field={field}
        />
      </main>
    </Stage>
  )
}
