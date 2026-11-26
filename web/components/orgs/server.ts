import "server-only"

import { toOrgFilters, type OrgListItem, type OrgsQuery } from "@/components/orgs/query"
import { deriveSources } from "@/components/orgs/sources"
import { getDataSource } from "@/lib/data"
import type { CampaignSummary, OrgDetail, OrgRow, Paginated, VerdictRecord } from "@/lib/types"

/**
 * Server loaders for the organizations explorer and detail page. OrgRow has no socials or
 * provenance, so each visible row is enriched from getOrg (one call per row on the page).
 */

export async function enrichOrgs(rows: OrgRow[], campaignId?: string): Promise<OrgListItem[]> {
  const ds = getDataSource()
  const details = await Promise.all(rows.map((r) => ds.getOrg(r.id, campaignId ? { campaignId } : undefined).catch(() => null)))
  return rows.map((r, i) => {
    const d = details[i]
    const socials = (d?.socials ?? []).map((s) => ({ platform: s.platform, url: s.url, handle: s.handle }))
    return {
      ...r,
      website_url: d?.org.website_url ?? (r.website_domain ? `https://${r.website_domain}/` : null),
      socials,
      sources: deriveSources(d?.identifiers ?? [], { hasOwnDomain: r.has_own_domain, socials }),
      n_identifiers: d?.identifiers.length ?? 0,
    }
  })
}

export async function loadOrgsPage(query: OrgsQuery, scope: { campaignId?: string } = {}): Promise<Paginated<OrgListItem>> {
  const ds = getDataSource()
  const filters = toOrgFilters(query, scope)
  let page = await ds.listOrgs(filters, query.sort, { page: query.page, page_size: query.size })
  if (page.items.length === 0 && page.total > 0 && query.page > page.page_count) {
    page = await ds.listOrgs(filters, query.sort, { page: page.page_count, page_size: query.size })
  }
  return { ...page, items: await enrichOrgs(page.items, filters.campaign_id) }
}

export interface OrgVerdictEntry {
  verdict: VerdictRecord
  /** Campaigns whose membership points at this verdict. */
  campaigns: Pick<CampaignSummary, "id" | "name" | "condition_text" | "recency_months">[]
}

/** Every verdict of the org across its campaign memberships (one per condition/version). */
export async function loadOrgVerdicts(detail: OrgDetail): Promise<OrgVerdictEntry[]> {
  const ds = getDataSource()
  const others = detail.memberships.filter((m) => m.verdict_id && m.verdict_id !== detail.verdict?.id)
  const [otherDetails, campaigns] = await Promise.all([
    Promise.all(others.map((m) => ds.getOrg(detail.org.id, { campaignId: m.campaign_id }).catch(() => null))),
    Promise.all(detail.memberships.map((m) => ds.getCampaign(m.campaign_id).catch(() => null))),
  ])
  const byCampaign = new Map(campaigns.filter((c): c is CampaignSummary => c !== null).map((c) => [c.id, c]))
  const verdicts = new Map<string, VerdictRecord>()
  if (detail.verdict) verdicts.set(detail.verdict.id, detail.verdict)
  for (const d of otherDetails) if (d?.verdict) verdicts.set(d.verdict.id, d.verdict)

  return [...verdicts.values()]
    .map((v) => ({
      verdict: v,
      campaigns: detail.memberships
        .filter((m) => m.verdict_id === v.id)
        .map((m) => byCampaign.get(m.campaign_id))
        .filter((c): c is CampaignSummary => Boolean(c))
        .map((c) => ({ id: c.id, name: c.name, condition_text: c.condition_text, recency_months: c.recency_months })),
    }))
    .sort((a, b) => b.verdict.created_at.localeCompare(a.verdict.created_at))
}
