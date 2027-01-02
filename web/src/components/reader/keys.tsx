import { type ICONS, Icon } from "@/components/app/icon"
import type { Asked } from "@/components/book/leaf-context"
import { spoken } from "@/lib/library"
import { END, type Form } from "@/lib/page-places"
import type { Example, Onward, Unit } from "@/lib/reader-page"
import { cn } from "@/lib/utils"

/** What the keys on a page ask of the reader. */
export type Actions = {
  onVideo: (id: string) => void
  onSheet: (id: string) => void
  onAsk: (id: string, what: Asked) => void
  onFigure: (id: string) => void
  /** Covers the printed steps of an example, or shows them all again. */
  onCover: (example: Example) => void
  onUncover: (root: string) => void
  /** To something on another page. `beside`: with the page before it. */
  onGo: (to: Onward, beside?: "before" | "after") => void
  onStep: () => void
  /** What the student knows a page by. */
  numberOf: (sheet: number) => string
}

type Look = "words" | "short" | "icons"
type What = "video" | "sheet" | "hint" | "solution"

const KEYS: Record<
  What,
  { words: string; short: string; icon: keyof typeof ICONS }
> = {
  video: { words: "فيديو الشرح", short: "فيديو", icon: "play" },
  sheet: { words: "MathLab", short: "MathLab", icon: "pen" },
  hint: { words: "تلميح", short: "تلميح", icon: "hint" },
  solution: { words: "إظهار الحل", short: "الحل", icon: "eye" },
}
const DOORS = ["video", "sheet"] as const
const HELP = ["hint", "solution"] as const

/** The pictures on the keys, named once at the side of the page. */
export function Legend({ help }: { help: boolean }) {
  return (
    <p className="rd-legend" aria-hidden="true">
      {[...DOORS, ...(help ? HELP : [])].map((what) => (
        <span key={what}>
          <Icon name={KEYS[what].icon} size={20} />
          <bdi>{KEYS[what].words}</bdi>
        </span>
      ))}
    </p>
  )
}

function Key({
  what,
  unit,
  look,
  open,
  onPress,
}: {
  what: What
  unit: Unit
  look: Look
  /** The box of its question is open, and by this key. */
  open?: boolean
  onPress: () => void
}) {
  const { words, short, icon } = KEYS[what]
  return (
    <button
      type="button"
      {...(what === "video" || what === "sheet"
        ? { "data-open": what }
        : {
            [what === "hint" ? "data-more" : "data-show"]: "",
            "aria-expanded": !!open,
          })}
      aria-label={`${words}، ${spoken(unit.name)}`}
      title={look === "icons" ? words : undefined}
      onClick={onPress}
      className={cn("app-key bk-key rd-key", look === "icons" && "rd-icon")}
    >
      {look === "icons" ? (
        <Icon name={icon} />
      ) : (
        <bdi>{look === "short" ? short : words}</bdi>
      )}
    </button>
  )
}

type KeysProps = {
  unit: Unit
  look: Look
  actions: Actions
  /** The key that opened its box, or `closed` while an exam runs (D131). */
  asked?: Asked | "closed"
}

/** The explanation and MathLab of one thing. */
export const Doors = ({ unit, look, actions }: KeysProps) => (
  <span data-pair={unit.id} data-kind={unit.kind} className="contents">
    {DOORS.map((what) => (
      <Key
        key={what}
        {...{ what, unit, look }}
        onPress={() =>
          (what === "video" ? actions.onVideo : actions.onSheet)(unit.id)
        }
      />
    ))}
  </span>
)

/** Its hint and its solution, where it has one. */
export const Help = ({ unit, look, actions, asked }: KeysProps) =>
  unit.solved &&
  asked !== "closed" && (
    <span data-rest={unit.id} className="contents">
      {HELP.map((what) => (
        <Key
          key={what}
          {...{ what, unit, look }}
          open={asked === what}
          onPress={() => actions.onAsk(unit.id, what)}
        />
      ))}
    </span>
  )

export const lookOf = (form: Form): Look =>
  form === "words" || form === "short" ? form : "icons"

/** After an example: again alone, the book's own question, and on. */
export function EndKeys({
  example,
  actions,
  covered,
  part,
}: {
  example: Example
  actions: Actions
  covered: boolean
  /** Only this one of its three groups, where they stand apart. */
  part?: number
}) {
  const { root, label, units, check, after } = example
  const steps = units.some((unit) => unit.steps.length > 0)
  const key = "app-key bk-key rd-key"
  const groups = [
    <span key="again" className="rd-group">
      {steps && (
        <button
          type="button"
          data-cover={root}
          aria-pressed={covered}
          onClick={() => actions.onCover(example)}
          className={key}
        >
          {covered ? END.uncover : END.cover}
        </button>
      )}
      <button
        type="button"
        data-alone={root}
        aria-label={`${END.sheet} على MathLab، ${spoken(label)}`}
        onClick={() => actions.onSheet(units[0].id)}
        className={key}
      >
        {END.sheet}
      </button>
    </span>,
    check && (
      <button
        key="check"
        type="button"
        data-check={check.id}
        onClick={() => actions.onGo(check)}
        className={key}
      >
        {END.check(check.label ?? "")}
      </button>
    ),
    <button
      key="after"
      type="button"
      data-after
      aria-label={`${END.after} بعد ${spoken(label)}`}
      onClick={() => (after ? actions.onGo(after) : actions.onStep())}
      className={key}
    >
      {END.after}
    </button>,
  ]
  if (part === undefined)
    return (
      <>
        {groups[0]}
        <span className="rd-group">
          {groups[1]}
          {groups[2]}
        </span>
      </>
    )
  return groups.filter(Boolean)[part]
}

/** Where he lands in the middle of an example, and where he leaves it. */
export function GoneOn({
  example,
  actions,
  short,
}: {
  example: Example
  actions: Actions
  short?: boolean
}) {
  const { from, label } = example
  return (
    from && (
      <>
        {!short && <b>تتمة {spoken(label)}</b>}
        <button
          type="button"
          data-start={from.id}
          onClick={() => actions.onGo(from, "after")}
          className="rd-link"
        >
          بدايته في صفحة {actions.numberOf(from.page)}
        </button>
      </>
    )
  )
}
export const GoesOn = ({
  example: { to },
  actions,
}: {
  example: Example
  actions: Actions
}) =>
  to && (
    <button
      type="button"
      data-goes-on={to.id}
      onClick={() => actions.onGo(to, "before")}
      className="rd-link"
    >
      يكمل في صفحة {actions.numberOf(to.page)}
    </button>
  )
