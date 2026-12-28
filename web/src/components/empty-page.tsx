import { usePageTitle } from "@/lib/use-page-title"

/** A page with nothing in it yet, said plainly. */
export function EmptyPage({ title, text }: { title: string; text: string }) {
  usePageTitle(title)
  return (
    <>
      <h1 className="text-title">{title}</h1>
      <p className="mt-1.5 text-body text-ink-secondary">{text}</p>
    </>
  )
}
