import { useQueryClient } from "@tanstack/react-query"

import { LockNote } from "@/components/locked"
import { StudyNote } from "@/components/study-device"
import { stopOf } from "@/lib/notices"
import { lockOf } from "@/lib/plan"
import { planChanged, planErrorMessage, tell, useTold } from "@/lib/planner"

/** What was just done, with the way back. Always there to be heard. */
export function Told() {
  const told = useTold()
  const queryClient = useQueryClient()
  const undo = async () => {
    const { undo } = told ?? {}
    if (!undo) return
    tell()
    try {
      await undo()
      tell("رجع كما كان.")
    } catch (error) {
      tell(planErrorMessage(error))
    }
    await planChanged(queryClient)
  }
  return (
    <div className="pl-told" data-told={!!told}>
      <p role="status">{told?.text}</p>
      {told?.undo && (
        <button type="button" onClick={undo}>
          تراجع
        </button>
      )}
    </div>
  )
}

/** Why a change did not happen, with its next step where there is one. */
export function Refused({ error }: { error: unknown }) {
  if (!error) return null
  const stop = stopOf(error)
  if (stop) return <StudyNote stop={stop} />
  const lock = lockOf(error)
  if (lock) return <LockNote lock={lock} />
  return (
    <p role="alert" className="app-no">
      {planErrorMessage(error)}
    </p>
  )
}
