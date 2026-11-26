import { isoDateInDisplayTz } from "@/lib/format"
import { IN_FLIGHT_STATUSES } from "@/lib/status"
import type {
  Campaign,
  CampaignStats,
  FunnelStage,
  OrgStatus,
  PageRequest,
  Paginated,
  PipelineStage,
  SpendByAdapter,
  SpendByDay,
  SpendByProvider,
} from "@/lib/types"

/** Pure aggregations used by the mock data source (they mirror the SQL views). */

export const DAY_MS = 86_400_000

export const round2 = (n: number) => Math.round(n * 100) / 100
export const round6 = (n: number) => Math.round(n * 1e6) / 1e6

export interface SpendCall {
  ts: string
  provider: string
  adapter?: string
  stage: string | null
  est_usd: number
  actual_usd: number | null
  cache_hit: boolean
  status: string
}

export const spendOf = (c: Pick<SpendCall, "est_usd" | "actual_usd">) => Number(c.actual_usd ?? c.est_usd ?? 0)

export function paginate<T>(items: T[], page?: PageRequest): Paginated<T> {
  const page_size = Math.max(1, Math.min(500, page?.page_size ?? 50))
  const page_count = Math.max(1, Math.ceil(items.length / page_size))
  const p = Math.min(Math.max(1, page?.page ?? 1), page_count)
  return { items: items.slice((p - 1) * page_size, p * page_size), total: items.length, page: p, page_size, page_count }
}

/** Every calendar day (display time zone) between two instants, inclusive. */
export function dateRange(fromMs: number, toMs: number): string[] {
  const out: string[] = []
  const seen = new Set<string>()
  for (let t = fromMs; t <= toMs + DAY_MS; t += DAY_MS / 2) {
    const d = isoDateInDisplayTz(Math.min(t, toMs))
    if (!seen.has(d)) {
      seen.add(d)
      out.push(d)
    }
  }
  return out
}

export function spendByDay(calls: SpendCall[], fromMs: number, toMs: number): SpendByDay[] {
  const days = new Map<string, SpendByDay>()
  for (const d of dateRange(fromMs, toMs)) days.set(d, { date: d, spend_usd: 0, by_stage: {} })
  for (const c of calls) {
    const row = days.get(isoDateInDisplayTz(c.ts))
    if (!row) continue
    const s = spendOf(c)
    row.spend_usd += s
    const stage = (c.stage ?? "discovery") as PipelineStage
    row.by_stage[stage] = (row.by_stage[stage] ?? 0) + s
  }
  return [...days.values()].map((r) => ({
    ...r,
    spend_usd: round6(r.spend_usd),
    by_stage: Object.fromEntries(Object.entries(r.by_stage).map(([k, v]) => [k, round6(v ?? 0)])),
  }))
}

export function spendByProvider(calls: SpendCall[]): SpendByProvider[] {
  const m = new Map<string, SpendByProvider & { billable: number }>()
  for (const c of calls) {
    const r = m.get(c.provider) ?? { provider: c.provider, n_calls: 0, n_cache_hits: 0, n_errors: 0, spend_usd: 0, unit_cost_usd: null, billable: 0 }
    r.n_calls++
    if (c.cache_hit) r.n_cache_hits++
    if (c.status === "error") r.n_errors++
    const s = spendOf(c)
    r.spend_usd += s
    if (s > 0) r.billable++
    m.set(c.provider, r)
  }
  return [...m.values()]
    .map(({ billable, ...r }) => ({ ...r, spend_usd: round6(r.spend_usd), unit_cost_usd: billable > 0 ? round6(r.spend_usd / billable) : null }))
    .sort((a, b) => b.spend_usd - a.spend_usd)
}

/** Same as spendByProvider, keyed by gateway adapter (several adapters can share a provider). */
export function spendByAdapter(calls: SpendCall[]): SpendByAdapter[] {
  const groups = new Map<string, SpendCall[]>()
  for (const c of calls) {
    const key = `${c.provider}|${c.adapter ?? c.provider}`
    groups.set(key, [...(groups.get(key) ?? []), c])
  }
  return [...groups.entries()]
    .map(([key, cs]) => ({ ...spendByProvider(cs)[0], adapter: key.split("|")[1] }))
    .sort((a, b) => b.spend_usd - a.spend_usd)
}

const AFTER_FETCH: OrgStatus[] = [
  "fetched",
  "prefiltered",
  "qualifying",
  "qualified",
  "rejected",
  "uncertain",
  "social_pending",
  "people_pending",
  "email_pending",
  "lead_ready",
  "no_contact",
]
const QUALIFIED: OrgStatus[] = ["qualified", "people_pending", "email_pending", "lead_ready", "no_contact"]

/** Cumulative funnel from per-status counts (v_campaign_funnel). */
export function funnelStages(counts: Partial<Record<OrgStatus, number>>): FunnelStage[] {
  const sum = (ss: OrgStatus[]) => ss.reduce((s, k) => s + (counts[k] ?? 0), 0)
  const total = Object.values(counts).reduce((s, n) => s + (n ?? 0), 0)
  return [
    { key: "universe", label: "Universe", count: total },
    { key: "released", label: "Released", count: total - (counts.candidate ?? 0) - (counts.parked ?? 0) },
    { key: "fetched", label: "Fetched", count: sum(AFTER_FETCH) },
    { key: "prefiltered", label: "Prefiltered", count: sum(AFTER_FETCH.filter((s) => s !== "fetched")) },
    { key: "qualified", label: "Qualified", count: sum(QUALIFIED) },
    { key: "people_found", label: "People found", count: sum(["email_pending", "lead_ready"]) },
    { key: "lead_ready", label: "Lead ready", count: counts.lead_ready ?? 0 },
  ]
}

export function statsFrom(
  c: Campaign,
  input: {
    statusCounts: Partial<Record<OrgStatus, number>>
    qualifiedCount: number
    leads: { counted: boolean; status: string }[]
    spendUsd: number
    lastTimes: (string | null | undefined)[]
  },
): CampaignStats {
  const counts = input.statusCounts
  const total = Object.values(counts).reduce((s, n) => s + (n ?? 0), 0)
  const leads = input.leads.filter((l) => l.status !== "suppressed")
  const counted = leads.filter((l) => l.counted).length
  const spend = round2(input.spendUsd)
  const times = [...input.lastTimes, c.updated_at].filter((t): t is string => Boolean(t)).sort()
  return {
    orgs_total: total,
    orgs_released: total - (counts.candidate ?? 0) - (counts.parked ?? 0),
    orgs_qualified: input.qualifiedCount,
    orgs_rejected: counts.rejected ?? 0,
    orgs_in_flight: IN_FLIGHT_STATUSES.reduce((s, k) => s + (counts[k] ?? 0), 0),
    leads_total: leads.length,
    leads_counted: counted,
    spend_usd: spend,
    cost_per_lead_usd: counted > 0 ? round6(spend / counted) : null,
    progress: c.lead_target > 0 ? counted / c.lead_target : 0,
    budget_used: c.budget_usd > 0 ? spend / c.budget_usd : spend > 0 ? 1 : 0,
    last_activity_at: times[times.length - 1] ?? null,
    // The mock applies pipeline actions synchronously: nothing is ever left in the outbox.
    commands_pending: 0,
    last_command_kind: null,
    last_command_status: null,
  }
}

export function etaFrom(c: Campaign, stats: CampaignStats, nowMs: number): { leads_per_day: number; days_to_target: number | null } | null {
  if (c.status !== "running") return null
  const started = Date.parse(c.approved_at ?? c.created_at)
  const days = Math.max(0.5, (nowMs - started) / DAY_MS)
  const perDay = stats.leads_counted / days
  const remaining = Math.max(0, c.lead_target - stats.leads_counted)
  return { leads_per_day: Math.round(perDay * 10) / 10, days_to_target: perDay > 0 ? Math.ceil(remaining / perDay) : null }
}

export const QUALIFIED_STATUSES = QUALIFIED
