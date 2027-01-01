/** The drifting lines of the side panel (board J99), drawn once. */

const digits = (value: number) => +value.toFixed(2)

/** A curve through its points that never goes above or below them. */
export function curve(points: [x: number, y: number][]) {
  const last = points.length - 1
  if (last < 1) return `M${points[0]?.map(digits).join(" ") ?? "0 0"}`
  const slopes = points
    .slice(1)
    .map(([x, y], i) => (y - points[i][1]) / (x - points[i][0]))
  const at = points.map((_, i) => {
    if (i === 0) return slopes[0]
    if (i === last) return slopes[last - 1]
    const [before, after] = [slopes[i - 1], slopes[i]]
    return before * after <= 0 ? 0 : (2 * before * after) / (before + after)
  })
  let path = `M${digits(points[0][0])} ${digits(points[0][1])}`
  for (let i = 0; i < last; i++) {
    const [[x0, y0], [x1, y1]] = [points[i], points[i + 1]]
    const third = (x1 - x0) / 3
    path += `C${[
      [x0 + third, y0 + at[i] * third],
      [x1 - third, y1 - at[i + 1] * third],
      [x1, y1],
    ]
      .map((pair) => pair.map(digits).join(" "))
      .join(" ")}`
  }
  return path
}

/** Two periods wide, so that a slide of one period has no seam. */
function lines(period: number, height: (x: number, line: number) => number) {
  const width = 2 * period
  return Array.from({ length: 7 }, (_, line) =>
    curve(
      Array.from({ length: (width / period) * 12 + 1 }, (_, k) => [
        (k * period) / 12,
        height((k / 12) * 2 * Math.PI, line),
      ]),
    ),
  )
}

const SHEETS = [
  {
    width: 480,
    paths: lines(
      240,
      (x, i) =>
        120 +
        i * 11 +
        Math.sin(x + i * 0.16) * (44 - i * 3) +
        Math.sin(2 * x + i * 0.3) * 10,
    ),
  },
  {
    width: 640,
    paths: lines(
      320,
      (x, i) => 150 + i * 9 + Math.sin(x - i * 0.2) * (20 + i * 4),
    ),
  },
]

export const Waves = () => (
  <div aria-hidden="true" className="fr-waves">
    {SHEETS.map(({ width, paths }) => (
      <svg
        key={width}
        aria-hidden="true"
        width={width}
        height="250"
        viewBox={`0 0 ${width} 250`}
      >
        {paths.map((d) => (
          <path key={d} d={d} />
        ))}
      </svg>
    ))}
  </div>
)

/** The same lines, standing still on the card that leads a page. */
export const Lines = () => (
  <svg
    aria-hidden="true"
    viewBox="0 0 600 260"
    preserveAspectRatio="xMidYMid slice"
    className="hm-art"
  >
    {Array.from({ length: 7 }, (_, i) => (
      <path
        key={i}
        d={`M-20 ${210 - i * 9}C90 ${200 - i * 8} 120 ${40 + i * 16} 230 ${60 + i * 14}S360 ${230 - i * 4} 440 ${150 - i * 2} 540 ${20 + i * 12} 640 ${50 + i * 10}`}
      />
    ))}
  </svg>
)
