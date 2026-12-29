import { useLayoutEffect, useRef, useState } from "react"

import { PrintedRegion } from "@/components/book/page-image"
import { onSize, RichText, ScrollHint } from "@/components/rich-text"
import type { TableCell } from "@/lib/api"
import type { Placed } from "@/lib/library"
import { cn } from "@/lib/utils"

/**
 * A table the book prints, with its own words and direction. One wider than
 * the screen scrolls in its own box. A reading in doubt is shown as printed.
 */
export function PrintedTable({
  placed: { element, page },
}: {
  placed: Placed
}) {
  const box = useRef<HTMLDivElement>(null)
  const [more, setMore] = useState(false)
  useLayoutEffect(() => {
    const node = box.current
    if (!node) return
    return onSize(node, () => setMore(node.scrollWidth > node.clientWidth + 1))
  }, [])
  const cells = element.cells ?? []
  const picture = <PrintedRegion page={page} box={element.bbox} />
  if (element.unresolved || cells.length === 0) return picture
  const rows: TableCell[][] = []
  for (const cell of cells) {
    rows[cell.row] ??= []
    rows[cell.row].push(cell)
  }
  return (
    <div data-table>
      <div
        ref={box}
        // Reached by the keyboard, whose arrows then scroll it.
        tabIndex={more ? 0 : undefined}
        className="overflow-x-auto"
      >
        <table
          dir={element.direction === "ltr" ? "ltr" : "rtl"}
          className="border-collapse bg-surface text-body"
        >
          <tbody>
            {rows.map((row) => (
              <tr key={row[0].row}>
                {row
                  .sort((a, b) => a.column - b.column)
                  .map((cell) => {
                    const Cell = cell.header ? "th" : "td"
                    return (
                      <Cell
                        key={cell.column}
                        rowSpan={cell.row_span}
                        colSpan={cell.column_span}
                        scope={
                          cell.header === "column"
                            ? "col"
                            : cell.header
                              ? "row"
                              : undefined
                        }
                        className={cn(
                          "min-w-11 border border-border px-2.5 py-1.5 text-center",
                          cell.header && "bg-brand-tint font-semibold",
                        )}
                      >
                        <div
                          // The words keep their own direction in any table.
                          dir="auto"
                          className="mx-auto w-max max-w-36 lg:max-w-60"
                        >
                          <RichText text={cell.text} fallback="…" />
                        </div>
                      </Cell>
                    )
                  })}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {more && (
        <ScrollHint>الجدول أعرض من الشاشة. اسحبه لتشوف باقيه.</ScrollHint>
      )}
    </div>
  )
}
