import { createFileRoute } from "@tanstack/react-router"

import { EmptyPage } from "@/components/empty-page"

export const Route = createFileRoute("/_student/subjects")({
  component: () => <EmptyPage title="موادي" text="لا توجد كتب بعد." />,
})
