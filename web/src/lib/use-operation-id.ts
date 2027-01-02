import { useRef } from "react"

/**
 * The stable operation id (docs/api-auth.md). Sending the same details again is
 * a retry, so it keeps its id; different details are a new operation.
 */
export function useOperationId() {
  const last = useRef({ details: "", id: "" })
  return (data: unknown) => {
    const details = JSON.stringify(data)
    if (last.current.details !== details) {
      last.current = { details, id: crypto.randomUUID() }
    }
    return last.current.id
  }
}
