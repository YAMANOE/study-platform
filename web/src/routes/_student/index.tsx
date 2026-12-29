import { createFileRoute } from "@tanstack/react-router"

import { EmptyPage } from "@/components/empty-page"
import { RecoveryReminder } from "@/components/recovery"

export const Route = createFileRoute("/_student/")({
  component: () => (
    <>
      <EmptyPage title="خطتي" text="لا توجد خطة بعد، لأنه لم تُضَف أي مادة." />
      <RecoveryReminder />
    </>
  ),
})
