import { Fragment } from "react"

import { cn } from "@/lib/utils"

/**
 * A page inside the frame (boards J40 to J74, D271): it begins beside the panel
 * and takes the width. What leads it is its own top line, and never a card in a
 * column of its own. Styles in styles/page.css.
 */
export const Page = ({ className, ...props }: React.ComponentProps<"main">) => (
  <main className={cn("pg-page", className)} {...props} />
)

/** The name of the page, one quiet line of facts under it, and its one blue key. */
export function PageTop({
  back,
  title,
  beside,
  lead,
  facts = [],
  tool,
  children,
}: {
  back?: React.ReactNode
  title: React.ReactNode
  /** On the line of the name. */
  beside?: React.ReactNode
  /** The only strong word of the line. */
  lead?: React.ReactNode
  facts?: React.ReactNode[]
  /** A switch. On a phone it stays on the line of the name. */
  tool?: React.ReactNode
  /** The key. On a phone it stands under the line. */
  children?: React.ReactNode
}) {
  const said = facts.filter(Boolean)
  return (
    <header className={cn("pg-top", !!back && "pg-top-back")}>
      <div className="pg-name">
        {back}
        <h1 tabIndex={-1}>{title}</h1>
        {beside}
      </div>
      {(lead || said.length > 0) && (
        <p className="pg-facts">
          {lead && <b>{lead}</b>}
          {said.map((fact, index) => (
            // The space is for whoever hears the line.
            <Fragment key={index}>
              {" "}
              <span>{fact}</span>
            </Fragment>
          ))}
        </p>
      )}
      {tool && <div className="pg-tool">{tool}</div>}
      {children && <div className="pg-key">{children}</div>}
    </header>
  )
}

export const Card = ({
  className,
  ...props
}: React.ComponentProps<"section">) => (
  <section className={cn("pg-card", className)} {...props} />
)
