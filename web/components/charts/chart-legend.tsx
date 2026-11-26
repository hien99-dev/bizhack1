"use client"

import { cn } from "@/lib/utils"

export interface ChartLegendItem {
  key: string
  label: string
  /** CSS colour (usually a --viz-series-N var). */
  color: string
  /** Mirror the mark: rect for bars/areas, line for lines. */
  shape?: "rect" | "line"
  /** Forced-colors / print texture (viz-theme.css). */
  texture?: "45" | "135"
  description?: string
}

/**
 * Legend for >= 2 series. Labels stay in text tokens; the swatch carries identity. With `onToggle`
 * each entry is a toggle button (aria-pressed) that hides / shows its series; survivors keep their
 * colour (colour follows the entity).
 */
export function ChartLegend({
  items,
  hidden,
  onToggle,
  className,
}: {
  items: ChartLegendItem[]
  hidden?: ReadonlySet<string>
  onToggle?: (key: string) => void
  className?: string
}) {
  return (
    <ul className={cn("flex flex-wrap items-center gap-x-4 gap-y-1.5 text-xs", className)} aria-label="Legend">
      {items.map((it) => {
        const off = hidden?.has(it.key) ?? false
        const swatch = (
          <span
            aria-hidden
            data-viz-swatch-texture={it.texture}
            className={cn("inline-block shrink-0 text-background", it.shape === "line" ? "h-0.5 w-3.5 rounded-full" : "size-2.5 rounded-[3px]")}
            style={{ backgroundColor: off ? "transparent" : it.color, boxShadow: off ? `inset 0 0 0 1.5px ${it.color}` : undefined }}
          />
        )
        return (
          <li key={it.key}>
            {onToggle ? (
              <button
                type="button"
                aria-pressed={!off}
                title={it.description ? `${it.description}. Click to ${off ? "show" : "hide"}.` : `Click to ${off ? "show" : "hide"}`}
                onClick={() => onToggle(it.key)}
                className={cn(
                  "-mx-1 inline-flex h-6 items-center gap-1.5 rounded-md px-1 font-medium text-foreground outline-none hover:bg-accent focus-visible:ring-[3px] focus-visible:ring-ring/50",
                  off && "text-muted-foreground line-through decoration-muted-foreground/60",
                )}
              >
                {swatch}
                {it.label}
              </button>
            ) : (
              <span className="inline-flex h-6 items-center gap-1.5 font-medium text-foreground" title={it.description}>
                {swatch}
                {it.label}
              </span>
            )}
          </li>
        )
      })}
    </ul>
  )
}
