import { useMatch } from "@tanstack/react-router"

/** The screens around an exam stand in the calm frame, under «تقدّمي». */
export function useExamPlace() {
  const list = useMatch({ from: "/_student/exams", shouldThrow: false })
  const start = useMatch({
    from: "/_student/exams_/$examId",
    shouldThrow: false,
  })
  const result = useMatch({
    from: "/_student/result/$attemptId",
    shouldThrow: false,
  })
  return list || start || result ? { start: !!start } : undefined
}
