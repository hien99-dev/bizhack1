"use client"

import { Info, LoaderCircle, Telescope } from "lucide-react"

import { ErrorState } from "@/components/app/error-state"
import { Skeleton } from "@/components/ui/skeleton"
import { formatNumber, formatPercent } from "@/lib/format"
import type { UniverseEstimate } from "@/lib/types"
import { cn } from "@/lib/utils"

import type { AsyncValue } from "./use-universe"

const SOURCES = [
  { key: "registry", label: "Registries", color: "var(--chart-1)" },
  { key: "maps", label: "Maps", color: "var(--chart-2)" },
  { key: "osm", label: "OpenStreetMap", color: "var(--chart-3)" },
] as const

export function sourceTotals(e: UniverseEstimate) {
  return SOURCES.map((s) => ({ ...s, count: Math.round(e.by_icp.reduce((sum, r) => sum + r.count * r.sources[s.key], 0)) }))
}

/** Live universe estimate for the current country × ICP selection. */
export function UniversePanel({ estimate, countryName, empty }: { estimate: AsyncValue<UniverseEstimate>; countryName: string; empty: boolean }) {
  if (empty) {
    return (
      <div className="flex items-center gap-3 rounded-lg border border-dashed bg-muted/30 p-4 text-sm text-muted-foreground">
        <Telescope aria-hidden className="size-5 shrink-0" />
        Pick one or more organisation types to see how many exist in {countryName}.
      </div>
    )
  }
  if (estimate.error && !estimate.data) {
    return <ErrorState title="Couldn't estimate the universe" description={estimate.error} onRetry={estimate.retry} />
  }
  const e = estimate.data
  return (
    <section aria-label="Universe estimate" aria-busy={estimate.loading || undefined} className="rounded-lg border bg-card p-4">
      <div className="flex flex-wrap items-start justify-between gap-x-6 gap-y-3">
        <div className="flex flex-col gap-0.5">
          <p className="text-label flex items-center gap-1.5">
            Universe estimate
            {estimate.loading && e && <LoaderCircle aria-label="Updating" className="size-3.5 motion-safe:animate-spin" />}
          </p>
          {e ? (
            <p className={cn("transition-opacity", estimate.loading && "opacity-60")} aria-live="polite">
              <span className="text-2xl font-semibold tracking-tight tabular-nums">≈ {formatNumber(e.total)}</span>{" "}
              <span className="text-sm text-muted-foreground">orgs found in registries + maps in {countryName}</span>
            </p>
          ) : (
            <Skeleton className="my-1 h-7 w-64" />
          )}
        </div>
        <dl className="grid grid-cols-3 gap-x-6 gap-y-1 text-right">
          <Metric label="With website" value={e ? formatPercent(e.with_website_share) : null} />
          <Metric label="Likely to qualify" value={e ? `${formatPercent(e.est_qualified_rate.low)}–${formatPercent(e.est_qualified_rate.high)}` : null} />
          <Metric label="Max leads" value={e ? `${formatNumber(e.est_max_leads.low)}–${formatNumber(e.est_max_leads.high)}` : null} />
        </dl>
      </div>
      {e ? (
        <div className={cn("mt-4 flex flex-col gap-2 transition-opacity", estimate.loading && "opacity-60")}>
          <SourceBar estimate={e} />
          {e.notes.length > 0 && (
            <ul className="mt-1 flex flex-col gap-1">
              {e.notes.map((n) => (
                <li key={n} className="flex items-start gap-1.5 text-xs text-muted-foreground">
                  <Info aria-hidden className="mt-px size-3.5 shrink-0" />
                  {n}
                </li>
              ))}
            </ul>
          )}
        </div>
      ) : (
        <Skeleton className="mt-4 h-2 w-full" />
      )}
    </section>
  )
}

function Metric({ label, value }: { label: string; value: string | null }) {
  return (
    <div className="flex flex-col">
      <dt className="text-[11px] text-muted-foreground">{label}</dt>
      <dd className="text-sm font-medium tabular-nums">{value ?? <Skeleton className="ml-auto h-4 w-12" />}</dd>
    </div>
  )
}

/** Thin segmented bar: where the universe comes from. Legend carries names and counts. */
function SourceBar({ estimate }: { estimate: UniverseEstimate }) {
  const parts = sourceTotals(estimate).filter((p) => p.count > 0)
  const total = parts.reduce((s, p) => s + p.count, 0) || 1
  const label = parts.map((p) => `${p.label} ${formatNumber(p.count)} (${formatPercent(p.count / total)})`).join(", ")
  return (
    <div className="flex flex-col gap-2">
      <div role="img" aria-label={`Sources: ${label}`} className="flex h-2 w-full gap-0.5">
        {parts.map((p) => (
          <div
            key={p.key}
            className="h-full rounded-full first:rounded-l-full last:rounded-r-full"
            style={{ width: `${(p.count / total) * 100}%`, backgroundColor: p.color }}
            title={`${p.label}: ${formatNumber(p.count)} (${formatPercent(p.count / total)})`}
          />
        ))}
      </div>
      <ul className="flex flex-wrap gap-x-4 gap-y-1 text-xs text-muted-foreground" aria-hidden>
        {parts.map((p) => (
          <li key={p.key} className="flex items-center gap-1.5">
            <span className="size-2 rounded-full" style={{ backgroundColor: p.color }} />
            <span className="text-foreground/80">{p.label}</span>
            <span className="tabular-nums">{formatNumber(p.count)}</span>
          </li>
        ))}
      </ul>
    </div>
  )
}
