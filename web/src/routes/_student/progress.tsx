import { createFileRoute } from "@tanstack/react-router"

import { EmptyPage } from "@/components/empty-page"

export const Route = createFileRoute("/_student/progress")({
  component: () => <EmptyPage title="تقدّمي" text="لم يُسجَّل شيء بعد." />,
})
