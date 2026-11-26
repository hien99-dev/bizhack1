import type { Metadata } from "next"

import { getDataSource } from "@/lib/data"
import { ORG_STATUSES, VERDICTS, type OrgRow, type OrgSort } from "@/lib/types"

import { OrgsExplorer } from "../_components/orgs-explorer"
import { loadFunnel } from "../_lib/data"
import { list, one, oneOf, pageNumber, type SearchParams } from "../_lib/params"

export const metadata: Metadata = { title: "Campaign organizations" }

const SORT_FIELDS = ["name", "status", "confidence", "cost_usd", "updated_at"] as const
const PAGE_SIZE = 50

/**
 * Evidence counts for the visible rows (orgs with a verdict). OrgRow carries no evidence count yet,
 * so this reads each org's verdict; it streams in after the table (cells suspend individually).
 */
async function evidenceCounts(campaignId: string, rows: OrgRow[]): Promise<Record<string, number>> {
  const ds = getDataSource()
  const withVerdict = rows.filter((r) => r.campaign_org?.verdict_id)
  const details = await Promise.all(withVerdict.map((r) => ds.getOrg(r.id, { campaignId }).catch(() => null)))
  return Object.fromEntries(details.filter((d) => d !== null).map((d) => [d.org.id, d.verdict?.evidence.length ?? 0]))
}

export default async function CampaignOrganizationsPage({ params, searchParams }: { params: Promise<{ id: string }>; searchParams: SearchParams }) {
  const [{ id }, sp] = await Promise.all([params, searchParams])
  const status = list(sp.status, ORG_STATUSES)
  const verdict = list(sp.verdict, VERDICTS)
  const q = one(sp.q)?.slice(0, 200) ?? ""
  const sort: OrgSort = { field: oneOf(sp.sort, SORT_FIELDS, "updated_at"), dir: oneOf(sp.dir, ["asc", "desc"] as const, "desc") }
  const page = pageNumber(sp.page)

  const [orgs, funnel] = await Promise.all([
    getDataSource().listOrgs({ campaign_id: id, status: status.length ? status : undefined, verdict: verdict.length ? verdict : undefined, q: q || undefined }, sort, {
      page,
      page_size: PAGE_SIZE,
    }),
    loadFunnel(id),
  ])
  const statusCounts = Object.fromEntries((funnel?.by_status ?? []).map((r) => [r.status, r.n_orgs]))

  return (
    <OrgsExplorer
      campaignId={id}
      data={orgs}
      filters={{ status, verdict, q }}
      sort={sort}
      statusCounts={statusCounts}
      totalInCampaign={funnel?.by_status.reduce((s, r) => s + r.n_orgs, 0) ?? orgs.total}
      evidenceCounts={evidenceCounts(id, orgs.items)}
    />
  )
}
