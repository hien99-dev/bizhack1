import { Receipt } from "lucide-react"

import { EmptyState } from "@/components/app/empty-state"
import { formatNumber, formatPercent, formatUsd } from "@/lib/format"
import type { SpendByProvider } from "@/lib/types"

import { BarList, TooltipFigures } from "./bar-list"
import { ChartCard } from "./chart-card"
import { ChartTable } from "./chart-table"
import { formatSpend, providerLabel, providerRole } from "./format"

/** Max rows before the tail folds into "Other" (never more hues — this list is single-hue anyway). */
const MAX_ROWS = 7

export function providerTakeaway(providers: SpendByProvider[], total: number): string {
  const top = providers[0]
  if (!top || total <= 0) return "No paid provider calls yet."
  const role = providerRole(top.provider)
  return `${providerLabel(top.provider)}${role ? ` (${role})` : ""} is ${formatPercent(top.spend_usd / total)} of spend at ${formatUsd(top.unit_cost_usd, { precision: "unit" })} per call.`
}

export function ProviderSpendCard({ providers, total }: { providers: SpendByProvider[]; total: number }) {
  if (providers.length === 0) {
    return (
      <ChartCard title="Spend by provider" description="Where the budget goes.">
        <EmptyState icon={Receipt} size="sm" title="No provider calls yet" description="Costs appear here as soon as the pipeline calls a paid provider." />
      </ChartCard>
    )
  }
  const sorted = [...providers].sort((a, b) => b.spend_usd - a.spend_usd)
  const head = sorted.slice(0, sorted.length > MAX_ROWS ? MAX_ROWS - 1 : MAX_ROWS)
  const tail = sorted.slice(head.length)
  const items = tail.length
    ? [
        ...head,
        tail.reduce<SpendByProvider>(
          (acc, p) => ({
            ...acc,
            n_calls: acc.n_calls + p.n_calls,
            n_cache_hits: acc.n_cache_hits + p.n_cache_hits,
            n_errors: acc.n_errors + p.n_errors,
            spend_usd: acc.spend_usd + p.spend_usd,
          }),
          { provider: "__other", n_calls: 0, n_cache_hits: 0, n_errors: 0, spend_usd: 0, unit_cost_usd: null },
        ),
      ]
    : head
  const name = (p: SpendByProvider) => (p.provider === "__other" ? `Other (${tail.length})` : providerLabel(p.provider))
  const share = (p: SpendByProvider) => (total > 0 ? p.spend_usd / total : null)
  const unit = (p: SpendByProvider) => (p.unit_cost_usd === null ? "—" : formatUsd(p.unit_cost_usd, { precision: "unit" }))

  const rows = items.map((p) => {
    const role = p.provider === "__other" ? tail.map((t) => providerLabel(t.provider)).join(", ") : providerRole(p.provider)
    return {
      key: p.provider,
      value: p.spend_usd,
      label: (
        <span className="flex min-w-0 items-baseline gap-2">
          <span className="shrink-0 font-medium">{name(p)}</span>
          {role && <span className="truncate text-xs text-muted-foreground">{role}</span>}
        </span>
      ),
      figures: [formatSpend(p.spend_usd), formatPercent(share(p)), unit(p)],
      ariaLabel: `${name(p)}: ${formatSpend(p.spend_usd)}, ${formatPercent(share(p))} of spend, ${formatNumber(p.n_calls)} calls, ${unit(p)} per call`,
      tooltip: (
        <TooltipFigures
          title={role ? `${name(p)} · ${role}` : name(p)}
          rows={[
            { value: formatSpend(p.spend_usd), label: `${formatPercent(share(p), { digits: 1 })} of spend` },
            { value: formatNumber(p.n_calls), label: "calls" },
            { value: unit(p), label: "per billable call" },
            ...(p.n_cache_hits ? [{ value: formatNumber(p.n_cache_hits), label: "cache hits (free)" }] : []),
            ...(p.n_errors ? [{ value: formatNumber(p.n_errors), label: p.n_errors === 1 ? "error" : "errors" }] : []),
          ]}
        />
      ),
    }
  })

  const table = (
    <ChartTable
      caption="Spend by provider"
      columns={[
        { label: "Provider" },
        { label: "Spend", align: "right" },
        { label: "Share", align: "right" },
        { label: "Calls", align: "right" },
        { label: "Cache hits", align: "right" },
        { label: "Errors", align: "right" },
        { label: "Per call", align: "right" },
      ]}
      rows={sorted.map((p) => ({
        key: p.provider,
        cells: [
          providerLabel(p.provider),
          formatSpend(p.spend_usd),
          formatPercent(share(p), { digits: 1 }),
          formatNumber(p.n_calls),
          formatNumber(p.n_cache_hits),
          formatNumber(p.n_errors),
          unit(p),
        ],
      }))}
      footer={[
        "Total",
        formatSpend(total),
        "100%",
        formatNumber(sorted.reduce((s, p) => s + p.n_calls, 0)),
        formatNumber(sorted.reduce((s, p) => s + p.n_cache_hits, 0)),
        formatNumber(sorted.reduce((s, p) => s + p.n_errors, 0)),
        "",
      ]}
    />
  )

  return (
    <ChartCard title="Spend by provider" description={providerTakeaway(sorted, total)} table={table}>
      <BarList
        label="Spend per provider, largest first"
        nameHeader="Provider"
        columns={[
          { label: "Spend", width: "w-16" },
          { label: "Share", width: "w-10" },
          { label: "Per call", width: "w-16" },
        ]}
        rows={rows}
      />
    </ChartCard>
  )
}
