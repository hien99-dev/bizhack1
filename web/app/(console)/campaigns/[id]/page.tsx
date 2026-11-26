import { ArrowRight, Clock, CircleCheckBig, Coins, Gauge, Receipt } from "lucide-react"
import Link from "next/link"
import { Suspense } from "react"

import { EmptyState } from "@/components/app/empty-state"
import { SectionCard } from "@/components/app/section-card"
import { StatGrid, StatTile, StatTileSkeleton } from "@/components/app/stat-tile"
import { ChartCardSkeleton } from "@/components/charts/chart-card"
import { FunnelCard } from "@/components/charts/funnel-card"
import { ProviderSpendCard } from "@/components/charts/provider-spend-card"
import { SpendOverTimeCard } from "@/components/charts/spend-over-time-card"
import { TierCard } from "@/components/charts/tier-card"
import { Button } from "@/components/ui/button"
import { loadCampaign } from "@/lib/data"
import { formatNumber, formatPercent, formatUsd, pluralize } from "@/lib/format"
import { personaLabel } from "@/lib/seed/personas"
import { TIER_META } from "@/lib/tiers"
import { LEVER_KEYS, type CampaignLevers } from "@/lib/types"
import { cn } from "@/lib/utils"

import { ActivityFeed, ActivityFeedSkeleton } from "./_components/activity-feed"
import { loadActivity, loadFunnel, loadSpend, loadTiers } from "./_lib/data"

type Params = Promise<{ id: string }>

export default async function CampaignOverviewPage({ params }: { params: Params }) {
  const { id } = await params
  return (
    <div className="flex flex-col gap-4">
      <h2 className="sr-only">Overview</h2>
      <Suspense fallback={<KpiSkeleton />}>
        <KpiRow id={id} />
      </Suspense>
      <div className="grid gap-4 xl:grid-cols-5">
        <div className="min-w-0 xl:col-span-3 [&>*]:h-full">
          <Suspense fallback={<ChartCardSkeleton height={392} withFooter />}>
            <FunnelSection id={id} />
          </Suspense>
        </div>
        <div className="min-w-0 xl:col-span-2 [&>*]:h-full">
          <Suspense fallback={<ChartCardSkeleton height={340} withFooter />}>
            <TierSection id={id} />
          </Suspense>
        </div>
      </div>
      <div className="grid gap-4 xl:grid-cols-5">
        <div className="min-w-0 xl:col-span-3 [&>*]:h-full">
          <Suspense fallback={<ChartCardSkeleton height={336} />}>
            <SpendSection id={id} />
          </Suspense>
        </div>
        <div className="min-w-0 xl:col-span-2 [&>*]:h-full">
          <Suspense fallback={<ChartCardSkeleton height={336} />}>
            <ProviderSection id={id} />
          </Suspense>
        </div>
      </div>
      <div className="grid gap-4 lg:grid-cols-5">
        <div className="min-w-0 lg:col-span-3 [&>*]:h-full">
          <Suspense fallback={<ActivitySkeletonCard />}>
            <ActivitySection id={id} />
          </Suspense>
        </div>
        <div className="min-w-0 lg:col-span-2 [&>*]:h-full">
          <Suspense fallback={<ActivitySkeletonCard rows={5} />}>
            <RunConfigSection id={id} />
          </Suspense>
        </div>
      </div>
    </div>
  )
}

/* KPI row ------------------------------------------------------------------------------------ */

function KpiSkeleton() {
  return (
    <StatGrid columns={5}>
      {Array.from({ length: 5 }).map((_, i) => (
        <StatTileSkeleton key={i} className="min-h-[118px]" />
      ))}
    </StatGrid>
  )
}

async function KpiRow({ id }: { id: string }) {
  const [c, funnel] = await Promise.all([loadCampaign(id), loadFunnel(id)])
  if (!c) return null
  const s = c.stats
  const remaining = Math.max(0, c.lead_target - s.leads_counted)
  const budgetTone = s.budget_used >= 1 ? "[&_[role=presentation]>div]:bg-danger" : s.budget_used >= 0.8 ? "[&_[role=presentation]>div]:bg-warning" : ""

  let eta: { value: string; hint: string }
  if (s.progress >= 1) eta = { value: "Reached", hint: `${formatNumber(s.leads_counted)} of ${formatNumber(c.lead_target)} leads` }
  else if (funnel?.eta?.days_to_target != null)
    eta = {
      value: funnel.eta.days_to_target === 0 ? "Today" : `~${pluralize(funnel.eta.days_to_target, "day")}`,
      hint: `${formatNumber(funnel.eta.leads_per_day, { maximumFractionDigits: 1 })} leads/day · ${formatNumber(remaining)} to go`,
    }
  else if (c.status === "running") eta = { value: "—", hint: "No leads yet to project from" }
  else
    eta = {
      value: "—",
      hint:
        c.status === "paused"
          ? "Paused — resume to project"
          : c.status === "budget_blocked"
            ? "Blocked at the budget cap"
            : c.status === "exhausted"
              ? "Universe exhausted"
              : c.status === "done"
                ? "Campaign finished"
                : "Starts with the run",
    }

  return (
    <StatGrid columns={5}>
      <StatTile
        label="Leads ready"
        icon={CircleCheckBig}
        value={formatNumber(s.leads_counted)}
        hint={`of ${formatNumber(c.lead_target)} target · ${formatPercent(s.progress)}`}
        progress={s.progress}
        info="Leads that count toward the target (one per org). Includes every contact tier."
      />
      <StatTile
        label="Qualified orgs"
        icon={Gauge}
        value={formatNumber(s.orgs_qualified)}
        hint={s.orgs_released ? `${formatPercent(s.orgs_qualified / s.orgs_released)} of ${formatNumber(s.orgs_released)} released` : "None released yet"}
        info="Orgs with a yes verdict backed by verified evidence quotes."
      />
      <StatTile
        label="Spend"
        icon={Coins}
        value={formatUsd(s.spend_usd)}
        hint={`${formatPercent(s.budget_used)} of ${formatUsd(c.budget_usd)}${s.budget_used >= 1 ? " · cap reached" : s.budget_used >= 0.8 ? " · nearly spent" : ""}`}
        progress={s.budget_used}
        info="Provider costs from the call ledger: billed amounts where available, estimates otherwise."
        className={cn(budgetTone)}
      />
      <StatTile
        label="Cost per lead"
        icon={Receipt}
        value={formatUsd(s.cost_per_lead_usd, { precision: "unit" })}
        hint={c.max_cpl_usd != null ? `Cap ${formatUsd(c.max_cpl_usd)} per lead` : "No per-lead cap"}
        info="Total spend divided by counted leads. Per-tier costs are in “Leads by contact tier”."
      />
      <StatTile label="ETA to target" icon={Clock} value={eta.value} hint={eta.hint} info="Projected from lead throughput since the run was approved." />
    </StatGrid>
  )
}

/* Charts ------------------------------------------------------------------------------------- */

async function FunnelSection({ id }: { id: string }) {
  const funnel = await loadFunnel(id)
  if (!funnel) return null
  return (
    <FunnelCard
      funnel={funnel}
      emptyAction={
        <Button variant="outline" size="sm" asChild>
          <Link href={`/campaigns/${id}/spec`}>
            Review the spec <ArrowRight aria-hidden />
          </Link>
        </Button>
      }
    />
  )
}

async function TierSection({ id }: { id: string }) {
  const tiers = await loadTiers(id)
  return (
    <TierCard
      breakdown={tiers}
      emptyAction={
        <Button variant="outline" size="sm" asChild>
          <Link href={`/campaigns/${id}/organizations`}>
            See organizations <ArrowRight aria-hidden />
          </Link>
        </Button>
      }
    />
  )
}

async function SpendSection({ id }: { id: string }) {
  const spend = await loadSpend(id)
  if (!spend) return null
  return <SpendOverTimeCard days={spend.by_day} height={300} />
}

async function ProviderSection({ id }: { id: string }) {
  const spend = await loadSpend(id)
  if (!spend) return null
  return <ProviderSpendCard providers={spend.by_provider} total={spend.total_usd} />
}

/* Activity + configuration ------------------------------------------------------------------- */

function ActivitySkeletonCard({ rows = 6 }: { rows?: number }) {
  return (
    <SectionCard title={<span className="sr-only">Loading</span>}>
      <ActivityFeedSkeleton rows={rows} />
    </SectionCard>
  )
}

async function ActivitySection({ id }: { id: string }) {
  const events = await loadActivity(id, 8)
  return (
    <SectionCard
      title="Recent activity"
      description="Waves, budget alerts, provider errors and status changes."
      actions={
        <Button variant="ghost" size="sm" asChild>
          <Link href={`/campaigns/${id}/activity`}>
            View all <ArrowRight aria-hidden />
          </Link>
        </Button>
      }
    >
      {events.length === 0 ? (
        <EmptyState size="sm" bordered={false} title="Nothing has happened yet" description="Events appear here as the pipeline runs." />
      ) : (
        <ActivityFeed events={events} dense />
      )}
    </SectionCard>
  )
}

const LEVER_LABEL: Record<keyof CampaignLevers, string> = {
  social_rescue: "Social rescue",
  reverse_fb_events: "Reverse FB events",
  ticket_portals: "Ticket portals",
  registry_text: "Registry text",
  llm_escalation: "LLM escalation",
}

const LINKEDIN_LABEL = { xray: "X-ray search", apify: "Apify scraper", off: "Off" } as const

async function RunConfigSection({ id }: { id: string }) {
  const c = await loadCampaign(id)
  if (!c) return null
  const levers = LEVER_KEYS.filter((k) => c.levers[k])
  const rows: { term: string; value: React.ReactNode }[] = [
    { term: "Personas", value: c.personas.map((p) => personaLabel(p)).join(", ") || "—" },
    { term: "Lead target", value: `${formatNumber(c.lead_target)} ${c.lead_unit === "org" ? "orgs (one lead each)" : "people"}` },
    { term: "Minimum tier", value: c.min_contact_tier ? `${c.min_contact_tier} · ${TIER_META[c.min_contact_tier].short}` : "Any tier" },
    { term: "Recency window", value: `${c.recency_months} months` },
    { term: "LinkedIn", value: LINKEDIN_LABEL[c.linkedin_mode] },
    { term: "Budget", value: `${formatUsd(c.budget_usd)}${c.max_cpl_usd != null ? ` · max ${formatUsd(c.max_cpl_usd)} per lead` : ""}` },
    {
      term: "Levers",
      value: levers.length ? (
        <span className="flex flex-wrap gap-1">
          {levers.map((k) => (
            <span key={k} className="rounded-md border bg-muted/40 px-1.5 py-0.5 text-xs font-medium">
              {LEVER_LABEL[k]}
            </span>
          ))}
        </span>
      ) : (
        "None"
      ),
    },
  ]
  return (
    <SectionCard title="Run configuration" description="What this campaign looks for and how it may spend.">
      <dl className="grid grid-cols-[minmax(0,8rem)_minmax(0,1fr)] gap-x-4 gap-y-2.5 text-sm">
        {rows.map((r) => (
          <div key={r.term} className="contents">
            <dt className="text-muted-foreground">{r.term}</dt>
            <dd className="min-w-0 font-medium">{r.value}</dd>
          </div>
        ))}
      </dl>
    </SectionCard>
  )
}
