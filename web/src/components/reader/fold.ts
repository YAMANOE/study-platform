/**
 * The sheet in the student's hand (board J96). The paper folds along the line
 * half way between the place he took, `taken`, and the place where he holds it
 * now, `held`. What is past the line is laid over, and that is the real next
 * page, turned. Only matrices come out of here: the browser moves pictures
 * that are drawn already, and nothing is laid out or drawn again on the way.
 *
 * The book is an Arabic one. Going forward, the left page is taken at its outer
 * edge, x = 0, and laid over the spine, x = width, to the right.
 */
export type Point = [x: number, y: number]
/** As in CSS: x' = ax + cy + e, y' = bx + dy + f. */
export type Matrix = [number, number, number, number, number, number]

export type Sheet = {
  width: number
  height: number
  /** Where its page stands across the open book. */
  slot: number
  forward: boolean
  /** On its outer edge. */
  taken: Point
}

const times = (
  [a, b, c, d, e, f]: Matrix,
  [g, h, i, j, k, l]: Matrix,
): Matrix => [
  a * g + c * h,
  b * g + d * h,
  a * i + c * j,
  b * i + d * j,
  a * k + c * l + e,
  b * k + d * l + f,
]
const moved = (x: number, y: number): Matrix => [1, 0, 0, 1, x, y]

/** The side of the square that cuts along the fold. */
export const cutSize = ({ width, height }: Sheet) =>
  Math.ceil(2 * (width + height))

/** Paper does not stretch: nothing on it gets further from the spine. */
export function reach(sheet: Sheet, [x, y]: Point): Point {
  const { width, height, forward, taken } = sheet
  const spine = forward ? width : 0
  let held: Point = [x, y]
  for (let pass = 0; pass < 3; pass += 1)
    for (const end of [0, height]) {
      const most = Math.hypot(taken[0] - spine, taken[1] - end)
      const far = Math.hypot(held[0] - spine, held[1] - end)
      if (far > most)
        held = [
          spine + ((held[0] - spine) * most) / far,
          end + ((held[1] - end) * most) / far,
        ]
    }
  const way = forward ? 1 : -1
  if ((held[0] - taken[0]) * way < 1) held[0] = taken[0] + way
  return held
}

export function fold(sheet: Sheet, held: Point) {
  const { width, height, slot, forward, taken } = sheet
  const size = cutSize(sheet)
  const [dx, dy] = [held[0] - taken[0], held[1] - taken[1]]
  const pulled = Math.hypot(dx, dy)
  /** Across the fold, to the side where the paper still lies. */
  const [nx, ny] = [dx / pulled, dy / pulled]
  const [mx, my] = [(taken[0] + held[0]) / 2, (taken[1] + held[1]) / 2]

  // A square with one side along the fold. What is in it is moved back by as
  // much, so the page stands still while the square cuts it.
  const cut: Matrix = [
    nx,
    ny,
    -ny,
    nx,
    mx + slot + (ny * size) / 2,
    my - (nx * size) / 2,
  ]
  const back: Matrix = [
    nx,
    -ny,
    ny,
    nx,
    -(nx * cut[4] + ny * cut[5]),
    -(-ny * cut[4] + nx * cut[5]),
  ]
  // The back of the sheet: turned over, and laid across the fold.
  const along = 2 * (mx * nx + my * ny)
  const over: Matrix = [
    2 * nx * nx - 1,
    2 * nx * ny,
    -2 * nx * ny,
    1 - 2 * ny * ny,
    (1 - 2 * nx * nx) * width + along * nx,
    -2 * nx * ny * width + along * ny,
  ]
  const part = Math.min(1, Math.abs(dx) / (2 * width))
  /** The paper stands highest half way. */
  const lifted = Math.sin(part * Math.PI)
  const shadow = 0.5 + 0.9 * lifted
  const curl = Math.min(1, Math.max(24, pulled / 2) / (width * 0.42))
  return {
    cut,
    /** Of the page that is taken, inside the cut. */
    page: times(back, moved(slot, 0)),
    /** Of the page on its back, inside the same cut. */
    back: times(back, times(moved(slot, 0), over)),
    /** Of the shadow on the page under it, from the fold outwards. */
    shadow: [
      -nx * shadow,
      -ny * shadow,
      -ny,
      nx,
      mx + (ny * size) / 2,
      my - (nx * size) / 2,
    ] as Matrix,
    dark: 0.35 + 0.65 * lifted,
    /** Of the light along the fold, on the back itself. */
    light: [
      nx * curl,
      -ny * curl,
      ny,
      nx,
      width - mx - (ny * size) / 2,
      my - (nx * size) / 2,
    ] as Matrix,
    /** How much of the way it has gone, from 0 to 1. */
    part,
    lifted,
    forward,
    height,
  }
}

export const css = (matrix: Matrix) =>
  `matrix(${matrix.map((one) => +one.toFixed(4)).join()})`
