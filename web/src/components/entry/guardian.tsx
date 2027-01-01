import type { CSSProperties, ReactNode, Ref } from "react"

import { SUBJECTS, type SubjectKey } from "@/components/entry/drawn-pages"
import { Icon } from "@/components/entry/icon"
import { consentRows } from "@/lib/consent"
import "@/components/entry/guardian.css"

/*
 * The pages an adult opens by a link, in daylight (boards J08 and J18): what to
 * read on one side, and the slip, the tick and the answer on the other. «ادفع
 * عني» is not built yet; its state «أقل من 18 بلا موافقة» is these same parts.
 */

export function Daylight({
  until,
  className = "",
  children,
}: {
  /** What stands at the far end of the top line. */
  until?: ReactNode
  className?: string
  children: ReactNode
}) {
  return (
    <div className="entry">
      <div className="entry-app at-guardian">
        <div className={`sky-root ${className}`}>
          <div className="sky" aria-hidden="true">
            <div className="day-cloud" />
          </div>
          <header className="bar-top">
            <strong>[اسم المنصة]</strong>
            {until && <span className="till">{until}</span>}
          </header>
          <main className="grd">{children}</main>
        </div>
      </div>
    </div>
  )
}

const FACTS = [
  [
    "M4 5h6a2 2 0 0 1 2 2v12a2 2 0 0 0-2-2H4zM20 5h-6a2 2 0 0 0-2 2v12a2 2 0 0 1 2-2h6z",
    "[اسم المنصة] منصة لدراسة كتب الصفين الحادي عشر والثاني عشر في الأردن.",
  ],
  [
    "M3 12s3.500-6 9-6 9 6 9 6-3.500 6-9 6-9-6-9-6M4 20L20 4",
    "لا ترى العلامات ولا المحادثات، والرابط لا يدخلك إلى الحساب.",
  ],
  [
    "M9 14L4 9l5-5M4 9h10a5.500 5.500 0 0 1 0 11h-3",
    "يمكنك سحب موافقتك لاحقًا، برابط يظهر لك بعد الموافقة.",
  ],
]

/** Three lines at a glance, then the exact words, each part under its name. */
export function ConsentRead({
  text,
  version,
}: {
  text: string
  version: string
}) {
  const rows = consentRows(text)
  const opened = rows.findIndex(({ name }) => name)
  return (
    <section className="read" aria-label="ما توافق عليه">
      <ul className="facts">
        {FACTS.map(([d, words]) => (
          <li key={d}>
            <svg
              className="ic"
              aria-hidden="true"
              width="26"
              height="26"
              viewBox="0 0 24 24"
            >
              <path d={d} />
            </svg>
            <span>{words}</span>
          </li>
        ))}
      </ul>
      <section
        data-consent-text
        className="con"
        aria-labelledby="consent-words"
      >
        <h2 id="consent-words">التفاصيل قبل أن توافق</h2>
        {version.endsWith(".draft") && (
          <p role="note" className="draft">
            هذا النص مسودة، ولم يراجعه محامٍ بعد.
          </p>
        )}
        {rows.map(({ name, says }, index) => {
          const words = says.map((one) => <p key={one}>{one}</p>)
          return name ? (
            <details key={index} open={index === opened}>
              <summary>
                <span>{name}</span>
                <svg
                  className="ic"
                  aria-hidden="true"
                  width="22"
                  height="22"
                  viewBox="0 0 24 24"
                >
                  <path d="M6 9.500l6 6 6-6" />
                </svg>
              </summary>
              <div className="con-a">{words}</div>
            </details>
          ) : (
            <div key={index} className="con-a con-plain">
              {words}
            </div>
          )
        })}
      </section>
    </section>
  )
}

/** The subjects every student shares: `[subject, height, width]`. */
const BOOKS: [SubjectKey, number, number][] = [
  ["m", 252, 64],
  ["a", 228, 58],
  ["i", 264, 62],
  ["h", 236, 58],
  ["e", 246, 60],
]

/** The student's books, standing on the slip. */
function Books() {
  return (
    <div className="books" aria-hidden="true">
      {BOOKS.map(([subject, height, width], index) => (
        <span
          key={subject}
          className={`spn s-${subject}`}
          style={{ "--i": index, "--h": height, "--w": width } as CSSProperties}
        >
          <span className="spn-in">
            <span>{SUBJECTS[subject]}</span>
          </span>
        </span>
      ))}
    </div>
  )
}

/** Whose account it is: the first name alone, never the grade or the plan (D272). */
export function AccountSlip({
  name,
  given = false,
}: {
  /** Not known once a link is over. */
  name?: string
  given?: boolean
}) {
  return (
    <div className="obj">
      <Books />
      <div className="slp" data-slip>
        <div className="slp-sh" />
        <div className="slp-paper" />
        <div className="slp-main">
          <dl>
            {name && (
              <div className="own">
                <dt>الاسم</dt>
                <dd>
                  <bdi>{name}</bdi>
                </dd>
              </div>
            )}
            <div>
              <dt>الحساب</dt>
              <dd>طالب، أقل من 18 سنة</dd>
            </div>
            <div>
              <dt>يفتح بعد الموافقة</dt>
              <dd>الحساب كاملًا</dd>
            </div>
          </dl>
        </div>
        <div className="slp-stub">
          {given ? (
            <i className="slp-done" aria-hidden="true">
              <Icon of="done" />
            </i>
          ) : (
            <i className="slp-ring" aria-hidden="true" />
          )}
          <span>
            {given ? "تمت الموافقة" : "بانتظار موافقة ولي\u00a0الأمر"}
          </span>
        </div>
      </div>
    </div>
  )
}

/** The guardian says it was read. Until then the key under it says what is missing. */
export function ConsentTick({
  ref,
  name,
  checked,
  missed,
  onChange,
}: {
  ref?: Ref<HTMLInputElement>
  name: string
  checked: boolean
  missed: boolean
  onChange: (checked: boolean) => void
}) {
  return (
    <>
      <label className={`did${missed ? " missed" : ""}`}>
        <input
          ref={ref}
          type="checkbox"
          checked={checked}
          aria-invalid={missed}
          aria-describedby="consent-missed"
          onChange={({ target }) => onChange(target.checked)}
        />
        <span className="sq" aria-hidden="true">
          <Icon of="done" size={30} />
        </span>
        <span className="t">
          <span>قرأت ما سبق</span>
          <small>وأنا ولي أمر الطالب {name}.</small>
        </span>
      </label>
      <p className="miss" id="consent-missed" role="alert">
        {missed && "اقرأ ما سبق، ثم ضع العلامة هنا."}
      </p>
    </>
  )
}
