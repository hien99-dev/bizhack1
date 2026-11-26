import "server-only"

import { LEAD_VIEWS, toLeadFilters, type LeadListItem, type LeadsQuery, type LeadsScope, type LeadViewKey } from "@/components/leads/query"
import { getDataSource } from "@/lib/data"
import type { CampaignStatus, CountryCode, LeadRow, PageRequest, Paginated } from "@/lib/types"

/**
 * Server-side loaders for the leads explorer. Every filter (including ICP type and "has
 * LinkedIn") is part of the DataSource LeadFilters contract, so the data source paginates,
 * filters and sorts (server-side SQL in Postgres mode).
 */

/** Upper bound for "fetch the whole filtered set" (exports, select-all). */
export const MAX_LEADS = 20_000

export interface LeadsPageData {
  page: Paginated<LeadListItem>
  viewCounts: Record<LeadViewKey, number>
}

export interface CampaignOption {
  id: string
  name: string
  country: CountryCode
  status: CampaignStatus
}

const EMPTY = (page: PageRequest): Paginated<LeadRow> => ({ items: [], total: 0, page: 1, page_size: page.page_size, page_count: 1 })

/** One page of leads + counts for every saved view (with the same toolbar filters). */
export async function loadLeadsPage(query: LeadsQuery, scope: LeadsScope = {}): Promise<LeadsPageData> {
  const ds = getDataSource()
  const pageReq: PageRequest = { page: query.page, page_size: query.size }
  const current = toLeadFilters(query, scope)
  const [page, ...counts] = await Promise.all([
    current ? ds.listLeads(current, query.sort, pageReq) : Promise.resolve(EMPTY(pageReq)),
    ...LEAD_VIEWS.map((v) => {
      const f = toLeadFilters(query, scope, v.key)
      return f ? ds.listLeads(f, undefined, { page: 1, page_size: 1 }).then((r) => r.total) : Promise.resolve(0)
    }),
  ])
  const viewCounts = {} as Record<LeadViewKey, number>
  LEAD_VIEWS.forEach((v, i) => (viewCounts[v.key] = counts[i]))
  return { page, viewCounts }
}

/** Every lead matching the query (sorted), for export and "select all matching". */
export async function selectLeadRows(query: LeadsQuery, scope: LeadsScope = {}): Promise<LeadRow[]> {
  const filters = toLeadFilters(query, scope)
  if (!filters) return []
  return (await getDataSource().listLeads(filters, query.sort, { page: 1, page_size: MAX_LEADS })).items
}

/** Rows for explicit lead ids, in the given order (missing ids are skipped). */
export async function selectLeadRowsById(ids: string[], scope: LeadsScope = {}): Promise<LeadRow[]> {
  const ds = getDataSource()
  const all = await ds.listLeads(scope.campaignId ? { campaign_id: scope.campaignId } : {}, undefined, { page: 1, page_size: MAX_LEADS })
  const byId = new Map(all.items.map((r) => [r.lead_id, r]))
  return ids.map((id) => byId.get(id)).filter((r): r is LeadRow => Boolean(r))
}

export async function listCampaignOptions(): Promise<CampaignOption[]> {
  const campaigns = await getDataSource().listCampaigns()
  return campaigns
    .map((c) => ({ id: c.id, name: c.name, country: c.country, status: c.status }))
    .sort((a, b) => a.name.localeCompare(b.name))
}
