import { BadgeCheck, Building2, Contact, Globe } from "lucide-react"
import type { Metadata } from "next"
import { Suspense } from "react"

import { Num } from "@/components/app/format"
import { PageContainer, PageHeader } from "@/components/app/page-header"
import { StatGrid, StatTile, StatTileSkeleton } from "@/components/app/stat-tile"
import type { SearchParamsRecord } from "@/components/leads/query"
import { OrgsView, OrgsViewSkeleton } from "@/components/orgs/orgs-view"
import { getDataSource } from "@/lib/data"
import { formatPercent } from "@/lib/format"

export const metadata: Metadata = { title: "Organizations" }

export default function OrganizationsPage({ searchParams }: { searchParams: Promise<SearchParamsRecord> }) {
  return (
    <PageContainer>
      <PageHeader
        title="Organizations"
        description="The discovered universe across all 11 country packs and every campaign — with pipeline status, verdicts and where each record came from."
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
        <OrgTiles />
      </Suspense>
      <Suspense fallback={<OrgsViewSkeleton />}>
        <OrgsView searchParams={searchParams} basePath="/organizations" />
      </Suspense>
    </PageContainer>
  )
}

async function OrgTiles() {
  const ds = getDataSource()
  const one = { page: 1, page_size: 1 }
  const [all, withSite, qualified, withLeads, countries] = await Promise.all([
    ds.listOrgs({}, undefined, one),
    ds.listOrgs({ has_website: true }, undefined, one),
    ds.listOrgs({ verdict: ["yes"] }, undefined, one),
    ds.listOrgs({ has_leads: true }, undefined, one),
    ds.listCountries(),
  ])
  const share = (n: number) => formatPercent(all.total ? n / all.total : 0)
  return (
    <StatGrid columns={4}>
      <StatTile label="Organizations" icon={Building2} value={<Num value={all.total} />} hint={`Across ${countries.length} country packs`} />
      <StatTile label="With own website" icon={Globe} value={<Num value={withSite.total} />} hint={`${share(withSite.total)} — the rest rely on social profiles`} progress={all.total ? withSite.total / all.total : 0} />
      <StatTile label="Qualified" icon={BadgeCheck} value={<Num value={qualified.total} />} hint={`${share(qualified.total)} said yes in their latest campaign`} href="/organizations?verdict=yes" />
      <StatTile label="With leads" icon={Contact} value={<Num value={withLeads.total} />} hint={`${share(withLeads.total)} have at least one contact`} href="/organizations?leads=1" />
    </StatGrid>
  )
}
