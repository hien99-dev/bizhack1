import { ArrowDownRight, ArrowUpRight, Minus, type LucideIcon } from "lucide-react"
import Link from "next/link"

import { Skeleton } from "@/components/ui/skeleton"
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip"
import { formatNumber, formatPercent, formatUsd } from "@/lib/format"
import { cn } from "@/lib/utils"

export interface StatDelta {
  /** Change vs the comparison period. For format "percent" pass a ratio (0.12 = +12%). */
  value: number
  format?: "percent" | "number" | "currency"
  /** Which direction is good; colours the delta (icon + sign carry the meaning too). */
  goodDirection?: "up" | "down"
  /** e.g. "vs last 7 days" */
  label?: string
}

export interface StatTileProps {
  /** Sentence case, no trailing colon. */
  label: string
  /** Pre-formatted value (use <Money/>, <Num/> or a string). */
  value: React.ReactNode
  delta?: StatDelta
  /** Secondary line under the value (e.g. "of 60 target"), or tooltip text via `hintTooltip`. */
  hint?: React.ReactNode
  /** Longer explanation shown in a tooltip on the label. */
  info?: string
  icon?: LucideIcon
  /** Optional sparkline (oldest → newest). */
  trend?: number[]
  /** Optional 0..1 progress meter under the value. */
  progress?: number
  href?: string
  className?: string
}

function formatDelta(d: StatDelta): string {
  if (d.format === "currency") return formatUsd(d.value, { signed: true })
  if (d.format === "number") return formatNumber(d.value, { signed: true, maximumFractionDigits: 1 })
  return formatPercent(d.value, { signed: true, digits: Math.abs(d.value) < 0.1 ? 1 : 0 })
}

function Sparkline({ values }: { values: number[] }) {
  if (values.length < 2) return null
  const w = 96
  const h = 28
  const max = Math.max(...values)
  const min = Math.min(...values)
  const span = max - min || 1
  const pts = values.map((v, i) => [(i / (values.length - 1)) * (w - 4) + 2, h - 3 - ((v - min) / span) * (h - 6)] as const)
  const d = pts.map(([x, y], i) => `${i === 0 ? "M" : "L"}${x.toFixed(1)},${y.toFixed(1)}`).join(" ")
  const [lx, ly] = pts[pts.length - 1]
  return (
    <svg viewBox={`0 0 ${w} ${h}`} width={w} height={h} aria-hidden className="shrink-0 overflow-visible">
      <path d={d} fill="none" stroke="currentColor" strokeWidth={2} strokeLinecap="round" strokeLinejoin="round" className="text-muted-foreground/40" />
      <circle cx={lx} cy={ly} r={3} className="fill-brand stroke-card" strokeWidth={2} />
    </svg>
  )
}

/** KPI tile: label, value, optional delta / hint / sparkline / progress. */
export function StatTile({ label, value, delta, hint, info, icon: Icon, trend, progress, href, className }: StatTileProps) {
  const good = delta ? (delta.goodDirection ?? "up") === (delta.value >= 0 ? "up" : "down") : false
  const DeltaIcon = !delta || delta.value === 0 ? Minus : delta.value > 0 ? ArrowUpRight : ArrowDownRight
  const content = (
    <>
      <div className="flex items-center justify-between gap-2">
        {info ? (
          <Tooltip>
            <TooltipTrigger asChild>
              <span tabIndex={0} className="text-label cursor-help underline decoration-dotted decoration-muted-foreground/40 underline-offset-4 outline-none focus-visible:ring-[3px] focus-visible:ring-ring/50">
                {label}
              </span>
            </TooltipTrigger>
            <TooltipContent className="max-w-64">{info}</TooltipContent>
          </Tooltip>
        ) : (
          <span className="text-label">{label}</span>
        )}
        {Icon && <Icon aria-hidden className="size-4 text-muted-foreground" />}
      </div>
      <div className="flex items-end justify-between gap-3">
        <div className="flex min-w-0 flex-col gap-1">
          <div className="text-2xl leading-8 font-semibold tracking-tight">{value}</div>
          {(delta || hint) && (
            <div className="flex flex-wrap items-center gap-x-2 gap-y-0.5 text-xs text-muted-foreground">
              {delta && (
                <span className={cn("inline-flex items-center gap-0.5 font-medium tabular-nums", delta.value === 0 ? "text-muted-foreground" : good ? "text-success-soft-foreground" : "text-danger-soft-foreground")}>
                  <DeltaIcon aria-hidden className="size-3.5" />
                  {formatDelta(delta)}
                  {delta.label && <span className="font-normal text-muted-foreground">{delta.label}</span>}
                </span>
              )}
              {hint && <span className="min-w-0">{hint}</span>}
            </div>
          )}
        </div>
        {trend && <Sparkline values={trend} />}
      </div>
      {progress !== undefined && (
        <div className="h-1.5 w-full overflow-hidden rounded-full bg-muted" role="presentation">
          <div
            className={cn("h-full rounded-full", progress >= 1 ? "bg-success" : "bg-primary")}
            style={{ width: `${Math.max(0, Math.min(1, progress)) * 100}%` }}
          />
        </div>
      )}
    </>
  )
  const base = cn("flex min-w-0 flex-col gap-3 rounded-xl border bg-card p-4 text-card-foreground", className)
  if (href) {
    return (
      <Link href={href} className={cn(base, "transition-colors outline-none hover:bg-accent/40 focus-visible:ring-[3px] focus-visible:ring-ring/50")}>
        {content}
      </Link>
    )
  }
  return <div className={base}>{content}</div>
}

export function StatTileSkeleton({ className }: { className?: string }) {
  return (
    <div className={cn("flex flex-col gap-3 rounded-xl border bg-card p-4", className)} aria-hidden>
      <Skeleton className="h-4 w-24" />
      <Skeleton className="h-8 w-28" />
      <Skeleton className="h-3 w-20" />
    </div>
  )
}

/** Responsive grid for StatTiles (2 columns on tablet, up to `columns` on desktop). */
export function StatGrid({ children, columns = 4, className }: { children: React.ReactNode; columns?: 3 | 4 | 5 | 6; className?: string }) {
  return (
    <div
      className={cn(
        "grid grid-cols-1 gap-3 sm:grid-cols-2",
        columns === 3 && "lg:grid-cols-3",
        columns === 4 && "lg:grid-cols-4",
        columns === 5 && "lg:grid-cols-5",
        columns === 6 && "lg:grid-cols-3 xl:grid-cols-6",
        className,
      )}
    >
      {children}
    </div>
  )
}
