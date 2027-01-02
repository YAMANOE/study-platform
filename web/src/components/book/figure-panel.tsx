import { usePanel } from "@/components/book/leaf-context"
import { PageRegion, PrintedRegion } from "@/components/book/page-image"
import { Unsettled } from "@/components/book/printed"
import { RichText } from "@/components/rich-text"
import type { Box } from "@/lib/api"
import { elementKey, FIGURE_PARTS, partsOf } from "@/lib/library"

/** A figure enlarged, with its parts by name; and what one of them is. */
export function FigurePanel({
  spot,
  figureId,
}: {
  /** The figure itself, or the part of it that was chosen. */
  spot: string
  figureId: string
}) {
  const { reading, onOpen } = usePanel()
  const figure = reading.get(figureId)
  if (!figure) return null
  const { element, page } = figure
  const [x0, y0, x1, y1] = element.bbox
  const share = (part: Box) => ({
    left: `${(100 * (part[0] - x0)) / (x1 - x0)}%`,
    top: `${(100 * (part[1] - y0)) / (y1 - y0)}%`,
    width: `${(100 * (part[2] - part[0])) / (x1 - x0)}%`,
    height: `${(100 * (part[3] - part[1])) / (y1 - y0)}%`,
  })
  const parts = partsOf(reading, figureId)
  const chosen = parts.find(({ element: one }) => one.id === spot)
  const region = (box: Box) => <PrintedRegion page={page} box={box} />

  return (
    <div data-panel="figure" className="bk-panel">
      <div className="bk-slip">
        <PageRegion
          page={page}
          box={element.bbox}
          alt="الرسمة من صفحة الكتاب"
          className="w-full max-w-120 justify-self-center rounded-[8px]"
        >
          {chosen && (
            <span
              aria-hidden="true"
              className="absolute rounded-[8px] border-2 border-brand bg-brand/12"
              style={share(chosen.element.bbox)}
            />
          )}
        </PageRegion>
        {chosen ? (
          <div>
            <h3 className="app-t14 app-strong app-soft">شو هاي؟</h3>
            {chosen.element.unresolved ? (
              <Unsettled />
            ) : (
              <h4 className="app-strong">
                <RichText
                  text={chosen.name}
                  fallback={region(chosen.element.bbox)}
                />
              </h4>
            )}
            {chosen.element.meaning ? (
              <RichText
                text={chosen.element.meaning}
                fallback={region(chosen.element.bbox)}
              />
            ) : (
              <p className="app-soft">لم يُجهَّز شرح هذا الجزء بعد.</p>
            )}
          </div>
        ) : (
          <p>اختر جزءًا باسمه لتراه على الرسمة.</p>
        )}
        {parts.length > 0 && (
          <ul aria-label={FIGURE_PARTS} className="flex flex-wrap gap-2">
            {parts.map(({ element: { id }, name }) => (
              <li key={id}>
                <button
                  type="button"
                  data-part={elementKey(id)}
                  aria-pressed={id === spot}
                  onClick={() => onOpen([id === spot ? figureId : id])}
                  className="app-choice"
                >
                  <RichText text={name} fallback="جزء من الرسمة" />
                </button>
              </li>
            ))}
          </ul>
        )}
      </div>
    </div>
  )
}
