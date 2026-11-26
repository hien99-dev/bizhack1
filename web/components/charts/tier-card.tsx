import { Contact } from "lucide-react"

import { EmptyState } from "@/components/app/empty-state"
import { TierBadge } from "@/components/app/tier-badge"
import { formatNumber, formatPercent, formatUsd } from "@/lib/format"
import { TIER_META } from "@/lib/tiers"
import type { TierBreakdown } from "@/lib/types"

import { BarList, TooltipFigures } from "./bar-list"
import { ChartCard } from "./chart-card"
import { ChartTable } from "./chart-table"

/**
 * Leads by contact tier. Tiers are ordinal, so they keep their natural order (A1 → D) and are
 * read from position + the tier badge text; one hue for every bar (a 6-step ordinal ramp can't
 * keep adjacent steps >= 0.06 L apart on the documented blue ramp).
 */
export function tierTakeaway(b: TierBreakdown): string {
  const get = (t: string) => b.rows.find((r) => r.tier === t)?.n_leads ?? 0
  const workEmail = get("A1") + get("A2")
  const freemail = get("B2")
  const parts = [`${formatPercent(b.total_leads ? workEmail / b.total_leads : null)} reach a named decision-maker at a work email (A1–A2)`]
  if (freemail > 0) parts.push(`${formatNumber(freemail)} free-mail ${freemail === 1 ? "contact is" : "contacts are"} flagged (B2)`)
  return `${parts.join("; ")}.`
}

export function TierCard({ breakdown, emptyAction }: { breakdown: TierBreakdown; emptyAction?: React.ReactNode }) {
  if (breakdown.total_leads === 0) {
    return (
      <ChartCard title="Leads by contact tier" description="How reachable each lead's decision-maker is.">
        <EmptyState
          icon={Contact}
          size="sm"
          title="No leads yet"
          description="Leads appear once qualified orgs have a named decision-maker or a usable org contact."
          action={emptyAction}
        />
      </ChartCard>
    )
  }
  const counted = breakdown.rows.reduce((s, r) => s + r.n_counted, 0)
  const rows = breakdown.rows.map((r) => {
    const meta = TIER_META[r.tier]
    return {
      key: r.tier,
      value: r.n_leads,
      label: (
        <>
          <TierBadge tier={r.tier} size="sm" tooltip={false} />
          <span className="truncate text-muted-foreground">{meta.short}</span>
        </>
      ),
      figures: [formatNumber(r.n_leads), formatPercent(r.share), formatUsd(r.cost_per_lead_usd, { precision: "unit" })],
      ariaLabel: `${r.tier}, ${meta.short}${meta.flagged ? ", free-mail flagged" : ""}: ${formatNumber(r.n_leads)} leads, ${formatPercent(r.share)} of leads, ${formatUsd(r.cost_per_lead_usd, { precision: "unit" })} per lead`,
      tooltip: (
        <TooltipFigures
          title={`${r.tier} · ${meta.description}`}
          rows={[
            { value: formatNumber(r.n_leads), label: `leads (${formatNumber(r.n_counted)} counted)` },
            { value: formatPercent(r.share, { digits: 1 }), label: "of all leads" },
            { value: formatUsd(r.cost_per_lead_usd, { precision: "unit" }), label: "cost per lead" },
          ]}
        />
      ),
    }
  })

  const table = (
    <ChartTable
      caption="Leads by contact tier"
      columns={[
        { label: "Tier" },
        { label: "Contact" },
        { label: "Leads", align: "right" },
        { label: "Counted", align: "right" },
        { label: "Share", align: "right" },
        { label: "Cost / lead", align: "right" },
      ]}
      rows={breakdown.rows.map((r) => ({
        key: r.tier,
        cells: [
          <TierBadge key="t" tier={r.tier} size="sm" tooltip={false} />,
          TIER_META[r.tier].short,
          formatNumber(r.n_leads),
          formatNumber(r.n_counted),
          formatPercent(r.share, { digits: 1 }),
          formatUsd(r.cost_per_lead_usd, { precision: "unit" }),
        ],
      }))}
      footer={["Total", "", formatNumber(breakdown.total_leads), formatNumber(counted), "100%", ""]}
    />
  )

  return (
    <ChartCard
      title="Leads by contact tier"
      description={tierTakeaway(breakdown)}
      table={table}
      footer={
        <span>
          <span className="font-medium text-foreground tabular-nums">{formatNumber(breakdown.total_leads)}</span> leads ·{" "}
          <span className="font-medium text-foreground tabular-nums">{formatNumber(counted)}</span> count toward the target
        </span>
      }
    >
      <BarList
        label="Leads per contact tier"
        nameHeader="Tier"
        columns={[
          { label: "Leads", width: "w-10" },
          { label: "Share", width: "w-10" },
          { label: "Per lead", width: "w-14" },
        ]}
        rows={rows}
      />
    </ChartCard>
  )
}
