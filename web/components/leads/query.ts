import { icpKeySchema, leadSortSchema } from "@/lib/schemas"
import {
  CONTACT_TIERS,
  COUNTRY_CODES,
  QA_STATUSES,
  type ContactTier,
  type CountryCode,
  type IcpKey,
  type LeadFilters,
  type LeadRow,
  type LeadSort,
  type LeadStatus,
  type QaStatus,
} from "@/lib/types"

/**
 * URL state of the leads explorer (shared by server and client).
 *
 * /leads?view=a-tier&q=…&campaign=<id>&country=RS,HR&tier=A1,A2&icp=museum&qa=pending&li=1&freemail=1
 *        &sort=tier.asc&page=2&size=50&lead=<id>
 *
 * Every param is optional; defaults are omitted from the URL. `lead` (the open detail sheet) is
 * owned by the explorer and preserved when other params change.
 */

export type SearchParamsRecord = Record<string, string | string[] | undefined>

export const LEAD_VIEWS = [
  { key: "all", label: "All", description: "Every lead in scope" },
  { key: "a-tier", label: "A-tier", description: "Named decision-maker with a work email (A1, A2)" },
  { key: "needs-qa", label: "Needs QA", description: "Not reviewed by a human yet" },
  { key: "exported", label: "Exported", description: "Already exported to CSV" },
] as const

export type LeadViewKey = (typeof LEAD_VIEWS)[number]["key"]

/** Filters each saved view adds on top of the toolbar filters. */
export const LEAD_VIEW_FILTERS: Record<LeadViewKey, Pick<LeadFilters, "tier" | "qa_status" | "lead_status">> = {
  all: {},
  "a-tier": { tier: ["A1", "A2"] },
  "needs-qa": { qa_status: ["pending"] },
  exported: { lead_status: ["exported"] },
}

export const LEAD_PAGE_SIZES = [25, 50, 100] as const
export const DEFAULT_LEAD_PAGE_SIZE = 50
export const DEFAULT_LEAD_SORT: LeadSort = { field: "created_at", dir: "desc" }

export interface LeadsQuery {
  view: LeadViewKey
  q: string
  /** Campaign filter (ignored when the explorer is scoped to a campaign). */
  campaign: string | null
  country: CountryCode[]
  tier: ContactTier[]
  icp: IcpKey[]
  qa: QaStatus[]
  /** Only leads whose person has a LinkedIn profile. */
  linkedin: boolean
  /** Only free-mail contacts (B2 and personal free-mail). */
  freemail: boolean
  sort: LeadSort
  page: number
  size: number
}

/** Fixed scope of an embedded explorer (e.g. the campaign → Leads tab). */
export interface LeadsScope {
  campaignId?: string
}

/** A lead row plus fields the table shows that v_lead_export does not carry. */
/** A lead list row (v_lead_list already carries evidence count, best phone and ICP types). */
export type LeadListItem = LeadRow

export const DEFAULT_LEADS_QUERY: LeadsQuery = {
  view: "all",
  q: "",
  campaign: null,
  country: [],
  tier: [],
  icp: [],
  qa: [],
  linkedin: false,
  freemail: false,
  sort: DEFAULT_LEAD_SORT,
  page: 1,
  size: DEFAULT_LEAD_PAGE_SIZE,
}

const ICP_KEYS = icpKeySchema.options as readonly IcpKey[]
const SORT_FIELDS = leadSortSchema.shape.field.options as readonly LeadSort["field"][]

/* -------------------------------------------------------------------------------------------- */
/* Parsing                                                                                       */
/* -------------------------------------------------------------------------------------------- */

type ParamSource = SearchParamsRecord | URLSearchParams

function getParam(src: ParamSource, key: string): string | undefined {
  if (src instanceof URLSearchParams) return src.get(key) ?? undefined
  const v = src[key]
  return Array.isArray(v) ? v[0] : v
}

export function parseList<T extends string>(raw: string | undefined, allowed: readonly T[]): T[] {
  if (!raw) return []
  const set = new Set<T>()
  for (const part of raw.split(",")) {
    const v = part.trim() as T
    if (allowed.includes(v)) set.add(v)
  }
  return [...set]
}

export function parseFlag(raw: string | undefined): boolean {
  return raw === "1" || raw === "true"
}

export function parsePositiveInt(raw: string | undefined, fallback: number, max = 10_000): number {
  const n = Number(raw)
  return Number.isInteger(n) && n >= 1 && n <= max ? n : fallback
}

export function parseLeadSort(raw: string | undefined): LeadSort {
  if (!raw) return DEFAULT_LEAD_SORT
  const [field, dir] = raw.split(".")
  if (!SORT_FIELDS.includes(field as LeadSort["field"])) return DEFAULT_LEAD_SORT
  return { field: field as LeadSort["field"], dir: dir === "asc" ? "asc" : "desc" }
}

export function parseLeadsQuery(src: ParamSource): LeadsQuery {
  const view = getParam(src, "view")
  const size = parsePositiveInt(getParam(src, "size"), DEFAULT_LEAD_PAGE_SIZE)
  return {
    view: LEAD_VIEWS.some((v) => v.key === view) ? (view as LeadViewKey) : "all",
    q: (getParam(src, "q") ?? "").slice(0, 200),
    campaign: getParam(src, "campaign")?.slice(0, 64) || null,
    country: parseList(getParam(src, "country"), COUNTRY_CODES),
    tier: parseList(getParam(src, "tier"), CONTACT_TIERS),
    icp: parseList(getParam(src, "icp"), ICP_KEYS),
    qa: parseList(getParam(src, "qa"), QA_STATUSES),
    linkedin: parseFlag(getParam(src, "li")),
    freemail: parseFlag(getParam(src, "freemail")),
    sort: parseLeadSort(getParam(src, "sort")),
    page: parsePositiveInt(getParam(src, "page"), 1),
    size: (LEAD_PAGE_SIZES as readonly number[]).includes(size) ? size : DEFAULT_LEAD_PAGE_SIZE,
  }
}

/* -------------------------------------------------------------------------------------------- */
/* Serialising                                                                                   */
/* -------------------------------------------------------------------------------------------- */

export function serializeLeadsQuery(query: LeadsQuery, extra?: Record<string, string | null | undefined>): string {
  const p = new URLSearchParams()
  if (query.view !== "all") p.set("view", query.view)
  if (query.q.trim()) p.set("q", query.q.trim())
  if (query.campaign) p.set("campaign", query.campaign)
  if (query.country.length) p.set("country", query.country.join(","))
  if (query.tier.length) p.set("tier", query.tier.join(","))
  if (query.icp.length) p.set("icp", query.icp.join(","))
  if (query.qa.length) p.set("qa", query.qa.join(","))
  if (query.linkedin) p.set("li", "1")
  if (query.freemail) p.set("freemail", "1")
  if (query.sort.field !== DEFAULT_LEAD_SORT.field || query.sort.dir !== DEFAULT_LEAD_SORT.dir) {
    p.set("sort", `${query.sort.field}.${query.sort.dir}`)
  }
  if (query.page > 1) p.set("page", String(query.page))
  if (query.size !== DEFAULT_LEAD_PAGE_SIZE) p.set("size", String(query.size))
  for (const [k, v] of Object.entries(extra ?? {})) if (v) p.set(k, v)
  // Commas are legal in a query string; keep lists readable (country=RS,HR).
  const s = p.toString().replace(/%2C/gi, ",")
  return s ? `?${s}` : ""
}

/** True when any toolbar filter (not the view, sort or page) is active. */
export function hasActiveLeadFilters(query: LeadsQuery, scope?: LeadsScope): boolean {
  return Boolean(
    query.q.trim() ||
      (!scope?.campaignId && query.campaign) ||
      query.country.length ||
      query.tier.length ||
      query.icp.length ||
      query.qa.length ||
      query.linkedin ||
      query.freemail,
  )
}

/* -------------------------------------------------------------------------------------------- */
/* Mapping to the DataSource contract                                                            */
/* -------------------------------------------------------------------------------------------- */

function intersect<T>(a: T[] | undefined, b: T[] | undefined): T[] | undefined | null {
  if (!a?.length) return b?.length ? b : undefined
  if (!b?.length) return a
  const out = a.filter((x) => b.includes(x))
  return out.length ? out : null
}

/**
 * LeadFilters for the query + view, or null when the combination can never match (e.g. tier B1
 * inside the A-tier view).
 */
export function toLeadFilters(query: LeadsQuery, scope: LeadsScope = {}, view: LeadViewKey = query.view): LeadFilters | null {
  const v = LEAD_VIEW_FILTERS[view]
  const tier = intersect<ContactTier>(query.tier, v.tier)
  const qa = intersect<QaStatus>(query.qa, v.qa_status)
  const status = intersect<LeadStatus>(undefined, v.lead_status)
  if (tier === null || qa === null || status === null) return null
  const campaign = scope.campaignId ?? query.campaign ?? undefined
  return {
    ...(campaign ? { campaign_id: campaign } : {}),
    ...(query.country.length ? { country: query.country } : {}),
    ...(tier ? { tier } : {}),
    ...(qa ? { qa_status: qa } : {}),
    ...(status ? { lead_status: status } : {}),
    ...(query.freemail ? { freemail_only: true } : {}),
    ...(query.icp.length ? { icp_type: query.icp } : {}),
    ...(query.linkedin ? { has_linkedin: true } : {}),
    ...(query.q.trim() ? { q: query.q.trim() } : {}),
  }
}

/** Same predicate as the saved view, for client-side counting over an already-fetched set. */
export function matchesView(row: Pick<LeadRow, "tier" | "qa_status" | "lead_status">, view: LeadViewKey): boolean {
  const v = LEAD_VIEW_FILTERS[view]
  if (v.tier && !v.tier.includes(row.tier)) return false
  if (v.qa_status && !v.qa_status.includes(row.qa_status)) return false
  if (v.lead_status && !v.lead_status.includes(row.lead_status)) return false
  return true
}

/** Free-mail contact (B2 tier or a free-mail email class). */
export function isFreemail(row: Pick<LeadRow, "tier" | "email_class">): boolean {
  return row.tier === "B2" || row.email_class === "org_freemail" || row.email_class === "personal_freemail"
}
