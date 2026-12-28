import { createFileRoute } from "@tanstack/react-router"

import { EmptyPage } from "@/components/empty-page"

export const Route = createFileRoute("/_student/")({
  component: () => (
    <EmptyPage title="خطتي" text="لا توجد خطة بعد، لأنه لم تُضَف أي مادة." />
  ),
})
