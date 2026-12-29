import { createFileRoute, notFound } from "@tanstack/react-router"
import { lazy, Suspense } from "react"

import { NotFoundPage } from "@/components/status-pages"

// Not in the production build: there the page is «not found», and the demo's
// code is dropped. The path is relative on purpose, because the mode `double`
// swaps the MathLab the book page sees and this page shows the real one.
const Demo =
  import.meta.env.MODE === "production"
    ? null
    : lazy(() => import("../components/mathlab/demo"))

export const Route = createFileRoute("/dev/mathlab")({
  beforeLoad: () => {
    if (!Demo) throw notFound()
  },
  component: () =>
    Demo && (
      <Suspense>
        <Demo />
      </Suspense>
    ),
  notFoundComponent: NotFoundPage,
})
