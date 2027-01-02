import { useMutation, useQueryClient } from "@tanstack/react-query"
import { Link } from "@tanstack/react-router"

import { gradeName } from "@/components/app/frame"
import { type ICONS, Icon } from "@/components/app/icon"
import { Over } from "@/components/app/over"
import { Seg } from "@/components/app/seg"
import { logout, type Student } from "@/lib/api"
import { assistantHidden, hideAssistant } from "@/lib/assistant"
import { useFieldName } from "@/lib/fields"
import { type Look, setLook, useLook } from "@/lib/look"
import { forgetStudent } from "@/lib/student"
import { apiErrorMessage } from "@/lib/validation"

const LOOKS: { value: Look; name: string; icon: keyof typeof ICONS }[] = [
  { value: "light", name: "فاتح", icon: "sun" },
  { value: "dark", name: "داكن", icon: "moon" },
  { value: "auto", name: "حسب الجهاز", icon: "device" },
]

/** «الإعدادات» (board J99): the look, who is signed in, and the ways out. */
export function Settings({
  me,
  onClose,
}: {
  me: Student
  onClose: () => void
}) {
  const queryClient = useQueryClient()
  const look = useLook()
  const hidden = assistantHidden.use()
  const field = useFieldName(me.track)
  const leaving = useMutation({
    mutationFn: logout,
    onSuccess: () => forgetStudent(queryClient),
  })
  return (
    <Over label="settings" className="fr-set" onClose={onClose}>
      {(close) => (
        <>
          <header>
            <h2 id="settings">الإعدادات</h2>
            <button
              type="button"
              data-close
              aria-label="إغلاق"
              onClick={close}
              className="app-square"
            >
              <Icon name="close" size={20} />
            </button>
          </header>
          <div className="fr-row">
            <span>المظهر</span>
            <Seg
              label="المظهر"
              className="fr-seg-icons"
              value={look}
              onChange={setLook}
              options={LOOKS.map(({ icon, ...one }) => ({
                ...one,
                icon: <Icon name={icon} size={20} />,
              }))}
            />
          </div>
          <div className="fr-row">
            <span>مساعدك</span>
            <Seg
              label="مساعدك"
              value={hidden ? "hidden" : "shown"}
              onChange={(value) => hideAssistant(value === "hidden")}
              options={[
                { value: "shown", name: "ظاهر" },
                { value: "hidden", name: "مخفي" },
              ]}
            />
          </div>
          <dl>
            <div className="fr-row">
              <dt>اسم المستخدم</dt>
              <dd>
                <bdi dir="ltr">{me.username}</bdi>
              </dd>
            </div>
            <div className="fr-row">
              <dt>الصف</dt>
              <dd>{gradeName(me.grade)}</dd>
            </div>
          </dl>
          <ul>
            {me.grade === 12 && (
              <li>
                <Link to="/field" onClick={onClose} className="fr-row fr-line">
                  <Icon name="subjects" size={20} />
                  <span>الحقل</span>
                  {field && <em className="app-soft not-italic">{field}</em>}
                  <Icon name="next" />
                </Link>
              </li>
            )}
            <li>
              <Link to="/devices" onClick={onClose} className="fr-row fr-line">
                <Icon name="phone" size={20} />
                <span>أجهزتي</span>
                <Icon name="next" />
              </Link>
            </li>
            <li>
              <Link to="/plan" onClick={onClose} className="fr-row fr-line">
                <Icon name="card" size={20} />
                <span>اشتراكي</span>
                <Icon name="next" />
              </Link>
            </li>
            <li>
              <button
                type="button"
                aria-disabled={leaving.isPending}
                onClick={() => {
                  if (!leaving.isPending) leaving.mutate()
                }}
                className="fr-row fr-line"
              >
                <Icon name="out" size={20} />
                <span>تسجيل الخروج</span>
              </button>
            </li>
          </ul>
          <p role="alert" className="app-no not-empty:py-2">
            {leaving.isError &&
              `ما زلت داخل حسابك. ${apiErrorMessage(leaving.error)}`}
          </p>
        </>
      )}
    </Over>
  )
}
