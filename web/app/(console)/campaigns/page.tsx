import { CircleDollarSign, Contact, Megaphone, Play, Receipt } from "lucide-react"
import type { Metadata } from "next"
import { Suspense } from "react"

import { EmptyState } from "@/components/app/empty-state"
import { Money, Num } from "@/components/app/format"
import { LiveRefresh } from "@/components/app/live-refresh"
import { PageContainer, PageHeader } from "@/components/app/page-header"
import { StatGrid, StatTile } from "@/components/app/stat-tile"
import { getDataSource } from "@/lib/data"
import { formatNumber, formatUsd } from "@/lib/format"

import { CampaignsOverviewSkeleton } from "./_components/campaigns-skeleton"
import { CampaignsTable } from "./_components/campaigns-table"
import { NewCampaignButton } from "./_components/new-campaign-button"

export const metadata: Metadata = { title: "Campaigns" }

export default function CampaignsPage() {
  return (
    <PageContainer>
      <PageHeader
        title="Campaigns"
        description="Find organisations that match a condition, qualify them with evidence, and turn them into contactable leads."
        actions={<NewCampaignButton />}
      />
      <Suspense fallback={<CampaignsOverviewSkeleton />}>
        <CampaignsOverview />
      </Suspense>
    </PageContainer>
  )
}

async function CampaignsOverview() {
  const campaigns = await getDataSource().listCampaigns()
  if (campaigns.length === 0) {
    return (
      <EmptyState
        icon={Megaphone}
        title="No campaigns yet"
        description="A campaign picks a country, organisation types and a condition. BizHack finds the matching organisations, qualifies them with quoted evidence and finds the right people to contact."
        action={<NewCampaignButton />}
      />
    )
  }

  const running = campaigns.filter((c) => c.status === "running").length
  const paused = campaigns.filter((c) => c.status === "paused").length
  const attention = campaigns.filter((c) => c.status === "budget_blocked" || c.status === "exhausted").length
  // Targets and budgets of campaigns that can still produce leads (not drafts, not finished).
  const live = campaigns.filter((c) => !["draft", "done"].includes(c.status))
  const counted = campaigns.reduce((s, c) => s + c.stats.leads_counted, 0)
  const liveCounted = live.reduce((s, c) => s + c.stats.leads_counted, 0)
  const liveTarget = live.reduce((s, c) => s + c.lead_target, 0)
  const spend = campaigns.reduce((s, c) => s + c.stats.spend_usd, 0)
  const budget = campaigns.reduce((s, c) => s + c.budget_usd, 0)

  const runningHint = [`of ${formatNumber(campaigns.length)} campaigns`, paused ? `${paused} paused` : null, attention ? `${attention} need attention` : null]
    .filter(Boolean)
    .join(" · ")

  return (
    <>
      <StatGrid>
        <StatTile label="Running" icon={Play} value={<Num value={running} />} hint={runningHint} />
        <StatTile
          label="Counted leads"
          icon={Contact}
          value={<Num value={counted} />}
          hint={liveTarget ? `${formatNumber(liveCounted)} of ${formatNumber(liveTarget)} target in active campaigns` : "No active targets"}
          progress={liveTarget ? Math.min(1, liveCounted / liveTarget) : undefined}
          info="Leads that count toward a campaign's target (one per organisation unless the campaign counts every person)."
        />
        <StatTile
          label="Spend"
          icon={Receipt}
          value={<Money value={spend} />}
          hint={`of ${formatUsd(budget, { precision: "whole" })} total budget`}
          progress={budget ? Math.min(1, spend / budget) : undefined}
          info="Provider spend from the cost ledger, all campaigns, all time."
        />
        <StatTile
          label="Cost per lead"
          icon={CircleDollarSign}
          value={<Money value={counted ? spend / counted : null} precision="unit" />}
          hint="Blended across tiers"
          info="Total provider spend divided by counted leads. Open a campaign for cost per lead by contact tier."
        />
      </StatGrid>
      <div className="-mb-2 flex justify-end">
        <LiveRefresh active={running > 0 || campaigns.some((c) => c.stats.commands_pending > 0)} fast={campaigns.some((c) => c.stats.commands_pending > 0)} />
      </div>
      <CampaignsTable campaigns={campaigns} />
    </>
  )
}
