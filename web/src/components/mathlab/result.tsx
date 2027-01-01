import { Icon } from "@/components/app/icon"
import { RichText } from "@/components/rich-text"
import type { Correction, Solution, Verdict } from "@/lib/api"

/** «السطران 1 و2», with the word that follows agreeing in number. */
export function linesInWords(
  numbers: number[],
  [one, two, more]: [string, string, string],
) {
  const all = numbers.join(" و")
  return numbers.length === 1
    ? `السطر ${all} ${one}`
    : numbers.length === 2
      ? `السطران ${all} ${two}`
      : `السطور ${all} ${more}`
}
const RIGHT: [string, string, string] = ["صحيح", "صحيحان", "صحيحة"]

export const numbersOf = ({ lines }: Correction, verdict: Verdict) =>
  lines.filter((line) => line.verdict === verdict).map(({ number }) => number)

/** Which of its faces the result has. */
export function faceOf(result: Correction) {
  if (numbersOf(result, "first_wrong").length) return "wrong"
  if (numbersOf(result, "unreadable").length) return "unread"
  if (!result.complete || numbersOf(result, "unfinished").length) return "part"
  return "right"
}

/** The words of a correction (D105, D106): what is right, and one mistake. */
export function ResultWords({
  result,
  rest,
}: {
  result: Correction
  /** «راجع الباقي» was asked for. */
  rest: boolean
}) {
  const face = faceOf(result)
  const right = numbersOf(result, "right")
  const open = numbersOf(result, "unfinished")
  const unread = numbersOf(result, "unreadable")
  const follow = numbersOf(result, "follows_wrong")
  const wrong = result.lines.find(({ verdict }) => verdict === "first_wrong")
  const sofar = right.length > 0 && `${linesInWords(right, RIGHT)}. `
  return (
    <>
      <h3 className={face === "right" || face === "part" ? "ml-good" : ""}>
        {(face === "right" || face === "part") && (
          <Icon name="tick" size={20} />
        )}
        {
          {
            wrong: "هنا أول خطأ",
            unread: "لم أستطع قراءة هذا السطر",
            part: "صحيح حتى الآن",
            right: "الحل صحيح وكامل",
          }[face]
        }
      </h3>
      {result.sample && (
        <p data-sample className="ml-sample">
          نتيجة تجريبية لا تقرأ ما كتبته. التصحيح الحقيقي غير جاهز بعد.
        </p>
      )}
      {face === "wrong" && wrong?.reason && (
        <RichText text={wrong.reason} fallback={wrong.reason} />
      )}
      {face === "wrong" && rest && (
        <p>
          لا يوجد خطأ آخر.
          {follow.length > 0 &&
            ` ${linesInWords(follow, ["تغيّر", "تغيّرا", "تغيّرت"])} بسبب السطر ${wrong?.number} فقط.`}
        </p>
      )}
      {face === "unread" && (
        <p>
          لم نحسبه خطأً. {sofar}ونكمل من السطر {unread[0]} بعد أن تعيد كتابته.
        </p>
      )}
      {face === "part" && (
        <p>
          {sofar}
          {open.length > 0 && `السطر ${open[0]} لم يكتمل، فلم نصحّحه.`}
        </p>
      )}
      {face === "right" && <p>كل خطوة تتبع التي قبلها.</p>}
    </>
  )
}

const SIGNS: Record<Verdict, string> = {
  right: "صحيح",
  first_wrong: "هنا أول خطأ",
  follows_wrong: "من أثر السطر الذي قبله",
  unfinished: "لم يكتمل",
  unreadable: "لم أستطع قراءة هذا السطر",
}

/** The mark beside one of his lines. */
export function LineMark({
  verdict,
  wrong,
  rest,
  before,
}: {
  verdict: Verdict
  /** The line of the first mistake. */
  wrong?: number
  rest: boolean
  /** While he mends it, what counts on the mistake is from before (D107). */
  before: boolean
}) {
  if (verdict === "follows_wrong") {
    if (before) return <span className="ml-soft">قبل التعديل</span>
    return rest ? <span className="ml-soft">من أثر السطر {wrong}</span> : null
  }
  if (before || verdict === "unfinished") return null
  return (
    <>
      {verdict === "first_wrong" && <span className="ml-slot" />}
      <b data-verdict={verdict} className="ml-sign">
        {verdict === "right" ? (
          <svg aria-hidden="true" width="14" height="14" viewBox="0 0 24 24">
            <path d="M5 12.500l4.500 4.500L19 7" />
          </svg>
        ) : (
          <span aria-hidden="true">{verdict === "unreadable" ? "؟" : "!"}</span>
        )}
        <span className="sr-only">{SIGNS[verdict]}</span>
      </b>
    </>
  )
}

const bare = (text: string) => text.replace(/[$\s]/g, "")

/** The model solution beside his own (D97, D98), and nothing of it in his ink. */
export function ModelSolution({
  solution,
  marked,
}: {
  solution: Solution
  /** The step his first mistake stands beside. */
  marked?: number
}) {
  const { source, source_reference, result, steps, platform_explanation } =
    solution
  const guide = source === "teacher_guide"
  // A guide that gives a result alone has our steps under it, called ours (D98).
  const ours = steps.length === 0 && !!platform_explanation
  const all = ours ? (platform_explanation ?? []) : steps
  const told = result && bare(steps.at(-1)?.text ?? "").endsWith(bare(result))
  return (
    <>
      <h3>{guide ? "جواب دليل المعلّم" : "حلّ المنصة"}</h3>
      <p data-source className="ml-why">
        {guide ? source_reference : "لم يُطابَق بعد مع كتاب المعلّم."}
      </p>
      {result && !told && (
        <RichText text={result} fallback={result} className="ml-step" />
      )}
      {ours && <h3>شرح المنصة</h3>}
      <ol>
        {all.map(({ index, text, reason }) => (
          <li key={index} data-marked={index === marked || undefined}>
            <RichText text={text} fallback={text} className="ml-step" />
            {reason && (
              <RichText text={reason} fallback={reason} className="ml-why" />
            )}
          </li>
        ))}
      </ol>
    </>
  )
}
