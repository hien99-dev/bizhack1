import { CalendarClock, Cpu, ReceiptText, Sparkles } from "lucide-react"
import type { Metadata } from "next"

import { EmptyState } from "@/components/app/empty-state"
import { Money } from "@/components/app/format"
import { StatGrid, StatTile } from "@/components/app/stat-tile"
import { MODEL_NOTICES, MODEL_TASKS } from "@/components/settings/model-meta"
import { ModelRoutesForm } from "@/components/settings/model-routes-form"
import { getDataSource } from "@/lib/data"
import { formatDate, formatNumber, formatUsd, pluralize } from "@/lib/format"

export const metadata: Metadata = { title: "Model routes" }

/** Ledger provider names that carry LLM spend. */
const LLM_PROVIDERS = new Set(["openrouter", "google_byok", "vertex_eu", "mistral_eu", "google", "vertex", "mistral"])

export default async function ModelsSettingsPage() {
  const ds = getDataSource()
  const [routes, spend] = await Promise.all([ds.listModelRoutes(), ds.getSpendOverview({ days: 1 }).catch(() => null)])

  if (routes.length === 0) {
    return (
      <EmptyState
        icon={Cpu}
        title="No model routes yet"
        description="Model routes are seeded from the pipeline's routes.yaml. Seed the database, then reload this page."
        bordered
      />
    )
  }

  const routedTasks = MODEL_TASKS.filter((t) => routes.some((r) => r.purpose === t.purpose && r.enabled)).length
  const llm = spend?.by_provider.filter((p) => LLM_PROVIDERS.has(p.provider)) ?? null
  const llmSpend = llm?.reduce((s, p) => s + p.spend_usd, 0) ?? null
  const llmCalls = llm?.reduce((s, p) => s + p.n_calls, 0) ?? null
  const affected = MODEL_NOTICES.filter((n) => routes.some((r) => n.match.test(r.model_id))).sort((a, b) => a.date.localeCompare(b.date))

  return (
    <div className="flex flex-col gap-6">
      <StatGrid columns={4}>
        <StatTile
          label="Tasks routed"
          value={
            <>
              {routedTasks}
              <span className="text-base font-normal text-muted-foreground"> / {MODEL_TASKS.length}</span>
            </>
          }
          hint={`${pluralize(routes.length, "route")} in total`}
          icon={Sparkles}
          info="Code refers to task names, never model IDs. Each task tries its routes in order and falls back on schema failures or errors."
        />
        <StatTile
          label="LLM spend · 24 h"
          value={llmSpend === null ? "—" : <Money value={llmSpend} className="normal-nums" />}
          hint={llmSpend === null ? "Ledger unavailable" : "OpenRouter and direct endpoints"}
          icon={ReceiptText}
        />
        <StatTile
          label="LLM calls · 24 h"
          value={llmCalls === null ? "—" : formatNumber(llmCalls)}
          hint={llmCalls && llmSpend !== null ? `${formatUsd(llmSpend / llmCalls, { precision: "unit" })} per call on average` : "No calls in the last 24 h"}
          icon={Cpu}
        />
        <StatTile
          label="Upcoming model changes"
          value={affected.length === 0 ? "None" : pluralize(affected.length, "change")}
          hint={affected.length > 0 ? `Next on ${formatDate(`${affected[0].date}T12:00:00Z`)}` : "No routes affected"}
          icon={CalendarClock}
        />
      </StatGrid>
      <ModelRoutesForm routes={routes} />
    </div>
  )
}
