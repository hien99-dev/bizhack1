import { parseFlag, parseList, parsePositiveInt, type SearchParamsRecord } from "@/components/leads/query"
import { icpKeySchema, orgSortSchema } from "@/lib/schemas"
import {
  COUNTRY_CODES,
  ORG_STATUSES,
  VERDICTS,
  type ContactTier,
  type CountryCode,
  type IcpKey,
  type OrgFilters,
  type OrgRow,
  type OrgSort,
  type OrgStatus,
  type SocialPlatform,
  type Verdict,
} from "@/lib/types"

/**
 * URL state of the organizations explorer:
 * /organizations?q=…&campaign=<id>&country=RS&icp=museum,library&status=lead_ready&verdict=yes
 *               &website=1|0&leads=1|0&sort=updated_at.desc&page=1&size=50
 */

export const ORG_PAGE_SIZES = [25, 50, 100] as const
export const DEFAULT_ORG_PAGE_SIZE = 50
export const DEFAULT_ORG_SORT: OrgSort = { field: "updated_at", dir: "desc" }

export type TriState = boolean | null

export interface OrgsQuery {
  q: string
  campaign: string | null
  country: CountryCode[]
  icp: IcpKey[]
  status: OrgStatus[]
  verdict: Verdict[]
  website: TriState
  leads: TriState
  sort: OrgSort
  page: number
  size: number
}

export const DEFAULT_ORGS_QUERY: OrgsQuery = {
  q: "",
  campaign: null,
  country: [],
  icp: [],
  status: [],
  verdict: [],
  website: null,
  leads: null,
  sort: DEFAULT_ORG_SORT,
  page: 1,
  size: DEFAULT_ORG_PAGE_SIZE,
}

/** Where an org record came from (derived from identifiers, website and socials). */
export type DiscoverySource = "registry" | "maps" | "osm" | "overture" | "wikidata" | "web" | "social" | "ticketing"

export interface OrgListItem extends OrgRow {
  website_url: string | null
  socials: { platform: SocialPlatform; url: string | null; handle: string }[]
  sources: DiscoverySource[]
  n_identifiers: number
  best_tier: ContactTier | null
}

const ICP_KEYS = icpKeySchema.options as readonly IcpKey[]
const SORT_FIELDS = orgSortSchema.shape.field.options as readonly OrgSort["field"][]

type ParamSource = SearchParamsRecord | URLSearchParams

function getParam(src: ParamSource, key: string): string | undefined {
  if (src instanceof URLSearchParams) return src.get(key) ?? undefined
  const v = src[key]
  return Array.isArray(v) ? v[0] : v
}

function parseTri(raw: string | undefined): TriState {
  if (raw === undefined || raw === "") return null
  return parseFlag(raw) ? true : raw === "0" || raw === "false" ? false : null
}

export function parseOrgSort(raw: string | undefined): OrgSort {
  if (!raw) return DEFAULT_ORG_SORT
  const [field, dir] = raw.split(".")
  if (!SORT_FIELDS.includes(field as OrgSort["field"])) return DEFAULT_ORG_SORT
  return { field: field as OrgSort["field"], dir: dir === "asc" ? "asc" : "desc" }
}

export function parseOrgsQuery(src: ParamSource): OrgsQuery {
  const size = parsePositiveInt(getParam(src, "size"), DEFAULT_ORG_PAGE_SIZE)
  return {
    q: (getParam(src, "q") ?? "").slice(0, 200),
    campaign: getParam(src, "campaign")?.slice(0, 64) || null,
    country: parseList(getParam(src, "country"), COUNTRY_CODES),
    icp: parseList(getParam(src, "icp"), ICP_KEYS),
    status: parseList(getParam(src, "status"), ORG_STATUSES),
    verdict: parseList(getParam(src, "verdict"), VERDICTS),
    website: parseTri(getParam(src, "website")),
    leads: parseTri(getParam(src, "leads")),
    sort: parseOrgSort(getParam(src, "sort")),
    page: parsePositiveInt(getParam(src, "page"), 1),
    size: (ORG_PAGE_SIZES as readonly number[]).includes(size) ? size : DEFAULT_ORG_PAGE_SIZE,
  }
}

export function serializeOrgsQuery(query: OrgsQuery): string {
  const p = new URLSearchParams()
  if (query.q.trim()) p.set("q", query.q.trim())
  if (query.campaign) p.set("campaign", query.campaign)
  if (query.country.length) p.set("country", query.country.join(","))
  if (query.icp.length) p.set("icp", query.icp.join(","))
  if (query.status.length) p.set("status", query.status.join(","))
  if (query.verdict.length) p.set("verdict", query.verdict.join(","))
  if (query.website !== null) p.set("website", query.website ? "1" : "0")
  if (query.leads !== null) p.set("leads", query.leads ? "1" : "0")
  if (query.sort.field !== DEFAULT_ORG_SORT.field || query.sort.dir !== DEFAULT_ORG_SORT.dir) p.set("sort", `${query.sort.field}.${query.sort.dir}`)
  if (query.page > 1) p.set("page", String(query.page))
  if (query.size !== DEFAULT_ORG_PAGE_SIZE) p.set("size", String(query.size))
  // Commas are legal in a query string; keep lists readable (country=RS,HR).
  const s = p.toString().replace(/%2C/gi, ",")
  return s ? `?${s}` : ""
}

export function hasActiveOrgFilters(q: OrgsQuery, scope?: { campaignId?: string }): boolean {
  return Boolean(
    q.q.trim() || (!scope?.campaignId && q.campaign) || q.country.length || q.icp.length || q.status.length || q.verdict.length || q.website !== null || q.leads !== null,
  )
}

export function toOrgFilters(q: OrgsQuery, scope: { campaignId?: string } = {}): OrgFilters {
  const campaign = scope.campaignId ?? q.campaign ?? undefined
  return {
    ...(campaign ? { campaign_id: campaign } : {}),
    ...(q.country.length ? { country: q.country } : {}),
    ...(q.icp.length ? { icp_type: q.icp } : {}),
    ...(q.status.length ? { status: q.status } : {}),
    ...(q.verdict.length ? { verdict: q.verdict } : {}),
    ...(q.website !== null ? { has_website: q.website } : {}),
    ...(q.leads !== null ? { has_leads: q.leads } : {}),
    ...(q.q.trim() ? { q: q.q.trim() } : {}),
  }
}
