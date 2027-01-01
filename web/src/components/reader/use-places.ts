import { useEffect, useState } from "react"

import type { BlankRows, BookPage } from "@/lib/api"
import {
  blankOver,
  type Ink,
  inkOf,
  type Places,
  placesOf,
  type Size,
} from "@/lib/page-places"
import type { ReaderPage } from "@/lib/reader-page"

/** Where the keys of a page stand: on a computer, or what a phone needs of it. */
export type Found = {
  places?: Places
  over: Record<string, BlankRows | undefined>
}

/** Worked out once for a page as long as the book is open. */
const known = new Map<string, Found>()
const KEPT = 120

/** The keys are as wide as their words, and the words wait for the font. */
let pen: CanvasRenderingContext2D | null | undefined
function measure(words: string) {
  pen ??= document.createElement("canvas").getContext("2d")
  if (!pen) return words.length * 7 + 20
  pen.font = '500 14px "IBM Plex Sans Arabic"'
  return Math.ceil(pen.measureText(words).width) + 20
}

function inkFrom(image: HTMLImageElement, page: BookPage): Ink {
  const width = Math.min(image.naturalWidth, page.width)
  const height = Math.round((width * page.height) / page.width)
  try {
    const canvas = document.createElement("canvas")
    canvas.width = width
    canvas.height = height
    const drawing = canvas.getContext("2d", { willReadFrequently: true })
    if (!drawing) throw new Error("no canvas")
    drawing.drawImage(image, 0, 0, width, height)
    const { data } = drawing.getImageData(0, 0, width, height)
    return inkOf(width, height, (at) => {
      const from = at * 4
      return Math.min(data[from], data[from + 1], data[from + 2])
    })
  } catch {
    // A browser that keeps its pictures to itself: the boxes of what is printed.
    return fromBoxes(page)
  }
}

function fromBoxes(page: BookPage): Ink {
  const width = 620
  const height = Math.round((width * page.height) / page.width)
  const level = new Uint8Array(width * height).fill(255)
  const parents = new Set(page.elements.map(({ parent_id }) => parent_id))
  for (const { id, type, bbox } of page.elements) {
    if (parents.has(id) && type !== "figure") continue
    const [x0, y0, x1, y1] = bbox
    for (let y = Math.floor(y0 * height); y < y1 * height; y += 1)
      level.fill(
        0,
        y * width + Math.floor(x0 * width),
        y * width + Math.ceil(x1 * width),
      )
  }
  return inkOf(width, height, (at) => level[at])
}

/** `image` once it has come. Of a page not open yet, when there is time. */
export function usePlaces(
  page: BookPage | undefined,
  model: ReaderPage | undefined,
  image: HTMLImageElement | undefined,
  size: Size | "phone",
  stay: string | undefined,
  hurry: boolean,
): Found | undefined {
  const key =
    page &&
    model &&
    [
      page.book_id,
      page.page,
      size,
      stay,
      model.units.map(({ solved }) => +solved).join(""),
      model.examples.map(({ check, to }) => `${check?.id} ${to?.id}`).join(),
    ].join("/")
  const [found, setFound] = useState<{ key: string; found: Found }>()

  useEffect(() => {
    if (!key || !page || !model || !image || known.has(key)) return
    let left = false
    const work = () => {
      if (left || known.has(key)) return
      const ink = model.units.length > 0 ? inkFrom(image, page) : undefined
      const own: Found = {
        places:
          ink && size !== "phone"
            ? placesOf(ink, model, size, measure, stay)
            : undefined,
        over: Object.fromEntries(
          ink && size === "phone"
            ? model.examples.map(({ id, top }) => [id, blankOver(ink, top)])
            : [],
        ),
      }
      known.set(key, own)
      if (known.size > KEPT)
        known.delete(known.keys().next().value as string)
      setFound({ key, found: own })
    }
    let idle = 0
    document.fonts.load('500 14px "IBM Plex Sans Arabic"', "أ").finally(() => {
      if (left) return
      if (hurry || !window.requestIdleCallback) work()
      else idle = window.requestIdleCallback(work, { timeout: 1500 })
    })
    return () => {
      left = true
      if (idle) window.cancelIdleCallback(idle)
    }
  }, [key, page, model, image, size, stay, hurry])

  if (!key) return undefined
  return known.get(key) ?? (found?.key === key ? found.found : undefined)
}
