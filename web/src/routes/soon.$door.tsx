import { createFileRoute, Link, notFound } from "@tanstack/react-router"

import { Sheet, Sky } from "@/components/screen"
import { NotFoundPage } from "@/components/status-pages"
import { Button } from "@/components/ui/button"
import { usePageTitle } from "@/lib/use-page-title"

/**
 * Where the entry screens' links lead while their pages are not built. When one
 * is, its link goes there and its name leaves this list.
 */
const DOORS: Record<string, string | undefined> = {
  code: "رمز التفعيل",
  plans: "الباقات",
  guardian: "لولي الأمر",
  school: "للمدارس",
  privacy: "سياسة الخصوصية",
  terms: "الشروط",
}

export const Route = createFileRoute("/soon/$door")({
  beforeLoad: ({ params }) => {
    if (!DOORS[params.door]) throw notFound()
  },
  component: SoonPage,
  notFoundComponent: NotFoundPage,
})

function SoonPage() {
  const title = DOORS[Route.useParams().door] ?? ""
  usePageTitle(title)
  return (
    <Sky className="pt-14 lg:p-6">
      <Sheet className="gap-3">
        <h1 className="text-title">{title}</h1>
        <p className="text-body">هذه الصفحة غير جاهزة بعد.</p>
        <Button asChild variant="quiet">
          <Link to="/">ارجع إلى الصفحة الرئيسية</Link>
        </Button>
      </Sheet>
    </Sky>
  )
}
