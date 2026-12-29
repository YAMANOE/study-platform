import { useEffect, useRef } from "react"

/**
 * How far above and below the cut a colour must go on to be the paper's, as a
 * part of the scan's width: 14 pixels of a full one. Less than this and the tip
 * of an ornament counts too.
 */
const AROUND = 14 / 1241
/** Channels of one colour differ by less, in a scan. */
const SAME = 28

/**
 * The paper of the page going on through an opening: the colour of a box and
 * the lines of a frame are drawn on, so the box does not fall into pieces.
 * Nothing printed is repeated: only what stands the same above, on and below
 * the cut is the paper's.
 */
export function StripPaper({
  scan,
  cut,
  left,
  right,
}: {
  /** The page's own image, once it is here. */
  scan?: HTMLImageElement
  /** Fractions of the page. */
  cut: number
  left: number
  right: number
}) {
  const canvas = useRef<HTMLCanvasElement>(null)
  useEffect(() => {
    const node = canvas.current
    const pen = node?.getContext("2d", { willReadFrequently: true })
    if (!node || !pen || !scan) return
    const from = Math.round(left * scan.naturalWidth)
    const width = Math.round(right * scan.naturalWidth) - from
    const middle = Math.round(cut * scan.naturalHeight)
    if (width < 1) return
    const around = Math.max(Math.round(AROUND * scan.naturalWidth), 1)
    const rows = 2 * around + 1
    node.width = width
    node.height = rows
    pen.drawImage(scan, from, middle - around, width, rows, 0, 0, width, rows)
    const { data } = pen.getImageData(0, 0, width, rows)
    const at = (x: number, y: number) => 4 * (y * width + x)
    const steady = (x: number) =>
      [0, rows - 1].every((y) =>
        [0, 1, 2].every(
          (channel) =>
            Math.abs(data[at(x, y) + channel] - data[at(x, around) + channel]) <
            SAME,
        ),
      )
    const line = pen.createImageData(width, 1)
    let paper = Array.from({ length: width }, (_, x) => x).find(steady)
    if (paper === undefined) return
    for (let x = 0; x < width; x++) {
      if (steady(x)) paper = x
      const source = at(paper, around)
      line.data.set(data.subarray(source, source + 4), 4 * x)
    }
    node.height = 1
    pen.putImageData(line, 0, 0)
  }, [scan, cut, left, right])
  return (
    <canvas
      ref={canvas}
      data-strip-paper
      className="absolute inset-0 size-full"
    />
  )
}
