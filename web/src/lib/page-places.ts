import {
  type Example,
  isWithin,
  type ReaderPage,
  type Unit,
} from "@/lib/reader-page"

/**
 * Where the keys of the open book stand (board J96): in the blank paper nearest
 * to what they belong to, and never on print. Where the print is, is read from
 * the picture itself, once for a page.
 */

/** Sums of the dark cells of a page over and left of each cell. */
type Sums = { columns: number; rows: number; sums: Int32Array }
export type Ink = {
  /** Anything darker than a pale tint. */
  print: Sums
  /** Only where the picture changes: an even light colour counts as blank. */
  edges: Sums
}

/** Across a page. About a pixel of the open book, and a hair of it at least. */
const COLUMNS = 620
const DARK = 205
const EDGE = 28
/** No words of ours can be read on a colour darker than this. */
const DEEP = 120

/** `level(x, y)` is the darkest of a pixel's three colours, from 0 to 255. */
export function inkOf(
  width: number,
  height: number,
  level: (at: number) => number,
): Ink {
  const columns = Math.min(COLUMNS, width)
  const rows = Math.round((height * columns) / width)
  const least = new Uint8Array(columns * rows).fill(255)
  const most = new Uint8Array(columns * rows)
  const column = new Uint16Array(width)
  for (let x = 0; x < width; x += 1)
    column[x] = Math.floor((x * columns) / width)
  for (let y = 0, at = 0; y < height; y += 1) {
    const row = Math.min(rows - 1, Math.floor((y * rows) / height)) * columns
    for (let x = 0; x < width; x += 1, at += 1) {
      const value = level(at)
      const cell = row + column[x]
      if (value < least[cell]) least[cell] = value
      if (value > most[cell]) most[cell] = value
    }
  }
  const sum = (dark: (cell: number, x: number, y: number) => boolean): Sums => {
    const sums = new Int32Array((columns + 1) * (rows + 1))
    for (let y = 0; y < rows; y += 1) {
      let line = 0
      for (let x = 0; x < columns; x += 1) {
        if (dark(y * columns + x, x, y)) line += 1
        sums[(y + 1) * (columns + 1) + x + 1] =
          sums[y * (columns + 1) + x + 1] + line
      }
    }
    return { columns, rows, sums }
  }
  return {
    print: sum((cell) => least[cell] < DARK),
    edges: sum(
      (cell, x, y) =>
        least[cell] < DEEP ||
        most[cell] - least[cell] > EDGE ||
        (x > 0 && Math.abs(least[cell] - least[cell - 1]) > EDGE) ||
        (y > 0 && Math.abs(least[cell] - least[cell - columns]) > EDGE),
    ),
  }
}

/** Left, top, right, bottom, in cells. */
type Cells = [number, number, number, number]

const dark = ({ columns, sums }: Sums, [x0, y0, x1, y1]: Cells) =>
  sums[y1 * (columns + 1) + x1] -
  sums[y0 * (columns + 1) + x1] -
  sums[y1 * (columns + 1) + x0] +
  sums[y0 * (columns + 1) + x0]

/**
 * How a group of keys is drawn: in words, in short words, as pictures in a
 * line, a square or a column, or on two or three lines.
 */
export type Form =
  "words" | "short" | "icons" | "square" | "column" | "two" | "three"

/** Parts of the page's width and height; `y` is the middle. */
export type Spot = {
  x: number
  y: number
  w: number
  form: Form
  /** Too far from its question to say whose it is: its number comes along. */
  named?: boolean
}

export type Places = {
  start: Record<string, Spot>
  goneOn: Record<string, Spot>
  goesOn: Record<string, Spot>
  /** One group, or one for each part of it: two keys, the book's question, the lesson. */
  end: Record<string, Spot[]>
  /** One group, or its doors and its help apart where the page is crowded. */
  units: Record<string, Spot[]>
  /** «توقفت هنا» */
  stay?: Spot
  /** How often print had to be crossed at last: 0 on all but a few pages. */
  crossed: number
}

/** The two sizes of a page on a computer, by the narrowest it is shown. */
export type Size = "open" | "large"
const NARROWEST = { open: 552, large: 856 }

type Want = [form: Form, width: number, height: number]
const FOUR: Record<Size, Want[]> = {
  open: [["icons", 110, 24]],
  large: [
    ["words", 306, 30],
    ["short", 218, 30],
    ["icons", 124, 30],
  ],
}
const TWO: Record<Size, Want[]> = {
  open: [["icons", 54, 24]],
  large: [
    ["words", 168, 28],
    ["icons", 60, 28],
  ],
}
const LAST: Record<Size, Want[]> = {
  open: [
    ["square", 56, 50],
    ["column", 28, 102],
    ["icons", 110, 24],
  ],
  large: [
    ["square", 62, 62],
    ["column", 30, 126],
    ["icons", 124, 30],
  ],
}

const PAIRS: Record<Size, [Want, Want]> = {
  open: [
    ["icons", 54, 24],
    ["column", 26, 52],
  ],
  large: [
    ["icons", 60, 28],
    ["column", 30, 62],
  ],
}

/** The width of a key with these words, in pixels. */
export type Measure = (words: string) => number

export const END = {
  cover: "ادرسه لحالك",
  /** In its place, while the steps are covered. */
  uncover: "أظهر حلّ الكتاب",
  sheet: "حلّ لحالك",
  check: (label: string) => `جرّب «${label}»`,
  after: "كمّل الدرس",
}
const GAP = 4
/** Room for «19» before its keys. */
const NAME = 28
/** In cells of the page: about as many pixels of the open book. */
const NEAR = 12

/** The widths of an example's last keys, as they stand together. */
export function endWidths({ units, check }: Example, measure: Measure) {
  const steps = units.some((unit) => unit.steps.length > 0)
  const cover = Math.max(measure(END.cover), measure(END.uncover))
  const pair = measure(END.sheet) + (steps ? cover + GAP : 0)
  const own = check ? measure(END.check(check.label ?? "")) : 0
  return { pair, check: own, after: measure(END.after) }
}

export function placesOf(
  ink: Ink,
  page: ReaderPage,
  size: Size,
  measure: Measure,
  stay?: string,
): Places {
  const { columns: W, rows: H } = ink.print
  const scale = W / NARROWEST[size]
  const used: Cells[] = []
  const places: Places = {
    start: {},
    goneOn: {},
    goesOn: {},
    end: {},
    units: {},
    crossed: 0,
  }
  const cells = ({ box: [x0, y0, x1, y1] }: Unit): Cells => [
    x0 * W,
    y0 * H,
    x1 * W,
    y1 * H,
  ]
  const questions = page.units.filter(({ example }) => !example)

  /**
   * The nearest free place to the left edge `x` and the middle `y`, no further
   * than `across` and `down`; with a unit, nearer to it than to any other.
   */
  const find = (
    [, width, height]: Want,
    x: number,
    y: number,
    across: number,
    down: number,
    { unit, paper = ink.print }: { unit?: Unit; paper?: Sums } = {},
  ) => {
    const w = Math.ceil(width * scale)
    const h = Math.ceil(height * scale)
    const spanX = Math.floor((across * W) / 2)
    const spanY = Math.floor(down * H)
    const own = unit && cells(unit)
    const others = unit
      ? questions.filter((one) => one !== unit).map(cells)
      : []
    const left = Math.round(x * W)
    const middle = Math.round(y * H - h / 2)
    let best: Cells | undefined
    let least = Number.POSITIVE_INFINITY
    for (let i = 0; i <= 2 * spanY; i += 1) {
      const dy = i % 2 ? (i + 1) / 2 : -i / 2
      const far = dy * dy * 2
      if (far >= least) break
      const top = middle + dy
      if (top < 1 || top + h > 0.96 * H) continue
      for (let j = 0; j <= 2 * spanX; j += 1) {
        const dx = 2 * (j % 2 ? (j + 1) / 2 : -j / 2)
        const away = far + dx * dx * 0.3
        if (away >= least) break
        const from = left + dx
        if (from < 0.008 * W || from + w > 0.992 * W) continue
        const box: Cells = [from, top, from + w, top + h]
        // A hair of white around it: the browser rounds where it stands.
        if (dark(paper, [from - 1, top - 1, from + w + 1, top + h + 1]))
          continue
        if (used.some((one) => meet(box, one))) continue
        if (own) {
          const gap = distance(box, own)
          if (others.some((one) => distance(box, one) < gap)) continue
        }
        least = away
        best = box
      }
    }
    return best
  }
  const spot = (form: Form, [x0, y0, x1, y1]: Cells): Spot => ({
    x: x0 / W,
    y: (y0 + y1) / 2 / H,
    w: (x1 - x0) / W,
    form,
  })
  const put = (form: Form, box: Cells) => {
    used.push(box)
    return spot(form, box)
  }
  /** Every key is shown (D257): further off, then on an even colour. */
  const anywhere = (wants: Want[], x: number, y: number) => {
    for (const [down, paper] of [
      [0.12, ink.print],
      [0.12, ink.edges],
      [0.9, ink.print],
      [0.9, ink.edges],
    ] as const)
      for (const want of wants) {
        const box = find(want, x, y, 0.95, down, { paper })
        if (box) return put(want[0], box)
      }
    places.crossed += 1
    const [form, width, height] = wants[wants.length - 1]
    const w = Math.ceil(width * scale)
    const h = Math.ceil(height * scale)
    const from = Math.min(Math.max(x * W, 0.01 * W), 0.99 * W - w)
    const top = Math.min(Math.max(y * H - h / 2, 2), 0.95 * H - h)
    return put(form, [from, top, from + w, top + h])
  }

  for (const example of page.examples) {
    const { id, units } = example
    const [first] = units
    const last = units[units.length - 1]
    const tall = size === "open" ? 26 : 28
    if (!example.from) {
      const want: Want = ["words", size === "open" ? 158 : 168, tall]
      const box = find(want, 0.3, example.top + 0.012, 0.33, 0.05)
      places.start[id] = box
        ? put("words", box)
        : anywhere(
            [want, ["icons", size === "open" ? 54 : 60, tall]],
            0.3,
            example.top,
          )
    } else {
      const y = first.box[1] - 0.02
      const words = measure(`تتمة ${example.label}`) + 158
      const wide = find(["words", words, 26], 0.22, y, 0.3, 0.09)
      places.goneOn[id] = wide
        ? put("words", wide)
        : anywhere([["short", 150, 26]], 0.4, y)
    }
    for (const unit of units) {
      if (unit.tail || (unit === first && !example.from)) continue
      const column: Want =
        size === "open" ? ["column", 26, 52] : ["column", 30, 62]
      const box = find(
        column,
        size === "open" ? 0.012 : 0.02,
        unit.box[1] + 0.022,
        0.05,
        0.03,
      )
      places.units[unit.id] = [
        box
          ? put("column", box)
          : anywhere(
              [column, TWO[size][TWO[size].length - 1]],
              0.05,
              unit.box[1],
            ),
      ]
    }
    if (example.to) {
      const want: Want = ["words", 136, 24]
      const y = Math.min(last.box[3] + 0.014, 0.94)
      const box = find(want, 0.1, y, 0.5, 0.05)
      places.goesOn[id] = box ? put("words", box) : anywhere([want], 0.1, y)
    } else places.end[id] = endOf(example)
  }

  function endOf(example: Example): Spot[] {
    const own = endWidths(example, measure)
    const y = example.units[example.units.length - 1].box[3]
    const line = size === "open" ? 26 : 28
    const all = own.pair + own.check + own.after + GAP * (own.check ? 2 : 1)
    const one: Want = ["words", all, line]
    const two: Want = [
      "two",
      Math.max(own.pair, own.check + own.after + (own.check ? GAP : 0)),
      2 * line + 4,
    ]
    const three: Want = [
      "three",
      Math.max(own.pair, own.check, own.after),
      3 * line + 6,
    ]
    const several = own.check ? [two, three] : [two]
    const tries: [Want, number, number, number, number][] = [
      [one, 0.08, y + 0.022, 0.4, 0.035],
      [two, 0.08, y + 0.03, 0.7, 0.06],
      ...several.map((want): [Want, number, number, number, number] => [
        want,
        0.08,
        y + 0.03,
        0.9,
        0.1,
      ]),
      [two, 0.3, y, 0.9, 0.16],
    ]
    for (const [want, x, at, across, down] of tries) {
      const box = find(want, x, at, across, down)
      if (box) return [put(want[0], box)]
    }
    // In pieces, each where there is room.
    return [own.pair, own.check, own.after].flatMap((width) =>
      width ? [anywhere([["words", width, line]], 0.08, y + 0.01)] : [],
    )
  }

  /** The keys of a row stand alike: all under, all above, or all beside. */
  for (const row of page.rows) {
    const units = row.filter(({ example, tail }) => !example && !tail)
    if (units.length === 0) continue
    const wants = (unit: Unit) => (unit.solved ? FOUR : TWO)[size]
    const together = () => {
      for (const at of [0, 1, 2])
        for (const side of ["below", "above", "beside"] as const) {
          const from = used.length
          const got: [Unit, Form, Cells][] = []
          for (const unit of units) {
            const own = wants(unit)
            const want = own[Math.min(at, own.length - 1)]
            const w = (want[1] * scale) / W
            const h = (want[2] * scale) / H
            const [x0, y0, x1, y1] = unit.box
            const x =
              side === "beside"
                ? unit.rtl
                  ? x0 - w - 0.006
                  : x1 + 0.012
                : unit.rtl
                  ? x1 - w
                  : x0
            const y =
              side === "below"
                ? y1 + h / 2 + 0.002
                : side === "above"
                  ? y0 - h / 2 - 0.002
                  : (y0 + y1) / 2
            const box = find(want, x, y, 0.04, 0.012, { unit })
            if (!box) break
            used.push(box)
            got.push([unit, want[0], box])
          }
          if (got.length === units.length) return got
          used.length = from
        }
      return undefined
    }
    const row1 = together()
    if (row1) {
      for (const [unit, form, box] of row1)
        places.units[unit.id] = [spot(form, box)]
      continue
    }
    for (const unit of units) places.units[unit.id] = alone(unit, wants(unit))
  }

  function alone(unit: Unit, wants: Want[]): Spot[] {
    const [x0, y0, x1, y1] = unit.box
    const own = cells(unit)
    /** So near that nobody asks whose it is. */
    const near = (box?: Cells) => box && distance(box, own) <= NEAR
    for (const want of wants) {
      const x = unit.rtl ? x1 - (want[1] * scale) / W : x0
      const box = find(want, x, y1 + 0.015, 0.3, 0.05, { unit })
      if (box && near(box)) return [put(want[0], box)]
    }
    const others = unit.solved ? LAST[size] : []
    for (const want of others) {
      const w = (want[1] * scale) / W
      const sides = [x0 - w - (unit.rtl ? 0 : 0.01), x1 + 0.01]
      for (const x of sides) {
        const box = find(want, x, (y0 + y1) / 2, 0.2, 0.05, { unit })
        if (box && near(box)) return [put(want[0], box)]
      }
    }
    if (unit.solved) {
      // Two and two, each pair where there is room for it.
      const from = used.length
      const pairs: Spot[] = []
      for (const part of [0, 1]) {
        const [line, column] = PAIRS[size]
        const x = x0 + (part * (line[1] + 2) * scale) / W
        const box = [
          find(line, x, y1 + 0.015, 0.4, 0.05, { unit }),
          find(column, x1 + 0.01, (y0 + y1) / 2, 0.3, 0.05, { unit }),
          find(column, x0 - 0.05, (y0 + y1) / 2, 0.2, 0.05, { unit }),
        ].find(near)
        if (!box) break
        const tall = box[3] - box[1] > box[2] - box[0]
        pairs.push(put(tall ? "column" : "icons", box))
      }
      if (pairs.length === 2) return pairs
      used.length = from
    }
    // Further off its number comes along: beside keys in a line, or over them.
    const named = [...wants.slice(-1), ...others].map(
      ([form, width, height]): Want =>
        form === "square" || form === "column"
          ? [form, width, height + NAME]
          : [form, width + NAME, height],
    )
    return [{ ...anywhere(named, x0, y1), named: true }]
  }

  const kept = stay && page.units.find(({ id }) => isWithin(id, stay))
  if (kept) {
    const want: Want = ["words", 78, 22]
    const box =
      find(want, kept.box[0], kept.box[1] - 0.012, 0.6, 0.04) ??
      find(want, kept.box[0], kept.box[3], 0.9, 0.1)
    if (box) places.stay = put("words", box)
  }
  return places
}

const meet = (a: Cells, b: Cells) =>
  a[0] < b[2] + 2 && b[0] < a[2] + 2 && a[1] < b[3] + 2 && b[1] < a[3] + 2

const distance = (a: Cells, b: Cells) =>
  Math.max(b[0] - a[2], a[0] - b[2], 0) + Math.max(b[1] - a[3], a[1] - b[3], 0)

/**
 * The blank row over the first line of an example, for a phone, where the page
 * opens for its keys. The side of a frame may cross it.
 */
export function blankOver({ print }: Ink, top: number) {
  const { columns: W, rows: H } = print
  const from = Math.max(0, Math.floor((top - 0.07) * H))
  const to = Math.min(H, Math.floor((top + 0.006) * H))
  // The upright lines of a frame: dark all the way down beside the title.
  const end = Math.min(H, to + Math.floor(0.05 * H))
  const frame = new Set<number>()
  for (let x = 0; x < W; x += 1)
    if (dark(print, [x, to, x + 1, end]) > 0.75 * (end - to))
      for (const near of [x - 1, x, x + 1]) frame.add(near)
  const blank = (y: number) => {
    if (dark(print, [0, y, W, y + 1]) === 0) return true
    for (let x = 0; x < W; x += 1)
      if (!frame.has(x) && dark(print, [x, y, x + 1, y + 1])) return false
    return true
  }
  let last: [number, number] | undefined
  for (let y = to - 1; y >= from; y -= 1) {
    if (blank(y)) last = [y, last ? last[1] : y + 1]
    else if (last) {
      if (last[1] - last[0] >= 2) break
      last = undefined
    }
  }
  return last && last[1] - last[0] >= 2
    ? ([last[0] / H, last[1] / H] as [number, number])
    : undefined
}
