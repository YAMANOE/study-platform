import { useQueryClient } from "@tanstack/react-query"

import { type Mistake, restoreMistake } from "@/lib/api"
import { useOperation } from "@/lib/use-operation"
import { useOperationId } from "@/lib/use-operation-id"
import { apiErrorMessage } from "@/lib/validation"

/** Takes a card back from «راجعتها» (D141). */
export function Restore({
  card: { id, reviewed_at },
  name,
}: {
  card: Mistake
  /** Said aloud, where several stand in a list. */
  name?: string
}) {
  const queryClient = useQueryClient()
  const operationId = useOperationId()
  const { run, busy, error } = useOperation(async () => {
    await restoreMistake(id, operationId(reviewed_at))
    await queryClient.invalidateQueries({ queryKey: ["progress"] })
  })
  return (
    <>
      <button
        type="button"
        aria-disabled={busy}
        aria-label={name && `أعدها إلى المراجعة: ${name}`}
        onClick={run}
        className="app-quiet"
      >
        أعدها إلى المراجعة
      </button>
      {error !== undefined && (
        <p role="alert" className="app-no">
          {apiErrorMessage(error)}
        </p>
      )}
    </>
  )
}
