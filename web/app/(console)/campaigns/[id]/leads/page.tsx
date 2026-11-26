import type { Metadata } from "next"

import { getDataSource } from "@/lib/data"
import { CONTACT_TIERS, type LeadSort } from "@/lib/types"

import { CampaignLeadsTable } from "../_components/campaign-leads-table"
import { loadTiers } from "../_lib/data"
import { list, one, oneOf, pageNumber, type SearchParams } from "../_lib/params"

export const metadata: Metadata = { title: "Campaign leads" }

const SORT_FIELDS = ["created_at", "tier", "org_name", "confidence"] as const
const PAGE_SIZE = 50

export default async function CampaignLeadsPage({ params, searchParams }: { params: Promise<{ id: string }>; searchParams: SearchParams }) {
  const [{ id }, sp] = await Promise.all([params, searchParams])
  const tier = list(sp.tier, CONTACT_TIERS)
  const q = one(sp.q)?.slice(0, 200) ?? ""
  const counted = one(sp.counted) === "1"
  const sort: LeadSort = { field: oneOf(sp.sort, SORT_FIELDS, "tier"), dir: oneOf(sp.dir, ["asc", "desc"] as const, "asc") }
  const page = pageNumber(sp.page)

  const [leads, tiers] = await Promise.all([
    getDataSource().listLeads(
      { campaign_id: id, tier: tier.length ? tier : undefined, q: q || undefined, counted: counted || undefined },
      sort,
      { page, page_size: PAGE_SIZE },
    ),
    loadTiers(id),
  ])

  return (
    <CampaignLeadsTable
      campaignId={id}
      data={leads}
      filters={{ tier, q, counted }}
      sort={sort}
      tierCounts={Object.fromEntries(tiers.rows.map((r) => [r.tier, r.n_leads]))}
      totalInCampaign={tiers.total_leads}
    />
  )
}
