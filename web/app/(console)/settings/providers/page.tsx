import { Activity, CircleCheck, CircuitBoard, ReceiptText, TriangleAlert } from "lucide-react"
import type { Metadata } from "next"

import { EmptyState } from "@/components/app/empty-state"
import { Money, Num } from "@/components/app/format"
import { StatGrid, StatTile } from "@/components/app/stat-tile"
import { PROVIDER_CAPABILITIES } from "@/components/settings/provider-meta"
import { ProviderRoutesForm } from "@/components/settings/provider-routes-form"
import { getDataSource } from "@/lib/data"
import { formatPercent, pluralize } from "@/lib/format"

export const metadata: Metadata = { title: "Provider routes" }

export default async function ProvidersSettingsPage() {
  const ds = getDataSource()
  const [allRoutes, spend] = await Promise.all([
    ds.listProviderRoutes(),
    // Usage is secondary: if the ledger can't be read, the routes still render.
    ds.getSpendOverview({ days: 1 }).catch(() => null),
  ])
  const routes = allRoutes.filter((r) => PROVIDER_CAPABILITIES.has(r.capability))

  if (routes.length === 0) {
    return (
      <EmptyState
        icon={CircuitBoard}
        title="No provider routes yet"
        description="Routes are seeded from the pipeline's routes.yaml. Run the pipeline's migrations and seed, then reload this page."
        bordered
      />
    )
  }

  const providers = new Set(routes.map((r) => r.provider))
  const usage = spend ? spend.by_provider.filter((p) => providers.has(p.provider)) : null
  const enabled = routes.filter((r) => r.enabled).length
  const degraded = routes.filter((r) => r.circuit_state === "half_open").length
  const open = routes.filter((r) => r.circuit_state === "open").length
  const calls = usage?.reduce((s, p) => s + p.n_calls, 0) ?? null
  const errors = usage?.reduce((s, p) => s + p.n_errors, 0) ?? 0
  const cacheHits = usage?.reduce((s, p) => s + p.n_cache_hits, 0) ?? 0
  const spent = usage?.reduce((s, p) => s + p.spend_usd, 0) ?? null

  return (
    <div className="flex flex-col gap-6">
      <StatGrid columns={4}>
        <StatTile
          label="Active routes"
          value={
            <>
              {enabled}
              <span className="text-base font-normal text-muted-foreground"> / {routes.length}</span>
            </>
          }
          hint={`across ${pluralize(providers.size, "provider")}`}
          icon={CircuitBoard}
        />
        <StatTile
          label="Circuit health"
          value={degraded + open === 0 ? "All healthy" : pluralize(degraded + open, "issue")}
          hint={degraded + open === 0 ? "No tripped circuits" : `${degraded} degraded · ${open} open`}
          icon={degraded + open === 0 ? CircleCheck : TriangleAlert}
          info="Each adapter has a circuit breaker. Degraded means it is probing after failures; open means calls skip to the next adapter."
        />
        <StatTile
          label="Provider spend · 24 h"
          value={spent === null ? "—" : <Money value={spent} className="normal-nums" />}
          hint={spent === null ? "Ledger unavailable" : "LLM spend is on the Models tab"}
          icon={ReceiptText}
        />
        <StatTile
          label="Calls · 24 h"
          value={calls === null ? "—" : <Num value={calls} />}
          hint={calls ? `${formatPercent(cacheHits / calls)} cache hits · ${errors} failed` : calls === 0 ? "No calls in the last 24 h" : "Ledger unavailable"}
          icon={Activity}
        />
      </StatGrid>
      <ProviderRoutesForm routes={routes} usage={usage} />
    </div>
  )
}
