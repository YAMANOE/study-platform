import { Card } from "@/components/app/page"

/**
 * The two columns of a running exam (boards J72, J73). It fills the screen and
 * has no side panel, so the time and its keys stand beside the paper.
 */
export function Columns({
  label,
  lead,
  children,
  ...props
}: {
  /** What the first column is called aloud. */
  label: string
  lead: React.ReactNode
  children: React.ReactNode
} & React.ComponentProps<"main">) {
  return (
    <main className="xm-columns" {...props}>
      <section aria-label={label} className="xm-column">
        {lead}
      </section>
      <div className="xm-column">{children}</div>
    </main>
  )
}

/** The blue first card: how it stands, the line that matters, two more, the keys. */
export function LeadCard({
  state,
  title,
  about,
  more,
  note,
  children,
}: {
  state: React.ReactNode
  title: React.ReactNode
  about: React.ReactNode
  more: React.ReactNode
  /** Under the keys. */
  note?: React.ReactNode
  children?: React.ReactNode
}) {
  return (
    <div className="xm-lead">
      <p>{state}</p>
      <p className="xm-lead-name">{title}</p>
      <p>{about}</p>
      <p>{more}</p>
      {children && <div className="app-keys">{children}</div>}
      {note && <p className="xm-lead-note">{note}</p>}
    </div>
  )
}

/** One card alone, in place of the paper. */
export const Alone = ({ children }: { children: React.ReactNode }) => (
  <main className="xm-columns xm-alone">
    <Card>{children}</Card>
  </main>
)
