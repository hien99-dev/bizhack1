"use client"

import { ChevronRight, LoaderCircle } from "lucide-react"
import { useFormContext, useWatch } from "react-hook-form"

import { TierBadge } from "@/components/app/tier-badge"
import { areaLabel, getCountry } from "@/lib/countries"
import { formatNumber, formatUsd } from "@/lib/format"
import { icpLabel } from "@/lib/seed/icps"
import { personaLabel } from "@/lib/seed/personas"
import type { UniverseEstimate } from "@/lib/types"
import { cn } from "@/lib/utils"

import { computeForecast, formatRange } from "./forecast"
import type { AsyncValue } from "./use-universe"
import { LINKEDIN_OPTIONS, STEPS, type StepSlug, type WizardValues } from "./wizard-model"
import { NotSet } from "./wizard-ui"

/** Sticky side panel (wide screens): the campaign as it is being built, each block links to its step. */
export function WizardSummary({
  estimate,
  current,
  reachable,
  onEdit,
}: {
  estimate: AsyncValue<UniverseEstimate>
  current: number
  reachable: number
  onEdit: (slug: StepSlug) => void
}) {
  const { control } = useFormContext<WizardValues>()
  const v = useWatch({ control }) as WizardValues
  const pack = getCountry(v.country)
  const e = estimate.data
  const forecast = e && v.icp_keys.length ? computeForecast(v, e) : null
  const linkedin = LINKEDIN_OPTIONS.find((o) => o.value === v.linkedin_mode)
  const idx = (slug: StepSlug) => STEPS.findIndex((s) => s.slug === slug)

  const blockState = (slug: StepSlug) => ({ slug, enabled: idx(slug) <= reachable && idx(slug) !== current, active: idx(slug) === current, onEdit })

  return (
    <section aria-label="Campaign summary" className="rounded-xl border bg-card">
      <h2 className="border-b px-4 py-3 text-sm font-semibold">Summary</h2>
      <ul className="flex flex-col gap-0.5 p-1.5">
        <SummaryBlock {...blockState("country")} title="Country">
          <span className="flex items-center gap-1.5">
            <span aria-hidden>{pack.flag}</span>
            {pack.name}
          </span>
        </SummaryBlock>
        <SummaryBlock {...blockState("organizations")} title="Organizations">
          {v.icp_keys.length ? (
            <span className="flex flex-col gap-1">
              <span className="line-clamp-2">{v.icp_keys.map(icpLabel).join(", ")}</span>
              <span className="line-clamp-2 text-xs text-muted-foreground">
                {v.areas?.length ? `In ${v.areas.map((a) => areaLabel(v.country, a)).join(", ")}` : "Whole country"}
                {v.max_places ? ` · max ${formatNumber(v.max_places)} places per run` : ""}
              </span>
              <span className="flex items-center gap-1 text-xs text-muted-foreground tabular-nums">
                {e ? `≈ ${formatNumber(e.total)} orgs in the universe` : "Estimating…"}
                {estimate.loading && <LoaderCircle aria-hidden className="size-3 motion-safe:animate-spin" />}
              </span>
            </span>
          ) : (
            <NotSet />
          )}
        </SummaryBlock>
        <SummaryBlock {...blockState("condition")} title="Condition">
          {v.condition_text?.trim() ? (
            <span className="flex flex-col gap-0.5">
              <span className="line-clamp-3">“{v.condition_text.trim()}”</span>
              <span className="text-xs text-muted-foreground">Last {v.recency_months} months</span>
            </span>
          ) : (
            <NotSet />
          )}
        </SummaryBlock>
        <SummaryBlock {...blockState("people")} title="People">
          {v.personas.length ? (
            <span className="flex flex-col gap-0.5">
              <span className="line-clamp-2">{v.personas.map((p) => personaLabel(p)).join(", ")}</span>
              <span className="text-xs text-muted-foreground">
                {v.max_people_per_org === 1 ? "1 person" : `Up to ${v.max_people_per_org}`} per org · LinkedIn {linkedin?.value === "off" ? "off" : linkedin?.value === "apify" ? "via Apify" : "via X-ray"}
              </span>
            </span>
          ) : (
            <NotSet />
          )}
        </SummaryBlock>
        <SummaryBlock {...blockState("target")} title="Target & budget">
          <span className="flex flex-col gap-0.5">
            <span className="tabular-nums">
              {Number.isFinite(v.lead_target) ? formatNumber(v.lead_target) : "—"} leads · {Number.isFinite(v.budget_usd) ? formatUsd(v.budget_usd) : "—"}
            </span>
            {v.min_contact_tier && (
              <span className="flex items-center gap-1 text-xs text-muted-foreground">
                Min tier <TierBadge tier={v.min_contact_tier} size="sm" tooltip={false} />
              </span>
            )}
          </span>
        </SummaryBlock>
      </ul>
      {forecast && (
        <div className="flex flex-col gap-2 border-t px-4 py-3">
          <p className="text-[11px] font-medium text-muted-foreground">Forecast</p>
          <dl className="grid grid-cols-2 gap-2 text-sm">
            <div>
              <dt className="text-[11px] text-muted-foreground">Expected leads</dt>
              <dd className="font-medium tabular-nums">
                {formatRange(forecast.expectedLeads, (n) => formatNumber(n))}
              </dd>
            </div>
            <div>
              <dt className="text-[11px] text-muted-foreground">Cost</dt>
              <dd className="font-medium tabular-nums">
                {formatRange(forecast.cost, (n) => formatUsd(n))}
              </dd>
            </div>
            <div className="col-span-2">
              <dt className="text-[11px] text-muted-foreground">Cost per lead</dt>
              <dd className="font-medium tabular-nums">
                {formatRange(forecast.costPerLead, (n) => formatUsd(n, { precision: "unit" }))}
              </dd>
            </div>
          </dl>
          {forecast.feasibility !== "on_track" && (
            <p className={cn("text-xs", forecast.feasibility === "short" ? "text-danger-soft-foreground" : "text-warning-soft-foreground")}>
              {forecast.feasibility === "short" ? "Target is above the expected maximum." : "Target is tight for this universe."}
            </p>
          )}
        </div>
      )}
    </section>
  )
}

function SummaryBlock({
  slug,
  title,
  enabled,
  active,
  onEdit,
  children,
}: {
  slug: StepSlug
  title: string
  enabled: boolean
  active: boolean
  onEdit: (slug: StepSlug) => void
  children: React.ReactNode
}) {
  return (
    <li>
      <button
        type="button"
        disabled={!enabled}
        onClick={() => onEdit(slug)}
        aria-label={enabled ? `Edit ${title.toLowerCase()}` : undefined}
        className={cn(
          "group/sum flex w-full flex-col gap-1 rounded-md px-3 py-2.5 text-left outline-none focus-visible:ring-[3px] focus-visible:ring-ring/50",
          enabled && "hover:bg-accent/60",
          active && "bg-muted/50",
        )}
      >
        <span className="flex items-center justify-between text-[11px] font-medium text-muted-foreground">
          {title}
          {enabled && <ChevronRight aria-hidden className="size-3.5 opacity-0 transition-opacity group-hover/sum:opacity-100 group-focus-visible/sum:opacity-100" />}
        </span>
        <span className="text-sm">{children}</span>
      </button>
    </li>
  )
}
