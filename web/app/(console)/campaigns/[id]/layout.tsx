import { notFound } from "next/navigation"
import { Suspense } from "react"

import { CountryBadge } from "@/components/app/country-badge"
import { RelativeTime } from "@/components/app/format"
import { PageContainer, PageHeader, PageHeaderSkeleton } from "@/components/app/page-header"
import { TabNav } from "@/components/app/tab-nav"
import { Skeleton } from "@/components/ui/skeleton"
import { LiveRefresh } from "@/components/app/live-refresh"
import { areaLabel } from "@/lib/countries"
import { getDataSource, loadCampaign } from "@/lib/data"
import { icpLabel } from "@/lib/seed/icps"

import { CampaignActions } from "./_components/campaign-actions"
import { CampaignStatusBadge, CampaignStatusProvider } from "./_components/campaign-status"
import { CommandPill } from "./_components/command-pill"

/**
 * Campaign detail chrome: breadcrumbs, title + condition, status/meta, actions and route tabs.
 * Tab pages render only their section content (this layout provides the PageContainer).
 */
export default function CampaignLayout({ children, params }: { children: React.ReactNode; params: Promise<{ id: string }> }) {
  return (
    <PageContainer>
      <Suspense fallback={<CampaignHeaderSkeleton />}>
        <CampaignHeader params={params} />
      </Suspense>
      {children}
    </PageContainer>
  )
}

function CampaignHeaderSkeleton() {
  return (
    <div className="flex flex-col gap-4">
      <PageHeaderSkeleton withBreadcrumbs />
      <div className="flex gap-3" aria-hidden>
        <Skeleton className="h-6 w-20 rounded-full" />
        <Skeleton className="h-6 w-28" />
        <Skeleton className="h-6 w-48" />
      </div>
      <Skeleton className="h-10 w-full max-w-lg" />
    </div>
  )
}

async function CampaignHeader({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params
  const [c, commands] = await Promise.all([loadCampaign(id), getDataSource().listCommands(id, { limit: 1 })])
  if (!c) notFound()
  const base = `/campaigns/${c.id}`
  const lastCommand = commands[0] ?? null
  const queued = lastCommand && (lastCommand.status === "pending" || lastCommand.status === "running") ? lastCommand : null
  const live = c.status === "running" || c.stats.commands_pending > 0
  return (
    <CampaignStatusProvider campaignId={c.id} status={c.status}>
      <div className="flex flex-col gap-4">
        <PageHeader
          breadcrumbs={[{ label: "Campaigns", href: "/campaigns" }, { label: c.name }]}
          title={c.name}
          description={
            <>
              <span className="font-medium text-foreground">Condition:</span> {c.condition_text.replace(/\.$/, "")}
              <span> · evidence from the last {c.recency_months} months</span>
            </>
          }
          actions={
            <CampaignActions
              id={c.id}
              name={c.name}
              budgetUsd={c.budget_usd}
              spendUsd={c.stats.spend_usd}
              leadTarget={c.lead_target}
              maxCplUsd={c.max_cpl_usd}
              leadsTotal={c.stats.leads_total}
              candidates={Math.max(0, c.stats.orgs_total - c.stats.orgs_released)}
              queued={queued ? { kind: queued.kind, status: queued.status } : null}
            />
          }
          meta={
            <>
              <CampaignStatusBadge />
              <CommandPill command={lastCommand} />
              <CountryBadge code={c.country} showName />
              <span className="min-w-0 truncate">{c.icp_keys.map(icpLabel).join(" · ")}</span>
              <span className="min-w-0 truncate" title="Discovery areas">
                {c.areas.length ? c.areas.map((a) => areaLabel(c.country, a)).join(", ") : "Whole country"}
                {c.max_places ? ` · max ${c.max_places.toLocaleString("en-US")} places/run` : ""}
              </span>
              {c.current_spec_version !== null && <span className="tabular-nums">Spec v{c.current_spec_version}</span>}
              <span className="inline-flex items-center gap-1">
                Last activity <RelativeTime date={c.stats.last_activity_at} />
              </span>
              <LiveRefresh active={live} fast={c.stats.commands_pending > 0} />
            </>
          }
        />
        <TabNav
          label="Campaign sections"
          items={[
            { label: "Overview", href: base, exact: true },
            { label: "Organizations", href: `${base}/organizations`, count: c.stats.orgs_total },
            { label: "Leads", href: `${base}/leads`, count: c.stats.leads_total },
            { label: "Spec", href: `${base}/spec` },
            { label: "Activity", href: `${base}/activity` },
          ]}
        />
      </div>
    </CampaignStatusProvider>
  )
}
