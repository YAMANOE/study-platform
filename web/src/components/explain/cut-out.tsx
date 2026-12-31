import { useEffect, useState } from "react"

import { imageAt, PageRegion } from "@/components/book/page-image"
import { PrintedTable } from "@/components/book/printed-table"
import { RichText } from "@/components/rich-text"
import type { BookPage, Box } from "@/lib/api"
import { type Placed, type Reading, spoken } from "@/lib/library"
import { cn } from "@/lib/utils"

/** A page's width on the screen, which the pieces cut from it are sized by. */
const PAGE = 1130
/** From this share of the page on, a line of words is too long for the panel. */
const LONG = 0.45

/** Two pieces taller than this stand side by side on a phone. */
const TALL = 125

type Cut = {
  page: BookPage
  box: Box
  right: boolean
  figure?: boolean
  /** Of the choice it is, where the page prints it beside the drawing. */
  letter?: string | null
}

const overlap = (a: Box, b: Box) =>
  Math.max(0, Math.min(a[2], b[2]) - Math.max(a[0], b[0])) *
  Math.max(0, Math.min(a[3], b[3]) - Math.max(a[1], b[1]))

/** What is printed of an element before what stands under it begins. */
function ownPrint(reading: Reading, { element, page }: Placed): Box {
  const [left, top, right, bottom] = element.bbox
  const under = ["question", "solution_step"]
    .flatMap((type) => reading.childrenOf(element.id, type))
    .map(({ element }) => element.bbox[1])
    .filter((from) => from > top + 0.005)
  const end = Math.min(bottom + 0.004, ...under.map((from) => from - 0.008))
  const own: Box = [left - 0.012, top - 0.008, right + 0.012, end]
  // The page's own pieces are cut to their print, without what stands beside it.
  const piece = (page.layout?.parts ?? [])
    .map(({ box }) => ({ box, shared: overlap(box, own) }))
    .sort((a, b) => b.shared - a.shared)[0]
  if (!piece?.shared) return own
  const { box } = piece
  return [
    Math.max(own[0], box[0]),
    // Its label may stand a little higher than its words.
    box[1] > own[1] - 0.02 ? Math.min(own[1], box[1]) : own[1],
    Math.min(own[2], box[2]),
    Math.min(own[3], box[3]),
  ]
}

/** The question on the pages themselves: the words over it, itself, its figures. */
function cutsOf(reading: Reading, id: string): Cut[] {
  // A part that goes on over the page has its question where it begins.
  const parts = reading
    .questions(id)
    .filter(
      ({ element }) =>
        !!element.text && reading.start(element.id) === element.id,
    )
  const printed = [...reading.statement(id), ...parts]
  const cuts: Cut[] = [...new Set(printed)].map((placed) => ({
    page: placed.page,
    box: ownPrint(reading, placed),
    right:
      placed.element.type === "example" ||
      /\p{Script=Arabic}/u.test(placed.element.text ?? ""),
  }))
  const add = (placed: Placed, letter?: string | null) => {
    if (letter || !isIn(cuts, placed))
      cuts.push({
        page: placed.page,
        box: placed.element.bbox,
        right: true,
        figure: true,
        letter,
      })
  }
  for (const figure of reading.figures(id)) add(figure)
  // The choices that are drawings: all of them with their letters, or none.
  const choices = reading
    .childrenOf(id, "option")
    .flatMap(({ element }) =>
      reading
        .shownWith(element.id)
        .map((drawing) => ({ drawing, letter: element.label })),
    )
  if (choices.some(({ drawing }) => !isIn(cuts, drawing)))
    for (const { drawing, letter } of choices) add(drawing, letter)
  return cuts
}

/** Whether a cut of its page shows it already. */
const isIn = (cuts: Cut[], { element, page }: Placed) =>
  cuts.some(
    ({ page: own, box }) =>
      own === page &&
      box[0] <= element.bbox[0] &&
      box[1] <= element.bbox[1] &&
      box[2] >= element.bbox[2] &&
      box[3] >= element.bbox[3],
  )

/** Lighter than this in every colour is the paper and not the print. */
const PAPER = 215

/** The box drawn in to what is printed in it, from the picture itself. */
async function trimmed({ page, box }: Cut): Promise<Box> {
  const image = new Image()
  image.src = imageAt(page, PAGE)
  await image.decode()
  const [x, y] = [box[0] * image.naturalWidth, box[1] * image.naturalHeight]
  const width = Math.round((box[2] - box[0]) * image.naturalWidth)
  const height = Math.round((box[3] - box[1]) * image.naturalHeight)
  const canvas = document.createElement("canvas")
  Object.assign(canvas, { width, height })
  const context = canvas.getContext("2d", { willReadFrequently: true })
  if (!context) return box
  context.drawImage(image, -x, -y)
  const { data } = context.getImageData(0, 0, width, height)
  let [left, top, right, bottom] = [width, height, 0, 0]
  for (let at = 0; at < data.length; at += 4) {
    if (Math.min(data[at], data[at + 1], data[at + 2]) >= PAPER) continue
    const column = (at / 4) % width
    const row = Math.floor(at / 4 / width)
    left = Math.min(left, column)
    right = Math.max(right, column)
    top = Math.min(top, row)
    bottom = Math.max(bottom, row)
  }
  if (right <= left || bottom <= top) return box
  const air = 5
  return [
    Math.max(box[0], (x + left - air) / image.naturalWidth),
    Math.max(box[1], (y + top - air) / image.naturalHeight),
    Math.min(box[2], (x + right + air) / image.naturalWidth),
    Math.min(box[3], (y + bottom + air) / image.naturalHeight),
  ]
}

/**
 * The question, always in view (D180): cut out of the real page and never typed
 * again (D255). Its words are read out, and stand in where no picture comes.
 */
export function CutOut({
  id,
  name,
  reading,
  hidden,
}: {
  id: string
  name: string
  reading: Reading
  /** Without a connection nothing of the book is shown (D122). */
  hidden?: boolean
}) {
  const [cuts, setCuts] = useState<Cut[] | "failed">()
  useEffect(() => {
    let left = false
    const wanted = cutsOf(reading, id)
    Promise.all(
      wanted.map(async (cut) => ({ ...cut, box: await trimmed(cut) })),
    ).then(
      (ready) => !left && setCuts(ready),
      () => !left && setCuts("failed"),
    )
    return () => {
      left = true
    }
  }, [reading, id])

  const text = reading.questionText(id)
  const failed = cuts === "failed" || cuts?.length === 0
  const shown = Array.isArray(cuts) ? cuts : []
  // A table is read at the size of the text, and not as a small picture.
  const tables = reading
    .tables(id)
    .filter((placed) => !isIn(cutsOf(reading, id), placed))
  const heights = shown.map(({ box }) => (box[3] - box[1]) * PAGE * 1.33)
  const pair =
    shown.length === 2 && !shown[1].right && heights[0] + heights[1] > TALL
  return (
    <section
      aria-label="السؤال"
      data-pair={pair || undefined}
      data-question
      data-long={
        tables.length > 0 ||
        shown.some(({ box, figure }) => !figure && box[2] - box[0] > LONG) ||
        undefined
      }
      className={cn("ex-clip", hidden && "ex-clip-hidden")}
    >
      <p className="sr-only">{`من الكتاب، ${spoken(name)}: ${spoken(text)}`}</p>
      {failed && !hidden && (
        <RichText text={text} fallback={spoken(text)} className="ex-typed" />
      )}
      {shown.map(({ page, box, right, figure, letter }, index) => {
        const cut = (
          <div
            key={index}
            aria-hidden="true"
            className={cn(
              "ex-cut",
              right && "ex-cut-right",
              figure && "ex-cut-figure",
            )}
            data-wide={(!figure && box[2] - box[0] > LONG) || undefined}
            style={
              {
                "--w": `${Math.round((box[2] - box[0]) * PAGE)}px`,
              } as object
            }
          >
            <PageRegion
              page={page}
              box={box}
              alt=""
              src={imageAt(page, PAGE)}
            />
          </div>
        )
        return letter ? (
          <div key={index} data-choice={letter} className="ex-cut-choice">
            <b className="app-strong">{letter}</b>
            {cut}
          </div>
        ) : (
          cut
        )
      })}
      {!hidden &&
        shown.some(({ box, figure }) => !figure && box[2] - box[0] > LONG) && (
          <p className="app-t14 app-soft ex-sideways">
            السؤال أعرض من الشاشة. اسحبه لتشوف باقيه.
          </p>
        )}
      {!hidden &&
        tables.map((placed) => (
          <PrintedTable key={placed.element.id} placed={placed} />
        ))}
    </section>
  )
}
