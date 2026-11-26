import { Fragment } from "react"

import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip"
import { cn } from "@/lib/utils"

import { SINGLE_SERIES_FILL } from "./palette"

export interface BarListColumn {
  /** Header text for the figure column. */
  label: string
  /** Tailwind width class, e.g. "w-14". Keeps figures aligned across rows. */
  width?: string
}

export interface BarListRow {
  key: string
  /** Name cell (text, badges). */
  label: React.ReactNode
  /** Drives the bar length (relative to `max`). */
  value: number
  /** One node per column; the first is emphasised, the rest are secondary ink. */
  figures: React.ReactNode[]
  /** Hover / focus detail. Never the only place a value lives: figures + table view carry them. */
  tooltip?: React.ReactNode
  /** Full plain-text summary for screen readers and keyboard focus. */
  ariaLabel: string
}

/**
 * Single-series horizontal bars (ranked bar list, or a meter list with `track`).
 *
 * Marks follow the method: one hue (slot 1), 8px thin bars, 4px rounded data-end and square at
 * the shared baseline, text in text tokens beside the mark, a hover / focus tooltip per row with
 * a hit target that is the whole row. The bar sits under its name so long local-script names
 * never fight the bar for width.
 */
export function BarList({
  rows,
  columns,
  label,
  max,
  track = false,
  nameHeader,
  className,
}: {
  rows: BarListRow[]
  columns: BarListColumn[]
  /** Accessible name of the list. */
  label: string
  /** Domain maximum (defaults to the largest value). */
  max?: number
  /** Meter style: draw the unfilled track (a lighter step of the fill ramp). */
  track?: boolean
  /** Header for the name column. */
  nameHeader?: string
  className?: string
}) {
  const domain = Math.max(max ?? 0, ...rows.map((r) => r.value), 0)
  return (
    <div className={cn("flex flex-col gap-1", className)}>
      <div className="flex items-end gap-3 px-2 text-label" aria-hidden>
        <span className="min-w-0 flex-1">{nameHeader}</span>
        {columns.map((c) => (
          <span key={c.label} className={cn("shrink-0 text-right", c.width ?? "w-14")}>
            {c.label}
          </span>
        ))}
      </div>
      <ul aria-label={label} className="flex flex-col">
        {rows.map((r) => {
          const ratio = domain > 0 ? Math.max(0, r.value) / domain : 0
          const item = (
            <li
              tabIndex={0}
              aria-label={r.ariaLabel}
              className="group/bar flex cursor-default flex-col gap-1.5 rounded-md px-2 py-2 outline-none hover:bg-muted/50 focus-visible:ring-[3px] focus-visible:ring-ring/50"
            >
              <div className="flex items-center gap-3 text-sm" aria-hidden>
                <div className="flex min-w-0 flex-1 items-center gap-2">{r.label}</div>
                {r.figures.map((f, i) => (
                  <span
                    key={i}
                    className={cn(
                      "shrink-0 text-right whitespace-nowrap tabular-nums",
                      columns[i]?.width ?? "w-14",
                      i === 0 ? "font-medium text-foreground" : "text-muted-foreground",
                    )}
                  >
                    {f}
                  </span>
                ))}
              </div>
              <div
                aria-hidden
                className={cn("relative h-2 w-full", track && "rounded-r-[4px]")}
                style={track ? { backgroundColor: "var(--viz-track)" } : undefined}
              >
                {ratio > 0 && (
                  <div
                    className="absolute inset-y-0 left-0 rounded-r-[4px] transition-[filter] group-hover/bar:brightness-110 group-focus-visible/bar:brightness-110"
                    style={{ width: `max(2px, ${(ratio * 100).toFixed(2)}%)`, backgroundColor: SINGLE_SERIES_FILL }}
                  />
                )}
              </div>
            </li>
          )
          if (!r.tooltip) return <Fragment key={r.key}>{item}</Fragment>
          return (
            <Tooltip key={r.key}>
              <TooltipTrigger asChild>{item}</TooltipTrigger>
              <TooltipContent side="top" align="end" className="max-w-72">
                {r.tooltip}
              </TooltipContent>
            </Tooltip>
          )
        })}
      </ul>
    </div>
  )
}

/** Tooltip body: value first (strong), label after (secondary). */
export function TooltipFigures({ title, rows }: { title?: React.ReactNode; rows: { value: React.ReactNode; label: React.ReactNode }[] }) {
  return (
    <div className="flex flex-col gap-1 py-0.5">
      {title && <div className="font-medium">{title}</div>}
      {rows.map((r, i) => (
        <div key={i} className="flex items-baseline gap-1.5">
          <span className="font-semibold tabular-nums">{r.value}</span>
          <span className="opacity-75">{r.label}</span>
        </div>
      ))}
    </div>
  )
}
