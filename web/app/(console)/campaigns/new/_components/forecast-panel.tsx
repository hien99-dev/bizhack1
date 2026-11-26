"use client"

import { CircleAlert, CircleCheck, Info, Lightbulb, LoaderCircle, TriangleAlert } from "lucide-react"
import { useFormContext, useWatch } from "react-hook-form"

import { TierBadge } from "@/components/app/tier-badge"
import { Button } from "@/components/ui/button"
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover"
import { Skeleton } from "@/components/ui/skeleton"
import { tierColor } from "@/lib/chart"
import { getCountry } from "@/lib/countries"
import { formatNumber, formatUsd } from "@/lib/format"
import { icpLabel } from "@/lib/seed/icps"
import { TIER_META } from "@/lib/tiers"
import type { IcpKey, UniverseEstimate } from "@/lib/types"
import { cn } from "@/lib/utils"

import { budgetTone, Meter } from "../../_components/meter"
import type { IcpUniverse } from "../actions"
import { computeForecast, formatRange, type Forecast, type Range } from "./forecast"
import type { AsyncValue } from "./use-universe"
import { ADJACENT_ICPS, NEIGHBOUR_COUNTRIES, type WizardValues } from "./wizard-model"

export interface ForecastActions {
  addIcp: (key: IcpKey) => void
  setRecency: (months: number) => void
  setMinTier: (tier: WizardValues["min_contact_tier"]) => void
  setTarget: (n: number) => void
  setBudget: (n: number) => void
  enableSocialRescue: () => void
  goToStep: (slug: "organizations" | "condition") => void
}

const range = (r: Range, fmt: (n: number) => string) => formatRange(r, fmt)
const num = (n: number) => formatNumber(n)
const usd = (n: number) => formatUsd(n)
const unit = (n: number) => formatUsd(n, { precision: "unit" })

/** Live feasibility + cost forecast (step 5, and compact in the summary panel). */
export function ForecastPanel({
  estimate,
  breakdown,
  actions,
}: {
  estimate: AsyncValue<UniverseEstimate>
  breakdown: Map<string, IcpUniverse> | undefined
  actions: ForecastActions
}) {
  const { control } = useFormContext<WizardValues>()
  const values = useWatch({ control }) as WizardValues
  const e = estimate.data

  return (
    <section aria-labelledby="forecast-title" aria-busy={estimate.loading || undefined} className="flex flex-col gap-4 rounded-lg border bg-card p-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h3 id="forecast-title" className="flex items-center gap-2 text-sm font-semibold">
          Feasibility & cost forecast
          {estimate.loading && e && <LoaderCircle aria-label="Updating" className="size-3.5 text-muted-foreground motion-safe:animate-spin" />}
        </h3>
        {e && <AssumptionsPopover forecast={computeForecast(values, e)} />}
      </div>
      {!e ? (
        estimate.error ? (
          <p className="text-sm text-muted-foreground">
            The forecast needs a universe estimate ({estimate.error}).{" "}
            <button type="button" onClick={estimate.retry} className="font-medium text-brand underline-offset-4 hover:underline">
              Retry
            </button>
          </p>
        ) : (
          <div className="grid gap-3 @xl:grid-cols-4" aria-hidden>
            {Array.from({ length: 4 }).map((_, i) => (
              <Skeleton key={i} className="h-16" />
            ))}
          </div>
        )
      ) : (
        <ForecastBody forecast={computeForecast(values, e)} values={values} breakdown={breakdown} actions={actions} stale={estimate.loading} />
      )}
    </section>
  )
}

function ForecastBody({
  forecast: f,
  values: v,
  breakdown,
  actions,
  stale,
}: {
  forecast: Forecast
  values: WizardValues
  breakdown: Map<string, IcpUniverse> | undefined
  actions: ForecastActions
  stale: boolean
}) {
  const budget = Number.isFinite(v.budget_usd) ? v.budget_usd : 0
  const target = Number.isFinite(v.lead_target) ? v.lead_target : 0
  const used = budget > 0 ? f.cost.high / budget : 1

  const verdict =
    f.feasibility === "short"
      ? { icon: TriangleAlert, tone: "text-danger", title: "Target is above what this universe can yield", body: `Expect at most ${range(f.maxLeads, num)} counted leads against a target of ${num(target)}.` }
      : f.feasibility === "tight"
        ? { icon: CircleAlert, tone: "text-warning", title: "Target is reachable, but tight", body: `The universe yields ${range(f.maxLeads, num)} leads; the low case falls short of ${num(target)}.` }
        : { icon: CircleCheck, tone: "text-success", title: "Target looks reachable", body: `The universe can yield ${range(f.maxLeads, num)} counted leads.` }

  const budgetNote =
    f.budgetFit === "over"
      ? `The forecast is above your ${usd(budget)} budget; it covers about ${range(f.affordableLeads, num)} leads.`
      : f.budgetFit === "tight"
        ? `The high case (${usd(f.cost.high)}) is above your ${usd(budget)} budget.`
        : `Fits your ${usd(budget)} budget with room to spare.`

  const suggestions = buildSuggestions(f, v, breakdown, actions)
  const VerdictIcon = verdict.icon

  return (
    <div className={cn("flex flex-col gap-4 transition-opacity", stale && "opacity-60")}>
      <dl className="grid gap-3 @xl:grid-cols-4">
        <Tile label="Qualified orgs" value={range(f.qualified, num)} hint={`of ≈ ${num(f.universe)} in the universe`} />
        <Tile label="Expected leads" value={range(f.expectedLeads, num)} hint={`target ${num(target)}`} />
        <Tile label="Forecast cost" value={range(f.cost, usd)} hint={`scans ${range(f.orgsToScan, num)} orgs`}>
          <Meter value={used} tone={budgetTone(used)} size="xs" label="Forecast high case as share of budget" valueText={`${usd(f.cost.high)} of ${usd(budget)}`} className="mt-1.5" />
        </Tile>
        <Tile label="Cost per lead" value={range(f.costPerLead, unit)} hint={f.costPerLead.high > (v.max_cpl_usd ?? Infinity) ? "above your max cost per lead" : "blended across tiers"} warn={f.costPerLead.high > (v.max_cpl_usd ?? Infinity)} />
      </dl>

      <TierMix forecast={f} />

      <div className="flex flex-col gap-2 rounded-md bg-muted/40 p-3">
        <p className="flex items-start gap-2 text-sm">
          <VerdictIcon aria-hidden className={cn("mt-0.5 size-4 shrink-0", verdict.tone)} />
          <span>
            <span className="font-medium">{verdict.title}.</span> <span className="text-muted-foreground">{verdict.body}</span>
          </span>
        </p>
        <p className="flex items-start gap-2 text-sm">
          {f.budgetFit === "ok" ? (
            <CircleCheck aria-hidden className="mt-0.5 size-4 shrink-0 text-success" />
          ) : (
            <CircleAlert aria-hidden className={cn("mt-0.5 size-4 shrink-0", f.budgetFit === "over" ? "text-danger" : "text-warning")} />
          )}
          <span className="text-muted-foreground">{budgetNote}</span>
        </p>
        {suggestions.length > 0 && (
          <div className="mt-1 flex flex-col gap-1.5 border-t pt-2.5">
            <p className="flex items-center gap-1.5 text-xs font-medium text-muted-foreground">
              <Lightbulb aria-hidden className="size-3.5" />
              Suggestions
            </p>
            <ul className="flex flex-wrap gap-1.5">
              {suggestions.map((s) => (
                <li key={s.id}>
                  {s.onApply ? (
                    <Button type="button" variant="outline" size="xs" onClick={s.onApply} className="h-7 font-normal">
                      {s.label}
                    </Button>
                  ) : (
                    <span className="inline-flex h-7 items-center rounded-md border border-dashed px-2 text-xs text-muted-foreground">{s.label}</span>
                  )}
                </li>
              ))}
            </ul>
          </div>
        )}
      </div>
    </div>
  )
}

function Tile({ label, value, hint, warn, children }: { label: string; value: string; hint: string; warn?: boolean; children?: React.ReactNode }) {
  return (
    <div className="flex flex-col rounded-md border p-3">
      <dt className="text-[11px] font-medium text-muted-foreground">{label}</dt>
      <dd className="flex flex-col">
        <span className="text-base font-semibold tracking-tight tabular-nums">{value}</span>
        <span className={cn("text-[11px] text-muted-foreground", warn && "text-warning-soft-foreground")}>{hint}</span>
        {children}
      </dd>
    </div>
  )
}

/** Thin segmented bar of expected leads by tier; legend carries tier codes and counts. */
function TierMix({ forecast: f }: { forecast: Forecast }) {
  const parts = f.byTier.filter((t) => t.count > 0)
  const total = parts.reduce((s, t) => s + t.count, 0)
  if (total === 0) return null
  const label = parts.map((t) => `${t.tier} ${formatNumber(t.count)}${t.counted ? "" : " (not counted)"}`).join(", ")
  return (
    <div className="flex flex-col gap-2">
      <p className="text-xs text-muted-foreground">
        Expected leads by contact tier <span className="text-foreground/70">(high case)</span>
      </p>
      <div role="img" aria-label={`Expected leads by tier: ${label}`} className="flex h-2 w-full gap-0.5">
        {parts.map((t) => (
          <div
            key={t.tier}
            title={`${t.tier} · ${TIER_META[t.tier].short}: ${formatNumber(t.count)}${t.counted ? "" : " (below minimum tier)"}`}
            className={cn("h-full rounded-full", !t.counted && "opacity-35")}
            style={{ width: `${(t.count / total) * 100}%`, backgroundColor: tierColor(t.tier) }}
          />
        ))}
      </div>
      <ul className="flex flex-wrap gap-x-3 gap-y-1.5" aria-hidden>
        {parts.map((t) => (
          <li key={t.tier} className={cn("flex items-center gap-1.5 text-xs", !t.counted && "opacity-60")}>
            <TierBadge tier={t.tier} size="sm" tooltip={false} />
            <span className="text-muted-foreground tabular-nums">
              {formatNumber(t.count)}
              {!t.counted && " · not counted"}
            </span>
          </li>
        ))}
      </ul>
    </div>
  )
}

function AssumptionsPopover({ forecast }: { forecast: Forecast }) {
  return (
    <Popover>
      <PopoverTrigger asChild>
        <Button type="button" variant="ghost" size="xs" className="text-muted-foreground">
          <Info aria-hidden />
          How we estimate
        </Button>
      </PopoverTrigger>
      <PopoverContent align="end" className="w-96 max-w-[calc(100vw-2rem)] text-sm">
        <p className="font-medium">Assumptions</p>
        <ul className="mt-2 flex list-disc flex-col gap-1.5 pl-4 text-xs text-muted-foreground">
          {forecast.assumptions.map((a) => (
            <li key={a}>{a}</li>
          ))}
        </ul>
        <p className="mt-3 text-xs text-muted-foreground">Ranges are low–high cases. The compiled spec on the next step carries the server’s own estimate.</p>
      </PopoverContent>
    </Popover>
  )
}

interface Suggestion {
  id: string
  label: string
  onApply?: () => void
}

function buildSuggestions(f: Forecast, v: WizardValues, breakdown: Map<string, IcpUniverse> | undefined, a: ForecastActions): Suggestion[] {
  const out: Suggestion[] = []
  const short = f.feasibility !== "on_track"
  if (short) {
    // Neighbouring ICPs, best first, that aren't selected yet.
    const seen = new Set<IcpKey>(v.icp_keys)
    const adjacent: IcpKey[] = []
    for (const k of v.icp_keys)
      for (const n of ADJACENT_ICPS[k] ?? [])
        if (!seen.has(n)) {
          seen.add(n)
          adjacent.push(n)
        }
    for (const k of adjacent.slice(0, 2)) {
      const u = breakdown?.get(k)
      out.push({ id: `icp-${k}`, label: `Add ${icpLabel(k).toLowerCase()}${u ? ` (+≈${formatNumber(u.count)} orgs)` : ""}`, onApply: v.icp_keys.length < 8 ? () => a.addIcp(k) : undefined })
    }
    if (v.recency_months < 24) out.push({ id: "recency", label: "Extend recency to 24 months", onApply: () => a.setRecency(24) })
    if (v.min_contact_tier && v.min_contact_tier !== "D") out.push({ id: "tier", label: "Count every contact tier", onApply: () => a.setMinTier(null) })
    if (!v.levers.social_rescue) out.push({ id: "rescue", label: "Turn on social rescue", onApply: a.enableSocialRescue })
    const neighbours = NEIGHBOUR_COUNTRIES[v.country].slice(0, 2).map((c) => getCountry(c).name)
    if (neighbours.length) out.push({ id: "country", label: `Add a country: duplicate for ${neighbours.join(" or ")} after saving` })
    if (f.maxLeads.low > 0) out.push({ id: "target", label: `Lower the target to ${formatNumber(f.maxLeads.low)}`, onApply: () => a.setTarget(f.maxLeads.low) })
  }
  if (f.budgetFit !== "ok" && f.cost.high > 0) {
    const needed = Math.ceil(f.cost.high)
    out.push({ id: "budget", label: `Raise the budget to ${formatUsd(needed, { precision: "whole" })}`, onApply: () => a.setBudget(needed) })
  }
  return out
}
