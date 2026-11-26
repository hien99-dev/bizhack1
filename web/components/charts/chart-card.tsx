"use client"

import "./viz-theme.css"

import { ChartColumn, Table2 } from "lucide-react"
import { useId, useState } from "react"

import { Skeleton } from "@/components/ui/skeleton"
import { ToggleGroup, ToggleGroupItem } from "@/components/ui/toggle-group"
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip"
import { cn } from "@/lib/utils"

export type ChartView = "chart" | "table"

export interface ChartCardProps {
  title: string
  /** One-line takeaway: what the reader should conclude, not a restatement of the title. */
  description?: React.ReactNode
  /** The chart. Server-rendered nodes are fine (RSC composition). */
  children: React.ReactNode
  /** Accessible twin of the chart. When given, a Chart / Table toggle appears in the header. */
  table?: React.ReactNode
  /** Extra header controls (left of the view toggle). */
  actions?: React.ReactNode
  /** Footer row under a hairline (totals, links). */
  footer?: React.ReactNode
  className?: string
  contentClassName?: string
}

/**
 * Container every chart mounts in: title + takeaway, the chart/table toggle, and the `.viz-root`
 * scope that carries the chart colour tokens (viz-theme.css).
 */
export function ChartCard({ title, description, children, table, actions, footer, className, contentClassName }: ChartCardProps) {
  const id = useId()
  const [view, setView] = useState<ChartView>("chart")
  return (
    <figure
      data-slot="chart-card"
      aria-labelledby={`${id}-title`}
      aria-describedby={description ? `${id}-desc` : undefined}
      className={cn("viz-root flex min-w-0 flex-col gap-4 rounded-xl border bg-card py-5 text-card-foreground", className)}
    >
      <div className="flex items-start justify-between gap-3 px-5">
        <div className="flex min-w-0 flex-col gap-1">
          <h3 id={`${id}-title`} className="text-section-title">
            {title}
          </h3>
          {description && (
            <p id={`${id}-desc`} className="text-sm text-pretty text-muted-foreground">
              {description}
            </p>
          )}
        </div>
        {(actions || table) && (
          <div className="flex shrink-0 items-center gap-2">
            {actions}
            {table && <ChartViewToggle value={view} onChange={setView} title={title} />}
          </div>
        )}
      </div>
      <div className={cn("min-w-0 px-5", contentClassName)}>{view === "table" && table ? table : children}</div>
      {footer && <div className="mt-auto border-t px-5 pt-4 text-sm text-muted-foreground">{footer}</div>}
    </figure>
  )
}

function ChartViewToggle({ value, onChange, title }: { value: ChartView; onChange: (v: ChartView) => void; title: string }) {
  const items = [
    { value: "chart" as const, label: "Chart view", icon: ChartColumn },
    { value: "table" as const, label: "Table view", icon: Table2 },
  ]
  return (
    <ToggleGroup
      type="single"
      variant="outline"
      size="sm"
      value={value}
      onValueChange={(v) => v && onChange(v as ChartView)}
      aria-label={`${title}: view as`}
    >
      {items.map((it) => (
        <Tooltip key={it.value}>
          <TooltipTrigger asChild>
            <ToggleGroupItem value={it.value} aria-label={it.label} className="px-2">
              <it.icon aria-hidden className="size-4" />
            </ToggleGroupItem>
          </TooltipTrigger>
          <TooltipContent>{it.label}</TooltipContent>
        </Tooltip>
      ))}
    </ToggleGroup>
  )
}

/** Skeleton with the same chrome as ChartCard; `height` should match the chart body. */
export function ChartCardSkeleton({ height = 240, className, withFooter }: { height?: number; className?: string; withFooter?: boolean }) {
  return (
    <div className={cn("flex flex-col gap-4 rounded-xl border bg-card py-5", className)} aria-hidden>
      <div className="flex items-start justify-between gap-3 px-5">
        <div className="flex flex-col gap-2">
          <Skeleton className="h-5 w-40" />
          <Skeleton className="h-4 w-64 max-w-full" />
        </div>
        <Skeleton className="h-8 w-[66px]" />
      </div>
      <div className="px-5">
        <Skeleton className="w-full" style={{ height }} />
      </div>
      {withFooter && (
        <div className="border-t px-5 pt-4">
          <Skeleton className="h-4 w-48" />
        </div>
      )}
    </div>
  )
}
