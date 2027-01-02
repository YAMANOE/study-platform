// MathLab: the free board (the plan calls it «ورقة الحل», D104 to D112, D268).
// This file fixes the interface between the page of the book and the board. The
// inside is in sheet.tsx, and what is under the pen in surface.ts.

import type { ReactNode } from "react"

import type { Correction, Solution } from "@/lib/api"

export type { SheetStroke } from "@/lib/api"

import type { SheetStroke } from "@/lib/api"

export type SheetLine = {
  /** Stable id of the explanation step this line came from. */
  id: string
  /** Text with maths inside $...$ as LaTeX, exactly as the page API gives it. */
  text: string
  /** The reason said or printed beside the step, when there is one. */
  reason?: string | null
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
  /** The kind of thing it is and its number: «مثال 1». */
  kind: string
  /** «الفرع 3، صفحة 105». */
  place: string
  /** «ارجع إلى صفحة 105». */
  backName: string
  onClose: () => void
  /** The question text (LaTeX inside $...$), shown at the top and never editable. */
  question: string
  /** In place of the typeset text: what may only be shown as it is printed. */
  picture?: ReactNode
  /** The drawings and tables of the question, under its text. */
  drawings?: ReactNode
  /**
   * What was written on the board until the student paused the explanation (D104).
   * Empty when the student opened the sheet directly: then the sheet is clean (D180).
   */
  prefill: SheetLine[]
  /** The step he stopped the explanation at, and how many there are. */
  stopped?: { step: number; of: number }
  /** The way to the explanation, or back to where he stopped it. */
  onVideo?: () => void
  /** A saved draft to restore, or null. */
  draft: SheetDraft | null
  /** Called (debounced by the sheet) whenever the student's own work changes. */
  onChange: (draft: SheetDraft) => void
  /** "saved" | "saving" | "failed": the sheet shows it truthfully and never claims an unconfirmed save. */
  saveState: "idle" | "saving" | "saved" | "failed"
  /** What the page has to say of the sheet, above everything else on it. */
  notes?: ReactNode
  /** The hints, where the student is trying (D93). */
  hints?: ReactNode
  /** The sheets put away before this one, the last one first (D180). */
  previous?: { id: string; name: string }[]
  onPrevious?: (id: string) => void
  /** Corrects what is on the sheet, once it is saved. */
  onCorrect?: (signal: AbortSignal) => Promise<Correction>
  /** The solution to look at once the student is done. */
  compare?: {
    name: string
    /** Beside his work. Left out where it is only on the page itself. */
    solution?: Solution
    /** Before it is shown: says why it may not be, or nothing. */
    ask?: () => Promise<string | undefined>
    /** Where it stands on the page: goes there. */
    onPress?: () => void
  }
  /** D123, along the foot of the board. */
  watermark?: ReactNode
  /** Whether the assistant has its key here. */
  assistant?: boolean
}

export { SolutionSheet } from "./sheet"
