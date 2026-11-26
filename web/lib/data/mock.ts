import { io } from "next/cache"

import { COUNTRIES } from "@/lib/countries"
import { buildMockDb, type MockDb } from "@/lib/data/mock-seed"
import { compileSpec, estimateUniverse } from "@/lib/data/mock-spec"
import { DataSourceError, type DataSource, type RerunStage } from "@/lib/data/source"
import { DAY_MS, etaFrom, funnelStages, paginate, round6, spendByAdapter, spendByDay, spendByProvider, spendOf, statsFrom } from "@/lib/data/derive"
import { isoDateInDisplayTz } from "@/lib/format"
import { ICPS } from "@/lib/seed/icps"
import { PERSONAS } from "@/lib/seed/personas"
import { bestTier, compareTiers, TIER_META } from "@/lib/tiers"
import { matchesQuery } from "@/lib/translit"
import {
  CONTACT_TIERS,
  PIPELINE_STAGES,
  type ActivityEvent,
  type AppSettings,
  type BulkResult,
  type Campaign,
  type CampaignChange,
  type CampaignFunnel,
  type CampaignInput,
  type CampaignOrg,
  type CampaignSpec,
  type CampaignSpecPreview,
  type CampaignSpend,
  type CampaignSpendRow,
  type CampaignStats,
  type CampaignStatus,
  type CampaignSummary,
  type CommandKind,
  type CommandStatus,
  type CountryCode,
  type CountryPack,
  type FunnelStage,
  type IcpDef,
  type IcpKey,
  type Lead,
  type LeadDetail,
  type LeadFilters,
  type LeadRow,
  type LeadSort,
  type LeadStatus,
  type ManualTask,
  type ManualTaskInput,
  type ModelRoute,
  type ModelRoutePatch,
  type OrgCost,
  type OrgDetail,
  type OrgFilters,
  type OrgRow,
  type OrgSort,
  type OrgStatus,
  type PageRequest,
  type Paginated,
  type PersonaDef,
  type PipelineCommand,
  type PipelineStage,
  type ProviderRoute,
  type ProviderRoutePatch,
  type QaStatus,
  type SearchResult,
  type SpendByStage,
  type SpendOverview,
  type TierBreakdown,
  type UniverseEstimate,
} from "@/lib/types"

/* -------------------------------------------------------------------------------------------- */
/* Singleton store (survives HMR in dev via globalThis)                                         */
/* -------------------------------------------------------------------------------------------- */

const globalStore = globalThis as typeof globalThis & {
  __bizhackMockDb?: MockDb
  __bizhackMockCommands?: PipelineCommand[]
  __bizhackMockTasks?: ManualTask[]
}

function store(): MockDb {
  if (!globalStore.__bizhackMockDb) globalStore.__bizhackMockDb = buildMockDb(Date.now())
  return globalStore.__bizhackMockDb
}

function commandStore(): PipelineCommand[] {
  if (!globalStore.__bizhackMockCommands) globalStore.__bizhackMockCommands = []
  return globalStore.__bizhackMockCommands
}

function taskStore(): ManualTask[] {
  if (!globalStore.__bizhackMockTasks) globalStore.__bizhackMockTasks = []
  return globalStore.__bizhackMockTasks
}

const BASE_LATENCY = Number(process.env.MOCK_LATENCY_MS ?? 120)

async function latency(factor = 1): Promise<void> {
  // io() keeps mock reads out of prerendered shells (Cache Components) — they behave like real I/O.
  await io()
  const ms = BASE_LATENCY * factor * (0.6 + Math.random() * 0.8)
  if (ms > 0) await new Promise((r) => setTimeout(r, ms))
}

const clone = <T,>(v: T): T => structuredClone(v)

const DAY = DAY_MS

/* -------------------------------------------------------------------------------------------- */
/* Derivations (mirror the SQL views)                                                           */
/* -------------------------------------------------------------------------------------------- */

function campaignStats(db: MockDb, c: Campaign): CampaignStats {
  const cos = db.campaignOrgs.filter((co) => co.campaign_id === c.id)
  const statusCounts: Partial<Record<OrgStatus, number>> = {}
  for (const co of cos) statusCounts[co.status] = (statusCounts[co.status] ?? 0) + 1
  const calls = db.calls.filter((x) => x.campaign_id === c.id)
  return statsFrom(c, {
    statusCounts,
    qualifiedCount: cos.filter((co) => co.verdict === "yes").length,
    leads: db.leads.filter((l) => l.campaign_id === c.id),
    spendUsd: calls.reduce((s, x) => s + spendOf(x), 0),
    lastTimes: [...cos.map((co) => co.updated_at), calls.at(-1)?.ts],
  })
}

function summary(db: MockDb, c: Campaign): CampaignSummary {
  return { ...clone(c), stats: campaignStats(db, c) }
}

function leadRow(db: MockDb, l: Lead): LeadRow {
  const org = db.orgs.find((o) => o.id === l.org_id)!
  const person = l.person_id ? db.people.find((p) => p.id === l.person_id) ?? null : null
  const contact = l.best_contact_id ? db.contacts.find((c) => c.id === l.best_contact_id) ?? null : null
  const co = db.campaignOrgs.find((x) => x.campaign_id === l.campaign_id && x.org_id === l.org_id)
  const verdict = co?.verdict_id ? db.verdicts.find((v) => v.id === co.verdict_id) ?? null : null
  const ev = verdict?.evidence[0] ?? null
  const campaign = db.campaigns.find((c) => c.id === l.campaign_id)
  return {
    lead_id: l.id,
    campaign_id: l.campaign_id,
    campaign_name: campaign?.name ?? "",
    org_id: l.org_id,
    person_id: l.person_id,
    tier: l.tier,
    persona_key: l.persona_key,
    score: l.score,
    counted: l.counted,
    qa_status: l.qa_status,
    lead_status: l.status,
    exported_at: l.exported_at,
    created_at: l.created_at,
    org_name: org.name_orig,
    org_name_latn: org.name_latn,
    country: org.country,
    icp_class: org.icp_class,
    municipality: org.municipality,
    city: org.city,
    website_url: org.website_url,
    website_domain: org.website_domain,
    person_name: person?.full_name ?? null,
    person_role_raw: person?.role_raw ?? null,
    person_role: person?.role_norm ?? null,
    person_role_tier: person?.role_tier ?? null,
    person_linkedin_url: person?.linkedin_url ?? null,
    person_source_url: person?.source_url ?? null,
    person_last_confirmed: person?.last_confirmed ?? null,
    contact_channel: contact?.channel ?? null,
    contact_value: contact?.value ?? null,
    email_class: contact?.email_class ?? null,
    contact_verify_status: contact?.verify_status ?? null,
    contact_provenance: contact?.provenance ?? null,
    contact_source_url: contact?.source_url ?? null,
    verdict_id: verdict?.id ?? null,
    verdict: verdict?.verdict ?? null,
    evidence_tier: verdict?.evidence_tier ?? null,
    confidence: verdict?.confidence ?? null,
    last_event_date: verdict?.last_event_date ?? null,
    evidence_quote: ev?.quote_orig ?? null,
    evidence_quote_en: ev?.quote_en ?? null,
    evidence_url: ev?.url ?? null,
    evidence_date: ev?.event_date ?? null,
    evidence_verified: ev?.verified ?? null,
    evidence_count: verdict?.evidence.length ?? 0,
    phone: leadPhone(db, l, org.phones_e164),
    icp_types: org.icp_types,
  }
}

/** Same rule as v_lead_list.phone: the person's phone, else the org's first number. */
function leadPhone(db: MockDb, l: Lead, orgPhones: string[]): string | null {
  const phones = db.contacts.filter((c) => c.org_id === l.org_id && c.channel === "phone")
  return (
    (l.person_id ? phones.find((c) => c.person_id === l.person_id)?.value : undefined) ??
    orgPhones[0] ??
    phones.find((c) => c.person_id === null)?.value ??
    null
  )
}

function latestMembership(db: MockDb, orgId: string, campaignId?: string): CampaignOrg | null {
  const ms = db.campaignOrgs.filter((co) => co.org_id === orgId)
  if (campaignId) return ms.find((m) => m.campaign_id === campaignId) ?? null
  return ms.sort((a, b) => b.updated_at.localeCompare(a.updated_at))[0] ?? null
}

function orgRow(db: MockDb, orgId: string, campaignId?: string): OrgRow {
  const org = db.orgs.find((o) => o.id === orgId)!
  const ms = db.campaignOrgs.filter((co) => co.org_id === orgId)
  const leads = db.leads.filter((l) => l.org_id === orgId && (!campaignId || l.campaign_id === campaignId))
  const membership = latestMembership(db, orgId, campaignId)
  return {
    id: org.id,
    name_orig: org.name_orig,
    name_latn: org.name_latn,
    script: org.script,
    country: org.country,
    icp_class: org.icp_class,
    icp_types: org.icp_types,
    city: org.city,
    municipality: org.municipality,
    website_url: org.website_url,
    website_domain: org.website_domain,
    has_own_domain: org.has_own_domain,
    lifecycle: org.status,
    campaign_org: clone(membership),
    n_campaigns: ms.length,
    n_leads: leads.length,
    best_tier: bestTier(leads.map((l) => l.tier)),
    socials: db.socials.filter((x) => x.org_id === orgId).map((x) => ({ platform: x.platform, handle: x.handle, url: x.url })),
    identifiers: clone(db.identifiers[orgId] ?? []),
    evidence_count: membership?.verdict_id ? (db.verdicts.find((v) => v.id === membership.verdict_id)?.evidence.length ?? 0) : 0,
    updated_at: [org.updated_at, ...ms.map((m) => m.updated_at)].sort().at(-1) ?? org.updated_at,
  }
}

function dir(d: "asc" | "desc") {
  return d === "asc" ? 1 : -1
}

const STATUS_TRANSITIONS: Record<CampaignStatus, CampaignStatus[]> = {
  draft: ["approved"],
  approved: ["running", "draft"],
  running: ["paused", "done"],
  paused: ["running", "done"],
  budget_blocked: ["running", "done"],
  exhausted: ["done"],
  done: [],
}

const REQUEUE_STATUS: Record<RerunStage, OrgStatus> = {
  crawl: "released",
  prefilter: "fetched",
  qualify: "qualifying",
  social: "social_pending",
  people: "people_pending",
  email: "email_pending",
}

function validateInput(input: CampaignInput) {
  if (!input.name?.trim()) throw new DataSourceError("invalid", "Campaign name is required")
  if (!COUNTRIES.some((c) => c.code === input.country)) throw new DataSourceError("invalid", `Unknown country ${input.country}`)
  if (!input.icp_keys?.length) throw new DataSourceError("invalid", "Pick at least one organisation type")
  if (!input.condition_text?.trim()) throw new DataSourceError("invalid", "Qualification condition is required")
  if (!(input.lead_target > 0)) throw new DataSourceError("invalid", "Lead target must be greater than 0")
  if (!(input.budget_usd >= 0)) throw new DataSourceError("invalid", "Budget must be 0 or more")
  if (!(input.recency_months >= 1 && input.recency_months <= 60)) throw new DataSourceError("invalid", "Recency window must be 1–60 months")
}

/* -------------------------------------------------------------------------------------------- */
/* MockDataSource                                                                               */
/* -------------------------------------------------------------------------------------------- */

export class MockDataSource implements DataSource {
  readonly kind = "mock" as const

  private uid(): string {
    return crypto.randomUUID()
  }

  private nowIso(): string {
    return new Date().toISOString()
  }

  private pushActivity(campaignId: string, kind: ActivityEvent["kind"], title: string, detail?: string, actor = "You") {
    store().activity.unshift({ id: this.uid(), campaign_id: campaignId, at: this.nowIso(), kind, title, detail, actor })
  }

  /* Campaigns -------------------------------------------------------------------------------- */

  async listCampaigns(filters?: { status?: CampaignStatus[]; country?: CountryCode[]; q?: string }): Promise<CampaignSummary[]> {
    await latency()
    const db = store()
    return db.campaigns
      .filter((c) => !filters?.status?.length || filters.status.includes(c.status))
      .filter((c) => !filters?.country?.length || filters.country.includes(c.country))
      .filter((c) => !filters?.q || matchesQuery([c.name, c.condition_text, c.country], filters.q))
      .map((c) => summary(db, c))
      .sort((a, b) => (b.stats.last_activity_at ?? b.updated_at).localeCompare(a.stats.last_activity_at ?? a.updated_at))
  }

  async getCampaign(id: string): Promise<CampaignSummary | null> {
    await latency()
    const db = store()
    const c = db.campaigns.find((x) => x.id === id)
    return c ? summary(db, c) : null
  }

  /** Records a command the mock already applied (so the UI sees the same shape as Postgres). */
  private command(kind: CommandKind, campaignId: string, opts: { orgId?: string | null; payload?: Record<string, unknown>; result?: Record<string, unknown>; status?: CommandStatus; error?: string } = {}): PipelineCommand {
    const now = this.nowIso()
    const cmd: PipelineCommand = {
      id: this.uid(),
      kind,
      campaign_id: campaignId,
      org_id: opts.orgId ?? null,
      payload: opts.payload ?? {},
      status: opts.status ?? "done",
      attempts: 1,
      error: opts.error ?? null,
      result: opts.result ?? {},
      created_by: "console",
      created_at: now,
      started_at: now,
      finished_at: now,
    }
    commandStore().unshift(cmd)
    return clone(cmd)
  }

  async createCampaign(input: CampaignInput): Promise<CampaignChange> {
    await latency(3)
    validateInput(input)
    const db = store()
    const now = this.nowIso()
    const preview = compileSpec(input)
    const campaign: Campaign = {
      id: this.uid(),
      name: input.name.trim(),
      country: input.country,
      icp_keys: input.icp_keys,
      condition_text: input.condition_text.trim(),
      condition_key: `kids_family_events@${input.recency_months}m`,
      personas: input.personas,
      persona_pack_id: null,
      lead_target: input.lead_target,
      lead_unit: input.lead_unit ?? "org",
      min_contact_tier: input.min_contact_tier ?? null,
      budget_usd: input.budget_usd,
      max_cpl_usd: input.max_cpl_usd ?? null,
      daily_org_cap: null,
      recency_months: input.recency_months,
      linkedin_mode: input.linkedin_mode,
      levers: input.levers,
      max_people_per_org: input.max_people_per_org ?? 2,
      areas: [...new Set((input.areas ?? []).map((a) => a.trim()).filter(Boolean))],
      max_places: input.max_places ?? null,
      duplicated_from: input.duplicated_from ?? null,
      deadline: input.deadline ?? null,
      status: "draft",
      current_spec_version: 1,
      created_by: "You",
      approved_by: null,
      approved_at: null,
      created_at: now,
      updated_at: now,
    }
    db.campaigns.unshift(campaign)
    const { est_compile_cost_usd, ...spec } = preview
    db.specs.push({ ...spec, id: this.uid(), campaign_id: campaign.id, version: 1, created_at: now, approved_at: null, approved_by: null })
    db.calls.push({
      id: this.uid(),
      ts: now,
      provider: "openrouter",
      adapter: "openrouter",
      adapter_version: "1",
      capability: "llm",
      purpose: "compile",
      campaign_id: campaign.id,
      org_id: null,
      stage: "compile",
      units: 16000,
      unit_type: "tokens",
      est_usd: est_compile_cost_usd,
      actual_usd: null,
      cache_hit: false,
      status: "ok",
      error_class: null,
      latency_ms: 41000,
    })
    this.pushActivity(campaign.id, "created", "Campaign created")
    this.pushActivity(campaign.id, "spec_compiled", "Spec v1 compiled", `Universe ≈ ${preview.feasibility.universe_size.toLocaleString("en-US")} orgs`)
    const command = this.command("campaign.compile", campaign.id, { result: { version: 1 } })
    return { ...clone(campaign), command }
  }

  async updateCampaignStatus(id: string, status: CampaignStatus): Promise<CampaignChange> {
    await latency(2)
    const db = store()
    const c = db.campaigns.find((x) => x.id === id)
    if (!c) throw new DataSourceError("not_found", "Campaign not found")
    if (c.status === status) return { ...clone(c), command: null }
    if (!STATUS_TRANSITIONS[c.status].includes(status)) {
      throw new DataSourceError("conflict", `Can't change a ${c.status.replace("_", " ")} campaign to ${status.replace("_", " ")}`)
    }
    const stats = campaignStats(db, c)
    if (c.status === "budget_blocked" && status === "running" && stats.spend_usd >= c.budget_usd) {
      throw new DataSourceError("conflict", "Raise the budget above current spend before resuming")
    }
    const prev = c.status
    const now = this.nowIso()
    c.status = status
    c.updated_at = now
    if (status === "approved") {
      c.approved_at = now
      c.approved_by = "You"
      const spec = db.specs.filter((s) => s.campaign_id === id).sort((a, b) => b.version - a.version)[0]
      if (spec) {
        spec.approved_at = now
        spec.approved_by = "You"
      }
      // Attach universe orgs as candidates (S1 is shared per country × ICP).
      const members = new Set(db.campaignOrgs.filter((co) => co.campaign_id === id).map((co) => co.org_id))
      for (const org of db.orgs) {
        if (org.country !== c.country || members.has(org.id)) continue
        if (!org.icp_types.some((k) => c.icp_keys.includes(k))) continue
        const p = Math.round((0.3 + Math.random() * 0.6) * 100) / 100
        const est = Math.round((0.004 + Math.random() * 0.012) * 1e6) / 1e6
        const co: CampaignOrg = {
          id: this.uid(),
          campaign_id: id,
          campaign_name: c.name,
          org_id: org.id,
          status: "candidate",
          p_qual: p,
          p_contact: 0.7,
          est_cost_usd: est,
          priority: Math.round((p / est) * 10) / 10,
          wave_no: null,
          prefilter_band: null,
          verdict_id: null,
          verdict: null,
          confidence: null,
          cost_usd: 0,
          attempts: 0,
          last_error_class: null,
          released_at: null,
          created_at: now,
          updated_at: now,
        }
        db.campaignOrgs.push(co)
        db.timelines[co.id] = [{ status: "candidate", stage: "discovery", at: now, label: "Added to universe" }]
      }
      this.pushActivity(id, "approved", "Spec approved")
    } else if (status === "running") {
      if (prev === "approved") {
        this.pushActivity(id, "started", "Campaign started")
        await this.releaseNow(c, 20)
      } else {
        this.pushActivity(id, "resumed", "Campaign resumed")
      }
    } else if (status === "paused") {
      this.pushActivity(id, "paused", "Campaign paused")
    } else if (status === "done") {
      this.pushActivity(id, "completed", "Campaign marked done")
    } else if (status === "draft") {
      c.approved_at = null
      c.approved_by = null
    }
    const kind: CommandKind | null =
      status === "running" ? (prev === "approved" ? "campaign.start" : "campaign.resume") : status === "paused" ? "campaign.pause" : status === "done" ? "campaign.cancel" : null
    const command = kind ? this.command(kind, id, { result: { status, previous_status: prev } }) : null
    return { ...clone(c), command }
  }

  async updateCampaignLimits(id: string, patch: { budget_usd?: number; lead_target?: number; max_cpl_usd?: number | null }): Promise<Campaign> {
    await latency(2)
    const db = store()
    const c = db.campaigns.find((x) => x.id === id)
    if (!c) throw new DataSourceError("not_found", "Campaign not found")
    if (patch.budget_usd !== undefined) {
      if (!(patch.budget_usd >= 0)) throw new DataSourceError("invalid", "Budget must be 0 or more")
      c.budget_usd = patch.budget_usd
    }
    if (patch.lead_target !== undefined) {
      if (!(patch.lead_target > 0)) throw new DataSourceError("invalid", "Lead target must be greater than 0")
      c.lead_target = patch.lead_target
    }
    if (patch.max_cpl_usd !== undefined) c.max_cpl_usd = patch.max_cpl_usd
    c.updated_at = this.nowIso()
    return clone(c)
  }

  async compileSpecPreview(input: CampaignInput): Promise<CampaignSpecPreview> {
    await latency(6)
    validateInput(input)
    return compileSpec(input)
  }

  async getCampaignSpec(campaignId: string, version?: number): Promise<CampaignSpec | null> {
    await latency()
    const specs = store()
      .specs.filter((s) => s.campaign_id === campaignId)
      .sort((a, b) => b.version - a.version)
    const spec = version !== undefined ? specs.find((s) => s.version === version) : specs[0]
    return spec ? clone(spec) : null
  }

  async listCampaignActivity(campaignId: string, opts?: { limit?: number }): Promise<ActivityEvent[]> {
    await latency()
    return clone(
      store()
        .activity.filter((a) => a.campaign_id === campaignId)
        .sort((a, b) => b.at.localeCompare(a.at))
        .slice(0, opts?.limit ?? 200),
    )
  }

  private async releaseNow(c: Campaign, n: number): Promise<number> {
    const db = store()
    const candidates = db.campaignOrgs
      .filter((co) => co.campaign_id === c.id && co.status === "candidate")
      .sort((a, b) => b.priority - a.priority)
      .slice(0, n)
    if (candidates.length === 0) return 0
    const wave = Math.max(0, ...db.campaignOrgs.filter((co) => co.campaign_id === c.id).map((co) => co.wave_no ?? 0)) + 1
    const now = this.nowIso()
    for (const co of candidates) {
      co.status = "released"
      co.wave_no = wave
      co.released_at = now
      co.updated_at = now
      db.timelines[co.id] = [...(db.timelines[co.id] ?? []), { status: "released", stage: null, at: now, label: `Released in wave ${wave}`, detail: "Manual release" }]
    }
    this.pushActivity(c.id, "wave_released", `Wave ${wave} released`, `${candidates.length} orgs released by priority`)
    return candidates.length
  }

  async releaseBatch(campaignId: string, n: number): Promise<{ released: number; command: PipelineCommand | null }> {
    await latency(2)
    const c = store().campaigns.find((x) => x.id === campaignId)
    if (!c) throw new DataSourceError("not_found", "Campaign not found")
    if (!["running", "approved", "paused"].includes(c.status)) {
      throw new DataSourceError("conflict", "Orgs can only be released for approved, running or paused campaigns")
    }
    if (!(n > 0)) throw new DataSourceError("invalid", "Release at least 1 org")
    const released = await this.releaseNow(c, Math.floor(n))
    return { released, command: this.command("campaign.release", campaignId, { payload: { n: Math.floor(n) }, result: { released, requested: Math.floor(n) } }) }
  }

  /* Commands -------------------------------------------------------------------------------- */

  async getCommand(id: string): Promise<PipelineCommand | null> {
    await latency(0.3)
    const cmd = commandStore().find((x) => x.id === id)
    return cmd ? clone(cmd) : null
  }

  async listCommands(campaignId: string, opts?: { limit?: number; status?: CommandStatus[] }): Promise<PipelineCommand[]> {
    await latency(0.3)
    return clone(
      commandStore()
        .filter((x) => x.campaign_id === campaignId && (!opts?.status?.length || opts.status.includes(x.status)))
        .slice(0, opts?.limit ?? 50),
    )
  }

  /* Funnel, spend, tiers ---------------------------------------------------------------------- */

  async getCampaignFunnel(campaignId: string): Promise<CampaignFunnel | null> {
    await latency()
    const db = store()
    const c = db.campaigns.find((x) => x.id === campaignId)
    if (!c) return null
    const cos = db.campaignOrgs.filter((co) => co.campaign_id === campaignId)
    const byStatus = new Map<OrgStatus, CampaignFunnel["by_status"][number]>()
    for (const co of cos) {
      const r = byStatus.get(co.status) ?? { campaign_id: campaignId, status: co.status, n_orgs: 0, cost_usd: 0, last_change_at: null }
      r.n_orgs++
      r.cost_usd = round6(r.cost_usd + co.cost_usd)
      if (!r.last_change_at || co.updated_at > r.last_change_at) r.last_change_at = co.updated_at
      byStatus.set(co.status, r)
    }
    const counts: Partial<Record<OrgStatus, number>> = {}
    for (const r of byStatus.values()) counts[r.status] = r.n_orgs
    const stages: FunnelStage[] = funnelStages(counts)
    const eta = etaFrom(c, campaignStats(db, c), Date.now())
    return { campaign_id: campaignId, by_status: [...byStatus.values()], stages, eta }
  }

  async getCampaignSpend(campaignId: string, opts?: { days?: number }): Promise<CampaignSpend | null> {
    await latency()
    const db = store()
    const c = db.campaigns.find((x) => x.id === campaignId)
    if (!c) return null
    const calls = db.calls.filter((x) => x.campaign_id === campaignId)
    const rowsMap = new Map<string, CampaignSpendRow>()
    for (const x of calls) {
      const stage = (x.stage ?? "discovery") as PipelineStage
      const key = `${x.provider}|${stage}`
      const r = rowsMap.get(key) ?? {
        campaign_id: campaignId,
        provider: x.provider,
        stage,
        n_calls: 0,
        n_cache_hits: 0,
        n_errors: 0,
        est_usd: 0,
        actual_usd: null,
        spend_usd: 0,
        first_call_at: x.ts,
        last_call_at: x.ts,
      }
      r.n_calls++
      if (x.cache_hit) r.n_cache_hits++
      if (x.status === "error") r.n_errors++
      r.est_usd = round6(r.est_usd + x.est_usd)
      if (x.actual_usd !== null) r.actual_usd = round6((r.actual_usd ?? 0) + x.actual_usd)
      r.spend_usd = round6(r.spend_usd + spendOf(x))
      if (x.ts < r.first_call_at) r.first_call_at = x.ts
      if (x.ts > r.last_call_at) r.last_call_at = x.ts
      rowsMap.set(key, r)
    }
    const by_stage: SpendByStage[] = PIPELINE_STAGES.map((stage) => {
      const cs = calls.filter((x) => (x.stage ?? "discovery") === stage)
      return { stage, n_calls: cs.length, spend_usd: round6(cs.reduce((s, x) => s + spendOf(x), 0)) }
    })
    const first = calls.length ? Date.parse(calls[0].ts) : Date.parse(c.created_at)
    const last = c.status === "running" ? Date.now() : calls.length ? Date.parse(calls[calls.length - 1].ts) : Date.now()
    const from = opts?.days ? Math.max(first, Date.now() - opts.days * DAY) : first
    return {
      campaign_id: campaignId,
      total_usd: round6(calls.reduce((s, x) => s + spendOf(x), 0)),
      budget_usd: c.budget_usd,
      by_stage,
      by_provider: spendByProvider(calls),
      by_day: spendByDay(calls, from, Math.max(from, last)),
      rows: [...rowsMap.values()].sort((a, b) => b.spend_usd - a.spend_usd),
    }
  }

  async getTierBreakdown(campaignId?: string): Promise<TierBreakdown> {
    await latency()
    const db = store()
    const campaignIds = campaignId ? [campaignId] : db.campaigns.map((c) => c.id)
    const leads = db.leads.filter((l) => campaignIds.includes(l.campaign_id) && l.status !== "suppressed")
    // Attribute each org's cost to its leads, then spread unattributed spend (rejected orgs,
    // discovery, compile) over all leads proportionally.
    const tierCost = new Map<string, number>()
    let attributed = 0
    for (const l of leads) {
      const co = db.campaignOrgs.find((x) => x.campaign_id === l.campaign_id && x.org_id === l.org_id)
      const nAtOrg = leads.filter((x) => x.campaign_id === l.campaign_id && x.org_id === l.org_id).length
      const share = (co?.cost_usd ?? 0) / Math.max(1, nAtOrg)
      tierCost.set(l.tier, (tierCost.get(l.tier) ?? 0) + share)
      attributed += share
    }
    const total = db.calls.filter((x) => x.campaign_id && campaignIds.includes(x.campaign_id)).reduce((s, x) => s + spendOf(x), 0)
    const overheadPerLead = leads.length ? Math.max(0, total - attributed) / leads.length : 0
    const rows = CONTACT_TIERS.map((tier) => {
      const ls = leads.filter((l) => l.tier === tier)
      const cost = (tierCost.get(tier) ?? 0) + overheadPerLead * ls.length
      return {
        tier,
        n_leads: ls.length,
        n_counted: ls.filter((l) => l.counted).length,
        share: leads.length ? ls.length / leads.length : 0,
        cost_per_lead_usd: ls.length ? round6(cost / ls.length) : null,
      }
    })
    return { campaign_id: campaignId ?? null, total_leads: leads.length, rows }
  }

  async getSpendOverview(opts?: { days?: number }): Promise<SpendOverview> {
    await latency()
    const db = store()
    const days = opts?.days ?? 30
    const now = Date.now()
    const from = now - days * DAY
    const calls = db.calls.filter((x) => Date.parse(x.ts) >= from)
    const monthStart = `${isoDateInDisplayTz(now).slice(0, 7)}-01`
    const mtd = db.calls.filter((x) => isoDateInDisplayTz(x.ts) >= monthStart).reduce((s, x) => s + spendOf(x), 0)
    return {
      days,
      total_usd: round6(calls.reduce((s, x) => s + spendOf(x), 0)),
      month_to_date_usd: round6(mtd),
      by_provider: spendByProvider(calls),
      by_adapter: spendByAdapter(calls),
      by_day: spendByDay(calls, from, now),
      by_campaign: db.campaigns.map((c) => ({
        campaign_id: c.id,
        name: c.name,
        status: c.status,
        budget_usd: c.budget_usd,
        spend_usd: round6(db.calls.filter((x) => x.campaign_id === c.id).reduce((s, x) => s + spendOf(x), 0)),
      })),
    }
  }

  /* Leads ----------------------------------------------------------------------------------- */

  async listLeads(filters: LeadFilters = {}, sort: LeadSort = { field: "created_at", dir: "desc" }, page?: PageRequest): Promise<Paginated<LeadRow>> {
    await latency()
    const db = store()
    let rows = db.leads
      .filter((l) => !filters.campaign_id || l.campaign_id === filters.campaign_id)
      .filter((l) => !filters.tier?.length || filters.tier.includes(l.tier))
      .filter((l) => !filters.lead_status?.length || filters.lead_status.includes(l.status))
      .filter((l) => !filters.qa_status?.length || filters.qa_status.includes(l.qa_status))
      .filter((l) => !filters.persona_key?.length || (l.persona_key !== null && filters.persona_key.includes(l.persona_key)))
      .filter((l) => filters.counted === undefined || l.counted === filters.counted)
      .map((l) => leadRow(db, l))
      .filter((r) => !filters.country?.length || filters.country.includes(r.country))
      .filter((r) => !filters.freemail_only || r.email_class === "org_freemail" || r.email_class === "personal_freemail")
      .filter((r) => !filters.icp_type?.length || r.icp_types.some((k) => filters.icp_type!.includes(k)))
      .filter((r) => filters.has_linkedin === undefined || Boolean(r.person_linkedin_url) === filters.has_linkedin)
    if (filters.q) {
      const q = filters.q
      rows = rows.filter((r) => matchesQuery([r.org_name, r.org_name_latn, r.person_name, r.contact_value, r.city, r.website_domain], q))
    }
    const d = dir(sort.dir)
    rows.sort((a, b) => {
      switch (sort.field) {
        case "tier":
          return d * compareTiers(a.tier, b.tier)
        case "score":
          return d * ((a.score ?? 0) - (b.score ?? 0))
        case "confidence":
          return d * ((a.confidence ?? 0) - (b.confidence ?? 0))
        case "org_name":
          return d * (a.org_name_latn ?? a.org_name).localeCompare(b.org_name_latn ?? b.org_name)
        case "country":
          return d * a.country.localeCompare(b.country)
        case "last_event_date":
          return d * (a.last_event_date ?? "").localeCompare(b.last_event_date ?? "")
        default:
          return d * a.created_at.localeCompare(b.created_at)
      }
    })
    return paginate(rows, page)
  }

  async getLead(id: string): Promise<LeadDetail | null> {
    await latency()
    const db = store()
    const l = db.leads.find((x) => x.id === id)
    if (!l) return null
    const row = leadRow(db, l)
    const org = db.orgs.find((o) => o.id === l.org_id)!
    const person = l.person_id ? db.people.find((p) => p.id === l.person_id) ?? null : null
    const co = db.campaignOrgs.find((x) => x.campaign_id === l.campaign_id && x.org_id === l.org_id)
    const verdict = co?.verdict_id ? db.verdicts.find((v) => v.id === co.verdict_id) ?? null : null
    const campaign = db.campaigns.find((c) => c.id === l.campaign_id)!
    return clone({
      lead: row,
      org,
      person,
      contacts: db.contacts.filter((c) => c.org_id === l.org_id && (c.person_id === null || c.person_id === l.person_id)),
      verdict,
      socials: db.socials.filter((s) => s.org_id === l.org_id),
      campaign: summary(db, campaign),
      siblings: db.leads.filter((x) => x.org_id === l.org_id && x.campaign_id === l.campaign_id && x.id !== l.id).map((x) => leadRow(db, x)),
    })
  }

  async updateLeadStatus(id: string, status: LeadStatus): Promise<LeadRow> {
    await latency(2)
    const db = store()
    const l = db.leads.find((x) => x.id === id)
    if (!l) throw new DataSourceError("not_found", "Lead not found")
    l.status = status
    l.updated_at = this.nowIso()
    if (status === "exported" && !l.exported_at) l.exported_at = l.updated_at
    return leadRow(db, l)
  }

  async updateLeadQa(id: string, qa_status: QaStatus, reason?: string): Promise<LeadRow> {
    await latency(2)
    const db = store()
    const l = db.leads.find((x) => x.id === id)
    if (!l) throw new DataSourceError("not_found", "Lead not found")
    l.qa_status = qa_status
    l.qa_reason = reason ?? null
    l.updated_at = this.nowIso()
    return leadRow(db, l)
  }

  async bulkUpdateLeadStatus(ids: string[], status: LeadStatus): Promise<BulkResult> {
    await latency(2)
    const db = store()
    const now = this.nowIso()
    const missing: string[] = []
    let updated = 0
    for (const id of new Set(ids)) {
      const l = db.leads.find((x) => x.id === id)
      if (!l) {
        missing.push(id)
        continue
      }
      l.status = status
      l.updated_at = now
      if (status === "exported" && !l.exported_at) l.exported_at = now
      updated++
    }
    return { updated, missing }
  }

  async bulkUpdateLeadQa(ids: string[], qa_status: QaStatus, reason?: string): Promise<BulkResult> {
    await latency(2)
    const db = store()
    const now = this.nowIso()
    const missing: string[] = []
    let updated = 0
    for (const id of new Set(ids)) {
      const l = db.leads.find((x) => x.id === id)
      if (!l) {
        missing.push(id)
        continue
      }
      l.qa_status = qa_status
      l.qa_reason = reason ?? null
      l.updated_at = now
      updated++
    }
    return { updated, missing }
  }

  /* Manual queue ---------------------------------------------------------------------------- */

  async createManualTasks(tasks: ManualTaskInput[]): Promise<{ created: number; skipped_duplicate: number }> {
    await latency()
    const store = taskStore()
    const now = this.nowIso()
    let created = 0
    let skipped_duplicate = 0
    for (const t of tasks) {
      if (!t.campaign_id && !t.org_id && !t.lead_id) throw new DataSourceError("invalid", "A task needs a campaign, org or lead")
      if (t.lead_id && store.some((x) => x.lead_id === t.lead_id && x.kind === t.kind && (x.status === "open" || x.status === "in_progress"))) {
        skipped_duplicate++
        continue
      }
      store.push({
        id: this.uid(),
        kind: t.kind,
        status: "open",
        campaign_id: t.campaign_id ?? null,
        org_id: t.org_id ?? null,
        lead_id: t.lead_id ?? null,
        person_id: t.person_id ?? null,
        payload: t.payload ?? {},
        script: t.script ?? null,
        outcome: null,
        assigned_to: null,
        done_by: null,
        done_at: null,
        created_at: now,
        updated_at: now,
      })
      created++
    }
    return { created, skipped_duplicate }
  }

  /* Orgs ------------------------------------------------------------------------------------ */

  async listOrgs(filters: OrgFilters = {}, sort: OrgSort = { field: "updated_at", dir: "desc" }, page?: PageRequest): Promise<Paginated<OrgRow>> {
    await latency()
    const db = store()
    const memberIds = filters.campaign_id ? new Set(db.campaignOrgs.filter((co) => co.campaign_id === filters.campaign_id).map((co) => co.org_id)) : null
    let rows = db.orgs
      .filter((o) => !memberIds || memberIds.has(o.id))
      .filter((o) => !filters.country?.length || filters.country.includes(o.country))
      .filter((o) => !filters.icp_type?.length || o.icp_types.some((k) => filters.icp_type!.includes(k)))
      .filter((o) => filters.has_website === undefined || Boolean(o.has_own_domain) === filters.has_website)
      .map((o) => orgRow(db, o.id, filters.campaign_id))
      .filter((r) => !filters.status?.length || (r.campaign_org !== null && filters.status.includes(r.campaign_org.status)))
      .filter((r) => !filters.verdict?.length || (r.campaign_org?.verdict != null && filters.verdict.includes(r.campaign_org.verdict)))
      .filter((r) => !filters.prefilter_band?.length || (r.campaign_org?.prefilter_band != null && filters.prefilter_band.includes(r.campaign_org.prefilter_band)))
      .filter((r) => filters.has_leads === undefined || r.n_leads > 0 === filters.has_leads)
    if (filters.q) {
      const q = filters.q
      rows = rows.filter((r) => matchesQuery([r.name_orig, r.name_latn, r.city, r.website_domain], q))
    }
    const d = dir(sort.dir)
    rows.sort((a, b) => {
      switch (sort.field) {
        case "name":
          return d * (a.name_latn ?? a.name_orig).localeCompare(b.name_latn ?? b.name_orig)
        case "country":
          return d * a.country.localeCompare(b.country)
        case "status":
          return d * (a.campaign_org?.status ?? "").localeCompare(b.campaign_org?.status ?? "")
        case "confidence":
          return d * ((a.campaign_org?.confidence ?? -1) - (b.campaign_org?.confidence ?? -1))
        case "cost_usd":
          return d * ((a.campaign_org?.cost_usd ?? 0) - (b.campaign_org?.cost_usd ?? 0))
        case "p_qual":
          return d * ((a.campaign_org?.p_qual ?? 0) - (b.campaign_org?.p_qual ?? 0))
        default:
          return d * a.updated_at.localeCompare(b.updated_at)
      }
    })
    return paginate(rows, page)
  }

  async getOrg(id: string, opts?: { campaignId?: string }): Promise<OrgDetail | null> {
    await latency()
    const db = store()
    const org = db.orgs.find((o) => o.id === id)
    if (!org) return null
    const memberships = db.campaignOrgs.filter((co) => co.org_id === id).sort((a, b) => b.updated_at.localeCompare(a.updated_at))
    const co = latestMembership(db, id, opts?.campaignId)
    const verdict = co?.verdict_id ? db.verdicts.find((v) => v.id === co.verdict_id) ?? null : null
    const calls = db.calls.filter((x) => x.org_id === id && (!co || x.campaign_id === co.campaign_id))
    const costMap = new Map<string, OrgCost>()
    for (const x of calls) {
      const stage = (x.stage ?? "discovery") as PipelineStage
      const key = `${stage}|${x.provider}`
      const r = costMap.get(key) ?? { stage, provider: x.provider, n_calls: 0, spend_usd: 0 }
      r.n_calls++
      r.spend_usd = round6(r.spend_usd + spendOf(x))
      costMap.set(key, r)
    }
    return clone({
      org,
      identifiers: db.identifiers[id] ?? [],
      memberships,
      campaign_org: co,
      timeline: co ? db.timelines[co.id] ?? [] : [],
      verdict,
      socials: db.socials.filter((s) => s.org_id === id),
      people: db.people.filter((p) => p.org_id === id),
      contacts: db.contacts.filter((c) => c.org_id === id),
      pages: db.pages.filter((p) => p.org_id === id),
      costs: [...costMap.values()].sort((a, b) => PIPELINE_STAGES.indexOf(a.stage) - PIPELINE_STAGES.indexOf(b.stage)),
      leads: db.leads.filter((l) => l.org_id === id).map((l) => leadRow(db, l)),
    })
  }

  async requeueOrg(campaignId: string, orgId: string, fromStage: RerunStage = "qualify"): Promise<PipelineCommand | null> {
    await latency(2)
    const db = store()
    const co = db.campaignOrgs.find((x) => x.campaign_id === campaignId && x.org_id === orgId)
    if (!co) throw new DataSourceError("not_found", "Org is not part of this campaign")
    const now = this.nowIso()
    co.status = REQUEUE_STATUS[fromStage]
    co.attempts += 1
    co.last_error_class = null
    co.updated_at = now
    const stage: PipelineStage = fromStage
    db.timelines[co.id] = [...(db.timelines[co.id] ?? []), { status: co.status, stage, at: now, label: `Re-queued from ${fromStage}`, detail: "Requested by You" }]
    return this.command("org.rerun_stage", campaignId, { orgId, payload: { stage: fromStage }, result: { stage: fromStage, status: co.status } })
  }

  /* Settings -------------------------------------------------------------------------------- */

  async listProviderRoutes(): Promise<ProviderRoute[]> {
    await latency()
    return clone(
      [...store().providerRoutes].sort((a, b) => a.capability.localeCompare(b.capability) || a.purpose.localeCompare(b.purpose) || a.rank - b.rank),
    )
  }

  async updateProviderRoute(id: string, patch: ProviderRoutePatch): Promise<ProviderRoute> {
    await latency(2)
    const r = store().providerRoutes.find((x) => x.id === id)
    if (!r) throw new DataSourceError("not_found", "Provider route not found")
    if (patch.daily_cap_usd !== undefined && patch.daily_cap_usd !== null && patch.daily_cap_usd < 0) {
      throw new DataSourceError("invalid", "Daily cap must be 0 or more")
    }
    if (patch.rank !== undefined && patch.rank < 0) throw new DataSourceError("invalid", "Rank must be 0 or more")
    Object.assign(r, patch, { updated_at: this.nowIso() })
    if (patch.circuit_state === "closed") r.circuit_until = null
    return clone(r)
  }

  async listModelRoutes(): Promise<ModelRoute[]> {
    await latency()
    return clone([...store().modelRoutes].sort((a, b) => a.purpose.localeCompare(b.purpose) || a.rank - b.rank))
  }

  async updateModelRoute(id: string, patch: ModelRoutePatch): Promise<ModelRoute> {
    await latency(2)
    const r = store().modelRoutes.find((x) => x.id === id)
    if (!r) throw new DataSourceError("not_found", "Model route not found")
    if (patch.max_tokens !== undefined && patch.max_tokens !== null && patch.max_tokens <= 0) {
      throw new DataSourceError("invalid", "Max tokens must be greater than 0")
    }
    Object.assign(r, patch, { updated_at: this.nowIso() })
    return clone(r)
  }

  async getAppSettings(): Promise<AppSettings> {
    await latency()
    return clone(store().settings)
  }

  async updateAppSettings(patch: Partial<AppSettings>): Promise<AppSettings> {
    await latency(2)
    const s = store().settings
    if (patch.workspace_name !== undefined && !patch.workspace_name.trim()) throw new DataSourceError("invalid", "Workspace name is required")
    Object.assign(s, patch)
    return clone(s)
  }

  /* Reference data -------------------------------------------------------------------------- */

  async listCountries(): Promise<CountryPack[]> {
    await latency(0.3)
    return clone(COUNTRIES)
  }

  async listIcps(): Promise<IcpDef[]> {
    await latency(0.3)
    return clone(ICPS)
  }

  async listPersonas(country?: CountryCode): Promise<PersonaDef[]> {
    await latency(0.3)
    if (!country) return clone(PERSONAS)
    return PERSONAS.map((p) => ({ ...clone(p), titles: p.titles[country] ? { [country]: [...p.titles[country]!] } : {} }))
  }

  async getUniverseEstimate(country: CountryCode, icps: IcpKey[]): Promise<UniverseEstimate> {
    await latency(2)
    return estimateUniverse(country, icps)
  }

  /* Search ---------------------------------------------------------------------------------- */

  async search(q: string, opts?: { limit?: number; types?: SearchResult["type"][] }): Promise<SearchResult[]> {
    await latency(0.5)
    const db = store()
    const limit = opts?.limit ?? 8
    const types = opts?.types ?? ["campaign", "org", "lead"]
    if (!q.trim()) return []
    const out: SearchResult[] = []
    if (types.includes("campaign")) {
      for (const c of db.campaigns) {
        if (matchesQuery([c.name, c.country], q)) out.push({ type: "campaign", id: c.id, title: c.name, subtitle: c.status.replace("_", " "), country: c.country, href: `/campaigns/${c.id}` })
      }
    }
    if (types.includes("org")) {
      let n = 0
      for (const o of db.orgs) {
        if (n >= limit) break
        if (matchesQuery([o.name_orig, o.name_latn, o.city, o.website_domain], q)) {
          out.push({ type: "org", id: o.id, title: o.name_orig, subtitle: [o.name_latn, o.city].filter(Boolean).join(" · ") || null, country: o.country, href: `/organizations/${o.id}` })
          n++
        }
      }
    }
    if (types.includes("lead")) {
      let n = 0
      for (const l of db.leads) {
        if (n >= limit) break
        const row = leadRow(db, l)
        if (matchesQuery([row.person_name, row.contact_value, row.org_name, row.org_name_latn], q)) {
          out.push({
            type: "lead",
            id: l.id,
            title: row.person_name ?? row.org_name,
            subtitle: `${TIER_META[l.tier].tier} · ${row.person_name ? row.org_name : row.contact_value ?? "org-level"}`,
            country: row.country,
            href: `/leads?lead=${l.id}`,
          })
          n++
        }
      }
    }
    return out.slice(0, limit * types.length)
  }
}
