"use client"

import { CircleAlert, Receipt, SearchX } from "lucide-react"
import { useMemo, useState } from "react"

import { EmptyState } from "@/components/app/empty-state"
import { RelativeTime } from "@/components/app/format"
import { SectionCard } from "@/components/app/section-card"
import { formatSpend, providerLabel, providerRole } from "@/components/charts/format"
import { Button } from "@/components/ui/button"
import { Switch } from "@/components/ui/switch"
import { STAGE_LABEL } from "@/lib/chart"
import { formatNumber, formatPercent, formatUsd } from "@/lib/format"
import { PIPELINE_STAGES, type CampaignSpendRow, type PipelineStage } from "@/lib/types"
import { cn } from "@/lib/utils"

import { FacetFilter } from "./filters"

/**
 * The cost ledger rolled up per provider × stage (v_campaign_spend): calls, cache hits, errors,
 * estimated vs billed cost and the effective cost per call. Filters are local (small data).
 */
export function ProviderLedger({ rows, totalUsd }: { rows: CampaignSpendRow[]; totalUsd: number }) {
  const [stages, setStages] = useState<string[]>([])
  const [providers, setProviders] = useState<string[]>([])
  const [errorsOnly, setErrorsOnly] = useState(false)

  const providerOptions = useMemo(() => {
    const m = new Map<string, number>()
    for (const r of rows) m.set(r.provider, (m.get(r.provider) ?? 0) + r.n_calls)
    return [...m.entries()].sort((a, b) => b[1] - a[1]).map(([p, n]) => ({ value: p, label: providerLabel(p), count: n }))
  }, [rows])
  const stageOptions = useMemo(
    () =>
      PIPELINE_STAGES.filter((s) => rows.some((r) => r.stage === s)).map((s) => ({
        value: s,
        label: STAGE_LABEL[s],
        count: rows.filter((r) => r.stage === s).reduce((n, r) => n + r.n_calls, 0),
      })),
    [rows],
  )

  const visible = rows
    .filter((r) => (stages.length ? stages.includes(r.stage) : true))
    .filter((r) => (providers.length ? providers.includes(r.provider) : true))
    .filter((r) => (errorsOnly ? r.n_errors > 0 : true))
    .sort((a, b) => PIPELINE_STAGES.indexOf(a.stage) - PIPELINE_STAGES.indexOf(b.stage) || b.spend_usd - a.spend_usd)
  const filtered = stages.length > 0 || providers.length > 0 || errorsOnly
  const sum = (k: "n_calls" | "n_cache_hits" | "n_errors" | "spend_usd") => visible.reduce((s, r) => s + r[k], 0)
  const clear = () => {
    setStages([])
    setProviders([])
    setErrorsOnly(false)
  }

  return (
    <SectionCard
      title="Provider ledger"
      description={`Every provider call, grouped by provider and pipeline stage · ${formatSpend(totalUsd)} total`}
      contentClassName="flex flex-col gap-3 px-0"
    >
      {rows.length === 0 ? (
        <div className="px-5">
          <EmptyState icon={Receipt} size="sm" title="No provider calls yet" description="Calls are logged as soon as the pipeline compiles the spec or crawls an org." />
        </div>
      ) : (
        <>
          <div className="flex flex-wrap items-center gap-2 px-5" role="group" aria-label="Filter the ledger">
            <FacetFilter label="Stage" options={stageOptions} selected={stages} onChange={setStages} />
            <FacetFilter label="Provider" options={providerOptions} selected={providers} onChange={setProviders} />
            <label className="inline-flex h-8 items-center gap-2 px-1 text-sm">
              <Switch checked={errorsOnly} onCheckedChange={setErrorsOnly} aria-label="Only rows with errors" />
              With errors
            </label>
            {filtered && (
              <Button variant="ghost" size="sm" onClick={clear}>
                Clear filters
              </Button>
            )}
          </div>
          <div className="overflow-x-auto border-t" role="region" aria-label="Provider ledger" tabIndex={0}>
            <table className="w-full min-w-[880px] border-separate border-spacing-0 text-sm">
              <caption className="sr-only">Provider calls and cost by provider and stage</caption>
              <thead>
                <tr className="text-xs text-muted-foreground">
                  {[
                    ["Provider", "left", "pl-5"],
                    ["Stage", "left", ""],
                    ["Calls", "right", ""],
                    ["Cache hits", "right", ""],
                    ["Errors", "right", ""],
                    ["Estimated", "right", ""],
                    ["Billed", "right", ""],
                    ["Spend", "right", ""],
                    ["Per call", "right", ""],
                    ["Last call", "right", "pr-5"],
                  ].map(([label, align, pad]) => (
                    <th key={label} scope="col" className={cn("h-9 border-b bg-muted/40 px-3 font-medium whitespace-nowrap", align === "right" ? "text-right" : "text-left", pad)}>
                      {label}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {visible.length === 0 ? (
                  <tr>
                    <td colSpan={10} className="p-0">
                      <EmptyState
                        icon={SearchX}
                        size="sm"
                        bordered={false}
                        title="No ledger rows match"
                        action={
                          <Button variant="outline" size="sm" onClick={clear}>
                            Clear filters
                          </Button>
                        }
                      />
                    </td>
                  </tr>
                ) : (
                  visible.map((r) => {
                    const billable = r.n_calls - r.n_cache_hits
                    const perCall = billable > 0 && r.spend_usd > 0 ? r.spend_usd / billable : null
                    const role = providerRole(r.provider)
                    return (
                      <tr key={`${r.provider}-${r.stage}`} className="hover:bg-muted/40">
                        <th scope="row" className="h-11 border-b px-3 pl-5 text-left font-medium whitespace-nowrap">
                          {providerLabel(r.provider)}
                          {role && <span className="ml-2 text-xs font-normal text-muted-foreground">{role}</span>}
                        </th>
                        <td className="h-11 border-b px-3 whitespace-nowrap">{STAGE_LABEL[r.stage as PipelineStage] ?? r.stage}</td>
                        <td className="h-11 border-b px-3 text-right tabular-nums">{formatNumber(r.n_calls)}</td>
                        <td className="h-11 border-b px-3 text-right text-muted-foreground tabular-nums">
                          {r.n_cache_hits ? `${formatNumber(r.n_cache_hits)} · ${formatPercent(r.n_cache_hits / r.n_calls)}` : "—"}
                        </td>
                        <td className="h-11 border-b px-3 text-right tabular-nums">
                          {r.n_errors ? (
                            <span className="inline-flex items-center gap-1 text-danger-soft-foreground">
                              <CircleAlert aria-hidden className="size-3.5" />
                              {formatNumber(r.n_errors)}
                              <span className="sr-only">{r.n_errors === 1 ? "error" : "errors"}</span>
                            </span>
                          ) : (
                            <span className="text-muted-foreground">0</span>
                          )}
                        </td>
                        <td className="h-11 border-b px-3 text-right text-muted-foreground tabular-nums">{formatSpend(r.est_usd)}</td>
                        <td className="h-11 border-b px-3 text-right text-muted-foreground tabular-nums">{r.actual_usd === null ? "—" : formatSpend(r.actual_usd)}</td>
                        <td className="h-11 border-b px-3 text-right font-medium tabular-nums">{formatSpend(r.spend_usd)}</td>
                        <td className="h-11 border-b px-3 text-right tabular-nums">{perCall === null ? "—" : formatUsd(perCall, { precision: "unit" })}</td>
                        <td className="h-11 border-b px-3 pr-5 text-right text-muted-foreground">
                          <RelativeTime date={r.last_call_at} />
                        </td>
                      </tr>
                    )
                  })
                )}
              </tbody>
              {visible.length > 0 && (
                <tfoot>
                  <tr className="font-medium">
                    <td className="h-10 px-3 pl-5" colSpan={2}>
                      {filtered ? "Filtered total" : "Total"}
                    </td>
                    <td className="h-10 px-3 text-right tabular-nums">{formatNumber(sum("n_calls"))}</td>
                    <td className="h-10 px-3 text-right tabular-nums">{formatNumber(sum("n_cache_hits"))}</td>
                    <td className="h-10 px-3 text-right tabular-nums">{formatNumber(sum("n_errors"))}</td>
                    <td className="h-10 px-3" />
                    <td className="h-10 px-3" />
                    <td className="h-10 px-3 text-right tabular-nums">{formatSpend(sum("spend_usd"))}</td>
                    <td className="h-10 px-3 pr-5" colSpan={2} />
                  </tr>
                </tfoot>
              )}
            </table>
          </div>
        </>
      )}
    </SectionCard>
  )
}
