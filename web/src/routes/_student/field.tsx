import { useQuery, useSuspenseQuery } from "@tanstack/react-query"
import { createFileRoute } from "@tanstack/react-router"

import { AccountPage } from "@/components/app/frame"
import { FieldForm } from "@/components/field-form"
import { studyFieldsQuery } from "@/lib/fields"
import { meQuery } from "@/lib/student"
import { usePageTitle } from "@/lib/use-page-title"

/** Another field, from the settings (D248). */
export const Route = createFileRoute("/_student/field")({
  loader: ({ context: { queryClient } }) =>
    queryClient.ensureQueryData(studyFieldsQuery),
  component: FieldPage,
})

function FieldPage() {
  usePageTitle("الحقل")
  const { data: fields } = useSuspenseQuery(studyFieldsQuery)
  const { data: me } = useQuery(meQuery)
  if (!me) return null
  return (
    <AccountPage title="الحقل" back="/">
      {me.grade === 12 ? (
        <>
          <p className="text-body">
            عليه تُعرض موادك. إذا غيّرته يبقى عملك وتقدّمك كما هما.
          </p>
          <FieldForm fields={fields} track={me.track} />
        </>
      ) : (
        <p className="text-body">الحقل لطلاب الصف الثاني عشر فقط.</p>
      )}
    </AccountPage>
  )
}
