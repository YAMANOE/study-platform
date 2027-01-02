/**
 * What each entry of the lesson's end opens, drawn small in one ink. The one
 * for «اختبر نفسك» is not drawn: it is the book's own box.
 */
const LOOK: Record<string, [className: string, d: string][]> = {
  summary: [
    ["a", "M18 14H78M46 24H78"],
    ["b", "M14 34H82V48H14z"],
    ["c", "M26 41H70"],
    ["a", "M18 58H78"],
  ],
  map: [
    ["d", "M64 36C52 36 54 14 40 14M64 36H40M64 36C52 36 54 58 40 58"],
    ["e", "M62 28H86V44H62z"],
    ["b", "M14 8H40V20H14zM14 30H40V42H14zM14 52H40V64H14z"],
  ],
  exam: [
    ["a", "M22 16H78M22 50H78"],
    ["o", "M67 34a5 5 0 1 0 10 0a5 5 0 1 0-10 0"],
    ["o", "M47 34a5 5 0 1 0 10 0a5 5 0 1 0-10 0"],
    ["e", "M27 34a5 5 0 1 0 10 0a5 5 0 1 0-10 0"],
    ["o", "M67 62a5 5 0 1 0 10 0a5 5 0 1 0-10 0"],
    ["o", "M47 62a5 5 0 1 0 10 0a5 5 0 1 0-10 0"],
    ["o", "M27 62a5 5 0 1 0 10 0a5 5 0 1 0-10 0"],
  ],
  years: [
    ["c", "M72 12H80M72 27H80M72 42H80M72 57H80"],
    ["a", "M52 12H64M40 27H64M28 42H64M14 57H64"],
  ],
}

export function DoorPicture({ name }: { name: string }) {
  return (
    <svg viewBox="0 0 96 72" aria-hidden="true">
      {(LOOK[name] ?? []).map(([look, d]) => (
        <path key={d} className={`sj-ink-${look}`} d={d} />
      ))}
    </svg>
  )
}
