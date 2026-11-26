import { Coins, Contact, MessageSquareQuote, Sparkles } from "lucide-react"
import type { Metadata } from "next"
import Link from "next/link"
import { notFound } from "next/navigation"

import { CopyButton } from "@/components/app/copy-button"
import { CountryBadge } from "@/components/app/country-badge"
import { ExternalLink } from "@/components/app/external-link"
import { Money, Num } from "@/components/app/format"
import { Mono } from "@/components/app/mono"
import { PageContainer, PageHeader } from "@/components/app/page-header"
import { StatGrid, StatTile } from "@/components/app/stat-tile"
import { StatusBadge } from "@/components/app/status-badge"
import { TierBadge } from "@/components/app/tier-badge"
import { MembershipSwitcher, RequeueOrgButton } from "@/components/orgs/detail/org-actions"
import { OrgDetailTabs } from "@/components/orgs/detail/org-detail-tabs"
import { isOrgTab } from "@/components/orgs/detail/tabs"
import { EvidencePanel, OverviewPanel, PagesPanel, PeoplePanel, SourcesPanel } from "@/components/orgs/detail/org-panels"
import { loadOrgVerdicts } from "@/components/orgs/server"
import { identifierMeta, ICP_CLASS_LABEL } from "@/components/orgs/sources"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip"
import { countryLang } from "@/lib/countries"
import { loadOrg } from "@/lib/data"
import { formatPercent, pluralize } from "@/lib/format"
import { icpLabel } from "@/lib/seed/icps"
import { bestTier } from "@/lib/tiers"

export const metadata: Metadata = { title: "Organization" }

export default async function OrganizationPage({
  params,
  searchParams,
}: {
  params: Promise<{ id: string }>
  searchParams: Promise<{ campaign?: string; tab?: string }>
}) {
  const [{ id }, { campaign, tab }] = await Promise.all([params, searchParams])
  const detail = await loadOrg(id, campaign)
  if (!detail) notFound()
  const verdicts = await loadOrgVerdicts(detail)

  const { org, campaign_org: co, verdict, identifiers, leads } = detail
  const lang = countryLang(org.country, org.script)
  const latn = org.name_latn && org.name_latn !== org.name_orig ? org.name_latn : null
  const top = bestTier(leads.map((l) => l.tier))
  const totalCost = detail.costs.reduce((s, c) => s + c.spend_usd, 0)
  const nEvidence = verdicts.reduce((s, v) => s + v.verdict.evidence.length, 0)

  return (
    <PageContainer>
      <PageHeader
        breadcrumbs={[{ label: "Organizations", href: "/organizations" }, { label: latn ?? org.name_orig }]}
        title={<span lang={lang}>{org.name_orig}</span>}
        description={
          <span className="flex flex-wrap items-center gap-x-2 gap-y-1">
            {latn && <span>{latn}</span>}
            {latn && (org.legal_form || org.city) && <span aria-hidden>·</span>}
            {[org.legal_form, org.city].filter(Boolean).length > 0 && <span lang={lang}>{[org.legal_form, org.city].filter(Boolean).join(", ")}</span>}
          </span>
        }
        actions={
          <>
            {detail.memberships.length > 1 && co && (
              <MembershipSwitcher
                orgId={org.id}
                current={co.campaign_id}
                memberships={detail.memberships.map((m) => ({ campaign_id: m.campaign_id, campaign_name: m.campaign_name, status: m.status }))}
              />
            )}
            {leads.length > 0 && (
              <Button variant="outline" asChild>
                <Link href={`/leads?q=${encodeURIComponent(org.name_latn ?? org.name_orig)}`}>
                  <Contact aria-hidden />
                  {pluralize(leads.length, "lead")}
                </Link>
              </Button>
            )}
            {co && <RequeueOrgButton campaignId={co.campaign_id} campaignName={co.campaign_name} orgId={org.id} status={co.status} />}
          </>
        }
        meta={
          <>
            <CountryBadge code={org.country} showName />
            {co && <StatusBadge kind="org" status={co.status} tooltip />}
            {org.icp_types.map((k) => (
              <Badge key={k} variant="outline" className="rounded-sm font-normal">
                {icpLabel(k)}
              </Badge>
            ))}
            {org.icp_class && <span className="text-xs">{ICP_CLASS_LABEL[org.icp_class]}</span>}
            {org.website_url && <ExternalLink href={org.website_url} className="text-sm" />}
          </>
        }
      />

      {identifiers.length > 0 && (
        <ul aria-label="Identifiers" className="-mt-2 flex flex-wrap items-center gap-2">
          {identifiers.map((i) => {
            const meta = identifierMeta(i.scheme)
            return (
              <li key={`${i.scheme}-${i.value}`} className="inline-flex h-7 items-center gap-1.5 rounded-md border bg-card pr-0.5 pl-2 text-xs">
                <Tooltip>
                  <TooltipTrigger asChild>
                    <span tabIndex={0} className="rounded-sm font-medium text-muted-foreground outline-none focus-visible:ring-[3px] focus-visible:ring-ring/50">
                      {meta.label}
                    </span>
                  </TooltipTrigger>
                  <TooltipContent>{meta.description}</TooltipContent>
                </Tooltip>
                <Mono className="text-xs">{i.value}</Mono>
                <CopyButton value={i.value} label={`Copy ${meta.label}`} />
              </li>
            )
          })}
        </ul>
      )}

      <StatGrid columns={4}>
        <StatTile
          label="Verdict"
          icon={Sparkles}
          value={verdict ? <StatusBadge kind="verdict" status={verdict.verdict} className="h-7 px-2.5 text-sm" /> : <span className="text-muted-foreground">—</span>}
          hint={
            verdict
              ? `${verdict.confidence !== null ? `${formatPercent(verdict.confidence)} confidence` : "No confidence"}${co ? ` · ${co.campaign_name}` : ""}`
              : co
                ? "Not qualified yet"
                : "Not in a campaign"
          }
        />
        <StatTile label="Evidence quotes" icon={MessageSquareQuote} value={<Num value={nEvidence} />} hint={`${pluralize(verdicts.length, "verdict")} across campaigns`} />
        <StatTile
          label="Leads"
          icon={Contact}
          value={<Num value={leads.length} />}
          hint={top ? <span className="inline-flex items-center gap-1.5">Best tier <TierBadge tier={top} size="sm" tooltip={false} /></span> : "No usable contact yet"}
        />
        <StatTile
          label="Cost in campaign"
          icon={Coins}
          value={<Money value={totalCost} precision="unit" />}
          hint={co ? `${pluralize(detail.costs.reduce((s, c) => s + c.n_calls, 0), "provider call")}` : "—"}
        />
      </StatGrid>

      <OrgDetailTabs
        defaultTab={isOrgTab(tab) ? tab : "overview"}
        counts={{ evidence: nEvidence, pages: detail.pages.length, people: detail.people.length, sources: identifiers.length + detail.socials.length }}
        panels={{
          overview: <OverviewPanel detail={detail} />,
          evidence: <EvidencePanel detail={detail} verdicts={verdicts} />,
          pages: <PagesPanel detail={detail} />,
          people: <PeoplePanel detail={detail} />,
          sources: <SourcesPanel detail={detail} />,
        }}
      />
    </PageContainer>
  )
}
