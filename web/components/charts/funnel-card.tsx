import { Funnel } from "lucide-react"

import { EmptyState } from "@/components/app/empty-state"
import { StatusBadge } from "@/components/app/status-badge"
import { formatNumber, formatPercent } from "@/lib/format"
import { IN_FLIGHT_STATUSES } from "@/lib/status"
import type { CampaignFunnel, FunnelStage, OrgStatus } from "@/lib/types"

import { BarList, TooltipFigures } from "./bar-list"
import { ChartCard } from "./chart-card"
import { ChartTable } from "./chart-table"

/** Plain-English stage names (pipeline order). */
export const FUNNEL_STAGE_LABEL: Record<FunnelStage["key"], { label: string; hint?: string }> = {
  universe: { label: "Discovered", hint: "In the universe for this country and these org types" },
  released: { label: "Released", hint: "Released in a wave for crawling" },
  fetched: { label: "Crawled", hint: "Website or social pages fetched" },
  prefiltered: { label: "Prefilter pass", hint: "Passed the lexicon prefilter" },
  qualified: { label: "LLM qualified", hint: "Verdict yes with verified evidence" },
  people_found: { label: "People found", hint: "At least one named decision-maker found" },
  lead_ready: { label: "Lead ready", hint: "Verified contact, counted as a lead" },
}

const ratio = (a: number, b: number) => (b > 0 ? a / b : null)

export function funnelTakeaway(stages: FunnelStage[]): string {
  const get = (k: FunnelStage["key"]) => stages.find((s) => s.key === k)?.count ?? 0
  const released = get("released")
  const qualified = get("qualified")
  const leads = get("lead_ready")
  if (released === 0) return `${formatNumber(get("universe"))} orgs discovered; none released yet.`
  return `${formatPercent(ratio(qualified, released))} of released orgs qualified, and ${formatPercent(ratio(leads, qualified))} of those became leads.`
}

const OUTCOME_STATUSES: OrgStatus[] = ["rejected", "uncertain", "no_contact", "failed", "parked"]

export function FunnelCard({ funnel, emptyAction }: { funnel: CampaignFunnel; emptyAction?: React.ReactNode }) {
  const stages = funnel.stages
  const universe = stages[0]?.count ?? 0
  const counts = Object.fromEntries(funnel.by_status.map((r) => [r.status, r.n_orgs])) as Partial<Record<OrgStatus, number>>
  const inFlight = IN_FLIGHT_STATUSES.reduce((s, k) => s + (counts[k] ?? 0), 0)

  if (universe === 0) {
    return (
      <ChartCard title="Pipeline funnel" description="Orgs reaching each stage of the pipeline.">
        <EmptyState
          icon={Funnel}
          size="sm"
          title="No organizations yet"
          description="Discovery (maps, registries) builds the universe when the campaign starts."
          action={emptyAction}
        />
      </ChartCard>
    )
  }

  const rows = stages.map((s, i) => {
    const prev = i > 0 ? stages[i - 1] : null
    const meta = FUNNEL_STAGE_LABEL[s.key]
    const step = prev ? ratio(s.count, prev.count) : null
    const ofTotal = ratio(s.count, universe)
    return {
      key: s.key,
      value: s.count,
      label: (
        <span className="flex min-w-0 items-baseline gap-2">
          <span className="truncate font-medium">{meta.label}</span>
        </span>
      ),
      figures: [formatNumber(s.count), formatPercent(ofTotal), prev ? formatPercent(step) : "—"],
      ariaLabel: `${meta.label}: ${formatNumber(s.count)} orgs, ${formatPercent(ofTotal)} of discovered${prev ? `, ${formatPercent(step)} of ${FUNNEL_STAGE_LABEL[prev.key].label.toLowerCase()}` : ""}`,
      tooltip: (
        <TooltipFigures
          title={meta.label}
          rows={[
            { value: formatNumber(s.count), label: "orgs" },
            { value: formatPercent(ofTotal, { digits: 1 }), label: "of discovered" },
            ...(prev ? [{ value: formatPercent(step, { digits: 1 }), label: `of ${FUNNEL_STAGE_LABEL[prev.key].label.toLowerCase()}` }] : []),
            ...(meta.hint ? [{ value: "", label: meta.hint }] : []),
          ]}
        />
      ),
    }
  })

  const table = (
    <ChartTable
      caption="Pipeline funnel by stage"
      columns={[{ label: "Stage" }, { label: "Orgs", align: "right" }, { label: "Of discovered", align: "right" }, { label: "Of previous stage", align: "right" }]}
      rows={stages.map((s, i) => ({
        key: s.key,
        cells: [
          FUNNEL_STAGE_LABEL[s.key].label,
          formatNumber(s.count),
          formatPercent(ratio(s.count, universe), { digits: 1 }),
          i > 0 ? formatPercent(ratio(s.count, stages[i - 1].count), { digits: 1 }) : "—",
        ],
      }))}
    />
  )

  const outcomes = OUTCOME_STATUSES.filter((st) => (counts[st] ?? 0) > 0)

  return (
    <ChartCard
      title="Pipeline funnel"
      description={funnelTakeaway(stages)}
      table={table}
      footer={
        <ul className="flex flex-wrap items-center gap-x-4 gap-y-2" aria-label="Orgs outside the funnel">
          <li className="inline-flex items-center gap-1.5">
            <span className="font-medium text-foreground tabular-nums">{formatNumber(inFlight)}</span> in progress
          </li>
          {outcomes.map((st) => (
            <li key={st} className="inline-flex items-center gap-1.5">
              <span className="font-medium text-foreground tabular-nums">{formatNumber(counts[st] ?? 0)}</span>
              <StatusBadge kind="org" status={st} variant="plain" size="sm" className="font-normal text-muted-foreground" />
            </li>
          ))}
        </ul>
      }
    >
      <BarList
        label="Orgs reaching each pipeline stage"
        nameHeader="Stage"
        track
        max={universe}
        columns={[
          { label: "Orgs", width: "w-12" },
          { label: "Of total", width: "w-14" },
          { label: "Step", width: "w-12" },
        ]}
        rows={rows}
      />
    </ChartCard>
  )
}
