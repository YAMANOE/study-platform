import { Link } from "@tanstack/react-router"

import { LockIcon } from "@/components/locked"
import { Button } from "@/components/ui/button"
import type { RunningExam } from "@/lib/api"

/**
 * In place of a hint, an explanation or a solution while an exam runs (D131,
 * D132): why, in the server's words, and the way back to the exam.
 */
export function HelpClosed({ exam }: { exam: RunningExam }) {
  return (
    <div
      data-help-closed
      role="status"
      className="flex items-start gap-3 rounded-task bg-brand-tint px-3.5 py-2.5"
    >
      <LockIcon className="mt-0.5 text-brand-link" />
      <div className="min-w-0 flex-1">
        <p className="text-body">{exam.message}</p>
        <Button asChild variant="quiet">
          <Link to="/exam/$attemptId" params={{ attemptId: exam.attempt_id }}>
            ارجع إلى الامتحان
          </Link>
        </Button>
      </div>
    </div>
  )
}
