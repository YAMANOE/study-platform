import { Fragment } from "react"
import { useLeaf, View } from "@/components/book/leaf-context"
import {
  AllKey,
  FigureList,
  figureOf,
  Hit,
  Pair,
} from "@/components/book/leaf-flow"
import { Preview } from "@/components/book/preview"
import { QuestionPanel } from "@/components/book/question-panel"
import type { PageLayout } from "@/lib/api"
import { type Activity, spoken } from "@/lib/library"
import { cn } from "@/lib/utils"

type Part = PageLayout["parts"][number]

/** The page a piece at a time, larger: the same picture, in reading order. */
export function Parts() {
  const { layout, units, groups, exam } = useLeaf()
  return (
    <div className="bk-parts">
      {layout.parts.map((part, index) => {
        const unit = part.unit ? units.get(part.unit) : undefined
        const group = unit && groups.get(unit.id)
        return (
          <Fragment key={index}>
            <div
              data-part-of-page={index}
              className={cn("bk-part", unit && "bk-part-unit")}
            >
              {unit ? <Unit unit={unit} part={part} /> : <Plain part={part} />}
            </div>
            {group && !exam && (
              <div className="bk-doors">
                <AllKey group={group} />
              </div>
            )}
          </Fragment>
        )
      })}
    </div>
  )
}

/** A short question is shown a fifth larger still. */
function Crop({ part: { box, side, unit } }: { part: Part }) {
  const width = box[2] - box[0]
  const share = unit && width * 1.2 < 0.64 ? width * 1.2 : width
  return (
    <View
      box={box}
      className={`bk-crop bk-crop-${side}`}
      style={{ width: `min(100%, calc(var(--whole) * ${share.toFixed(4)}))` }}
    />
  )
}

function Unit({ unit, part }: { unit: Activity; part: Part }) {
  const { reading, open, ask, exam } = useLeaf()
  const solution = reading.get(unit.id)?.element.solution
  const name = spoken(unit.name)
  return (
    <>
      <div className={cn("bk-doors", unit.rtl && "bk-doors-rtl")}>
        <Pair unit={unit} look="full" />
      </div>
      {solution ? (
        <Hit unit={unit}>
          <Crop part={part} />
        </Hit>
      ) : (
        <Crop part={part} />
      )}
      {solution && !exam && !open.includes(unit.id) && (
        <div data-rest={unit.id} className="bk-under-part">
          <Preview solution={solution} />
          <button
            type="button"
            data-more
            aria-label={`تلميح، ${name}`}
            onClick={() => ask(unit.id, "hint")}
            className="app-key app-key-white"
          >
            تلميح
          </button>
          <button
            type="button"
            data-show
            aria-label={`إظهار الحل، ${name}`}
            onClick={() => ask(unit.id, "solution")}
            className="app-key app-key-white"
          >
            إظهار الحل
          </button>
        </div>
      )}
      {solution && open.includes(unit.id) && <QuestionPanel unit={unit} />}
    </>
  )
}

/** A figure whose parts have names is pressed for them; the rest is only read. */
function Plain({ part }: { part: Part }) {
  const { figures, open, reading, press } = useLeaf()
  const [left, top, right, bottom] = part.box
  const figure = [...figures.values()].find(({ box }) => {
    const x = (box[0] + box[2]) / 2
    const y = (box[1] + box[3]) / 2
    return x > left && x < right && y > top && y < bottom
  })
  if (!figure) return <Crop part={part} />
  return (
    <>
      <button
        type="button"
        data-spot={figure.id}
        aria-expanded={open.some((one) => figureOf(reading, one) === figure.id)}
        aria-label={spoken(figure.name)}
        onClick={() => press(figure.id)}
        className="bk-hit"
      >
        <Crop part={part} />
      </button>
      <FigureList id={figure.id} />
    </>
  )
}
