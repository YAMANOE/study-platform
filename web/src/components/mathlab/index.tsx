// MathLab (the plan calls it «ورقة الحل», D104 to D112, D253).
// This file fixes the interface between the book page and the sheet.
// The sheet's inside is built separately; keep these exported names and props stable.

export type SheetLine = {
  /** Stable id of the explanation step this line came from. */
  id: string
  /** Text with maths inside $...$ as LaTeX, exactly as the page API gives it. */
  text: string
  /** The reason said or printed beside the step, when there is one. */
  reason?: string | null
}

export type SheetStroke = {
  /** Points in sheet coordinates: x and y are fractions of the sheet width, p is pressure 0 to 1. */
  points: { x: number; y: number; p: number }[]
  tool: "pen" | "eraser"
}

export type SheetDraft = {
  /** Server revision this draft is based on; 0 for a draft never saved. */
  revision: number
  strokes: SheetStroke[]
  /** Lines the student typed, LaTeX or plain text. */
  typed: string[]
}

export type SolutionSheetProps = {
  /** The activity this sheet belongs to, for example "MT12_SE1/p104/ex1.q1". */
  activityId: string
  /** The question text (LaTeX inside $...$), shown at the top and never editable. */
  question: string
  /**
   * What was written on the board until the student paused the explanation (D104).
   * Empty when the student opened the sheet directly: then the sheet is clean (D180).
   */
  prefill: SheetLine[]
  /** A saved draft to restore, or null. */
  draft: SheetDraft | null
  /** Called (debounced by the sheet) whenever the student's own work changes. */
  onChange: (draft: SheetDraft) => void
  /** "saved" | "saving" | "failed": the sheet shows it truthfully and never claims an unconfirmed save. */
  saveState: "idle" | "saving" | "saved" | "failed"
}

export function SolutionSheet(_props: SolutionSheetProps) {
  return null
}
