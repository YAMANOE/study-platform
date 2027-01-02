import { useMutation, useQueryClient } from "@tanstack/react-query"
import { type FormEvent, useState } from "react"

import { AccountPage } from "@/components/app/frame"
import { FormError } from "@/components/auth-screen"
import { Button } from "@/components/ui/button"
import { ApiError, chooseField, type StudyField } from "@/lib/api"
import { fieldErrorMessage, studyFieldsQuery } from "@/lib/fields"
import { meQuery } from "@/lib/student"
import { subjectsQuery } from "@/lib/subjects"
import { useOperationId } from "@/lib/use-operation-id"
import { usePageTitle } from "@/lib/use-page-title"

/** Choosing the field of grade 12, or another one (docs/api-auth.md). */
export function FieldForm({
  fields,
  track,
}: {
  fields: StudyField[]
  track: string | null
}) {
  const queryClient = useQueryClient()
  const operationId = useOperationId()
  const [chosen, setChosen] = useState(track)
  const [missed, setMissed] = useState(false)
  const saving = useMutation({
    mutationFn: (key: string) => chooseField(key, operationId(key)),
    onSuccess: ({ track }) => {
      queryClient.setQueryData(meQuery.queryKey, (me) => me && { ...me, track })
      queryClient.removeQueries(subjectsQuery)
    },
    onError: (error) => {
      if (!(error instanceof ApiError)) return
      if (error.status === 422) queryClient.invalidateQueries(studyFieldsQuery)
      if (error.status === 401 || error.code === "no_field_in_grade")
        queryClient.invalidateQueries(meQuery)
    },
  })
  const submit = (event: FormEvent) => {
    event.preventDefault()
    if (saving.isPending) return
    if (!fields.some(({ key }) => key === chosen)) return setMissed(true)
    if (chosen && chosen !== track) saving.mutate(chosen)
  }
  return (
    <form className="flex flex-col gap-5" onSubmit={submit}>
      <fieldset className="flex flex-col gap-2.5">
        <legend className="sr-only">الحقل</legend>
        {fields.map(({ key, name }) => (
          <label
            key={key}
            className="flex min-h-14 cursor-pointer items-center gap-3 rounded-task border border-border bg-surface px-3.5 py-2 text-body has-checked:border-brand has-checked:bg-brand-tint"
          >
            <input
              type="radio"
              name="field"
              value={key}
              checked={chosen === key}
              onChange={() => {
                setChosen(key)
                setMissed(false)
                saving.reset()
              }}
              className="size-5 flex-none accent-brand"
            />
            {name}
          </label>
        ))}
      </fieldset>
      <FormError>
        {missed
          ? "اختر حقلك."
          : saving.isError
            ? fieldErrorMessage(saving.error)
            : undefined}
      </FormError>
      <Button type="submit" aria-disabled={saving.isPending}>
        {saving.isPending ? "جارٍ الحفظ…" : "احفظ الحقل"}
      </Button>
      <p role="status" className="text-body empty:hidden">
        {saving.isSuccess && "حُفظ حقلك. عملك وتقدّمك كما هما."}
      </p>
    </form>
  )
}

/** In the place of the page, whose address stays: it is there once one is chosen. */
export function FieldFirst({ fields }: { fields: StudyField[] }) {
  usePageTitle("اختر حقلك")
  return (
    <AccountPage title="اختر حقلك">
      <p className="text-body">
        نسألك مرة واحدة، ثم ترجع إلى صفحتك. تستطيع تغييره لاحقًا من الإعدادات.
      </p>
      <FieldForm fields={fields} track={null} />
    </AccountPage>
  )
}
