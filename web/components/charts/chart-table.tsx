import { cn } from "@/lib/utils"

export interface ChartTableColumn {
  label: string
  align?: "left" | "right"
  className?: string
}

export interface ChartTableRow {
  key: string
  cells: React.ReactNode[]
}

/**
 * The table-view twin of a chart: every plotted value, readable without hover. Sticky header,
 * scrolls inside its own box, numbers right-aligned with tabular figures.
 */
export function ChartTable({
  caption,
  columns,
  rows,
  footer,
  maxHeight = 320,
  className,
}: {
  caption: string
  columns: ChartTableColumn[]
  rows: ChartTableRow[]
  footer?: React.ReactNode[]
  maxHeight?: number
  className?: string
}) {
  return (
    <div className={cn("overflow-auto rounded-lg border", className)} style={{ maxHeight }} tabIndex={0} role="region" aria-label={caption}>
      <table className="w-full border-separate border-spacing-0 text-sm">
        <caption className="sr-only">{caption}</caption>
        <thead>
          <tr>
            {columns.map((c, i) => (
              <th
                key={`${c.label}-${i}`}
                scope="col"
                className={cn(
                  "sticky top-0 z-10 h-9 border-b bg-muted/80 px-3 text-xs font-medium whitespace-nowrap text-muted-foreground backdrop-blur first:pl-3 last:pr-3",
                  c.align === "right" ? "text-right" : "text-left",
                  c.className,
                )}
              >
                {c.label}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((r) => (
            <tr key={r.key} className="hover:bg-muted/40">
              {r.cells.map((cell, i) => {
                const c = columns[i]
                const Cell = i === 0 ? "th" : "td"
                return (
                  <Cell
                    key={i}
                    scope={i === 0 ? "row" : undefined}
                    className={cn(
                      "h-9 border-b px-3 font-normal whitespace-nowrap",
                      c?.align === "right" ? "text-right tabular-nums" : "text-left",
                      i === 0 && "font-medium",
                      c?.className,
                    )}
                  >
                    {cell}
                  </Cell>
                )
              })}
            </tr>
          ))}
        </tbody>
        {footer && (
          <tfoot>
            <tr>
              {footer.map((cell, i) => (
                <td
                  key={i}
                  className={cn(
                    "sticky bottom-0 h-9 bg-card px-3 font-semibold whitespace-nowrap shadow-[0_-1px_0_var(--border)]",
                    columns[i]?.align === "right" ? "text-right tabular-nums" : "text-left",
                  )}
                >
                  {cell}
                </td>
              ))}
            </tr>
          </tfoot>
        )}
      </table>
    </div>
  )
}
