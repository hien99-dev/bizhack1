import { ChartColumnStacked } from "lucide-react"

import { EmptyState } from "@/components/app/empty-state"
import { STAGE_LABEL } from "@/lib/chart"
import { formatDate, formatPercent } from "@/lib/format"
import { PIPELINE_STAGES, type SpendByDay } from "@/lib/types"

import { ChartCard } from "./chart-card"
import { ChartTable } from "./chart-table"
import { formatSpend } from "./format"
import { SPEND_PHASES } from "./palette"
import { SpendOverTimeChart } from "./spend-over-time-chart"
import { toPhaseRows } from "./spend-rows"

export function spendTakeaway(days: SpendByDay[]): string {
  const rows = toPhaseRows(days)
  const total = rows.reduce((s, r) => s + r.total, 0)
  if (total <= 0) return "No spend yet."
  const recent = rows.slice(-7)
  const avg = recent.reduce((s, r) => s + r.total, 0) / Math.max(1, recent.length)
  const phaseTotals = SPEND_PHASES.map((p) => ({ p, v: rows.reduce((s, r) => s + r[p.key], 0) })).sort((a, b) => b.v - a.v)
  const lead = phaseTotals[0]
  const share = `${lead.p.label} is ${formatPercent(lead.v / total)} of spend`
  return recent.length > 1 ? `${share}; the last ${recent.length} days averaged ${formatSpend(avg)} a day.` : `${share} so far.`
}

/** Daily spend by phase, with a per-stage table twin. */
export function SpendOverTimeCard({ days, height = 240 }: { days: SpendByDay[]; height?: number }) {
  const total = days.reduce((s, d) => s + d.spend_usd, 0)
  if (days.length === 0 || total <= 0) {
    return (
      <ChartCard title="Spend over time" description="Daily spend by pipeline phase.">
        <EmptyState icon={ChartColumnStacked} size="sm" title="No spend yet" description="Daily spend appears once the pipeline starts calling providers." />
      </ChartCard>
    )
  }
  const stages = PIPELINE_STAGES.filter((s) => days.some((d) => (d.by_stage[s] ?? 0) > 0))
  const table = (
    <ChartTable
      caption="Daily spend by pipeline stage"
      columns={[{ label: "Date" }, ...stages.map((s) => ({ label: STAGE_LABEL[s], align: "right" as const })), { label: "Total", align: "right" }]}
      rows={[...days].reverse().map((d) => ({
        key: d.date,
        cells: [formatDate(d.date), ...stages.map((s) => ((d.by_stage[s] ?? 0) > 0 ? formatSpend(d.by_stage[s]) : "—")), formatSpend(d.spend_usd)],
      }))}
      footer={["Total", ...stages.map((s) => formatSpend(days.reduce((sum, d) => sum + (d.by_stage[s] ?? 0), 0))), formatSpend(total)]}
    />
  )
  return (
    <ChartCard title="Spend over time" description={spendTakeaway(days)} table={table}>
      <SpendOverTimeChart days={days} height={height} />
    </ChartCard>
  )
}
