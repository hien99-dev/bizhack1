import { BadgeCheck, Coins, Contact, ShieldQuestion } from "lucide-react"
import type { Metadata } from "next"
import { Suspense } from "react"

import { Money, Num } from "@/components/app/format"
import { PageContainer, PageHeader } from "@/components/app/page-header"
import { StatGrid, StatTile, StatTileSkeleton } from "@/components/app/stat-tile"
import { LeadsView, LeadsViewSkeleton } from "@/components/leads/leads-view"
import { parseLeadsQuery, type SearchParamsRecord } from "@/components/leads/query"
import { ExportLeadsButton, ExportLeadsButtonFallback } from "@/components/leads/use-lead-export"
import { getDataSource } from "@/lib/data"
import { formatPercent, formatUsd } from "@/lib/format"

export const metadata: Metadata = { title: "Leads" }

export default function LeadsPage({ searchParams }: { searchParams: Promise<SearchParamsRecord> }) {
  return (
    <PageContainer>
      <PageHeader
        title="Leads"
        description="Qualified organisations with a contact, ranked by contact tier. Review, QA and export them — nothing is sent automatically."
        actions={
          <Suspense fallback={<ExportLeadsButtonFallback />}>
            <ExportLeadsButton />
          </Suspense>
        }
      />
      <Suspense
        fallback={
          <StatGrid columns={4}>
            {Array.from({ length: 4 }).map((_, i) => (
              <StatTileSkeleton key={i} />
            ))}
          </StatGrid>
        }
      >
        <LeadKpis searchParams={searchParams} />
      </Suspense>
      <Suspense fallback={<LeadsViewSkeleton />}>
        <LeadsView searchParams={searchParams} basePath="/leads" toolbarExport={false} />
      </Suspense>
    </PageContainer>
  )
}

/** Headline numbers for the campaign filter (or the whole workspace). */
async function LeadKpis({ searchParams }: { searchParams: Promise<SearchParamsRecord> }) {
  const query = parseLeadsQuery(await searchParams)
  const ds = getDataSource()
  const campaignId = query.campaign ?? undefined
  const [tiers, pending, campaign] = await Promise.all([
    ds.getTierBreakdown(campaignId),
    ds.listLeads({ qa_status: ["pending"], ...(campaignId ? { campaign_id: campaignId } : {}) }, undefined, { page: 1, page_size: 1 }),
    campaignId ? ds.getCampaign(campaignId) : Promise.resolve(null),
  ])
  const by = Object.fromEntries(tiers.rows.map((r) => [r.tier, r]))
  const total = tiers.total_leads
  const counted = tiers.rows.reduce((s, r) => s + r.n_counted, 0)
  const aTier = (by.A1?.n_leads ?? 0) + (by.A2?.n_leads ?? 0)
  const priced = tiers.rows.filter((r) => r.cost_per_lead_usd !== null && r.n_leads > 0)
  const blended = priced.length ? priced.reduce((s, r) => s + (r.cost_per_lead_usd ?? 0) * r.n_leads, 0) / priced.reduce((s, r) => s + r.n_leads, 0) : null
  const aCpl = by.A1?.cost_per_lead_usd ?? null
  const scopeLabel = campaign ? campaign.name : "All campaigns"

  return (
    <StatGrid columns={4}>
      <StatTile label="Leads" icon={Contact} value={<Num value={total} />} hint={`${formatPercent(total ? counted / total : 0)} count toward targets · ${scopeLabel}`} />
      <StatTile
        label="A-tier leads"
        icon={BadgeCheck}
        value={<Num value={aTier} />}
        progress={total ? aTier / total : 0}
        hint={`${formatPercent(total ? aTier / total : 0)} of leads have a named decision-maker with a work email`}
        info="A1: own work email published by the org. A2: pattern-derived email, verified."
      />
      <StatTile
        label="Awaiting QA"
        icon={ShieldQuestion}
        value={<Num value={pending.total} />}
        hint={pending.total ? "Open the Needs QA view to review" : "Everything has been reviewed"}
        href={`/leads?view=needs-qa${campaignId ? `&campaign=${campaignId}` : ""}`}
      />
      <StatTile
        label="Cost per lead"
        icon={Coins}
        value={<Money value={blended} precision="unit" />}
        hint={aCpl !== null ? `A1 leads: ${formatUsd(aCpl, { precision: "unit" })} each` : "Blended across tiers"}
        info="Provider spend attributed to each lead (its org's pipeline cost plus a share of discovery overhead), averaged across tiers."
      />
    </StatGrid>
  )
}
