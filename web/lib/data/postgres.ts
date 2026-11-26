import "server-only"

import { io } from "next/cache"
import type postgres from "postgres"

import { currentActor } from "@/lib/auth"
import { COUNTRIES, getCountry } from "@/lib/countries"
import { DAY_MS, dateRange, etaFrom, funnelStages, round6 } from "@/lib/data/derive"
import { compileSpec, estimateUniverse } from "@/lib/data/mock-spec"
import { getSql, pgErrorCode, type Sql } from "@/lib/data/pg"
import { DataSourceError, type DataSource, type RerunStage } from "@/lib/data/source"
import { DISPLAY_TIME_ZONE, isoDateInDisplayTz } from "@/lib/format"
import { getIcp, ICPS } from "@/lib/seed/icps"
import { lexiconPreview } from "@/lib/seed/lexicon"
import { getPersona, PERSONAS, personaTitles } from "@/lib/seed/personas"
import { ORG_STATUS_META } from "@/lib/status"
import { TIER_META } from "@/lib/tiers"
import { foldForMatch } from "@/lib/translit"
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
  type CampaignStatus,
  type CampaignSummary,
  type CommandKind,
  type CommandStatus,
  type ContactPoint,
  type CountryCode,
  type CountryPack,
  type CrawledPage,
  type Evidence,
  type IcpDef,
  type IcpKey,
  type IcpMappingEntry,
  type LeadDetail,
  type LeadFilters,
  type LeadRow,
  type LeadSort,
  type LeadStatus,
  type ManualTaskInput,
  type ModelRoute,
  type ModelRouteEval,
  type ModelRoutePatch,
  type Org,
  type OrgCost,
  type OrgDetail,
  type OrgFilters,
  type OrgRow,
  type OrgSort,
  type OrgStatus,
  type PageRequest,
  type Paginated,
  type PersonaDef,
  type PersonaKey,
  type PersonaMapEntry,
  type Person,
  type PipelineCommand,
  type PipelineStage,
  type ProviderRoute,
  type ProviderRoutePatch,
  type QaStatus,
  type SearchResult,
  type SocialProfile,
  type SpendByAdapter,
  type SpendByDay,
  type SpendByProvider,
  type SpendByStage,
  type SpendOverview,
  type StageEvent,
  type TierBreakdown,
  type UniverseEstimate,
  type VerdictRecord,
} from "@/lib/types"

/**
 * PostgresDataSource: the console on any PostgreSQL 16+ that has the BizHack schema
 * (db/migrations, applied with `bizhack db migrate`). Reads go through the console views
 * (v_campaign_summary, v_lead_list, v_org_list, v_campaign_funnel, v_campaign_spend) and the base
 * tables; pipeline actions are rows in the `command` outbox that `bizhack worker commands`
 * executes. Every statement is parameterised (postgres.js tagged templates); the only raw SQL
 * pieces are constants from this file (allow-listed sort columns, fold expressions).
 */

/* eslint-disable @typescript-eslint/no-explicit-any -- rows are mapped field by field below */
type Row = Record<string, any>
/* eslint-enable @typescript-eslint/no-explicit-any */
type Frag = postgres.Fragment

const UUID_RE = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i
const isUuid = (v: unknown): v is string => typeof v === "string" && UUID_RE.test(v)

const num = (v: unknown, fallback = 0): number => (typeof v === "number" && Number.isFinite(v) ? v : typeof v === "string" && v.trim() !== "" && Number.isFinite(Number(v)) ? Number(v) : fallback)
const numOrNull = (v: unknown): number | null => (v === null || v === undefined || v === "" ? null : Number.isFinite(Number(v)) ? Number(v) : null)
const str = (v: unknown): string | null => (typeof v === "string" ? v : v === null || v === undefined ? null : String(v))
const strs = (v: unknown): string[] => (Array.isArray(v) ? v.filter((x) => typeof x === "string" || typeof x === "number").map(String) : [])
const obj = (v: unknown): Record<string, unknown> => (v && typeof v === "object" && !Array.isArray(v) ? (v as Record<string, unknown>) : {})

/* -------------------------------------------------------------------------------------------- */
/* Script-insensitive search: the same fold as lib/translit foldForMatch, in SQL                 */
/* -------------------------------------------------------------------------------------------- */

const FOLD_FROM = "àáâãäåāăąçćčďèéêëēėęěìíîïīįĺľłñńňòóôõöøōőŕřśšșşťțţùúûüūůűųýÿźżž"
const FOLD_TO = [...FOLD_FROM].map((c) => ({ ł: "l", ø: "o" })[c] ?? c.normalize("NFD")[0]).join("")

/** SQL fold of a constant expression (lower case, đ → dj, Latin diacritics stripped). */
function foldExpr(expr: string): string {
  return `translate(replace(lower(coalesce(${expr}, '')), 'đ', 'dj'), '${FOLD_FROM}', '${FOLD_TO}')`
}

const escapeLike = (s: string) => s.replace(/[\\%_]/g, (m) => `\\${m}`)

/* -------------------------------------------------------------------------------------------- */
/* Sort allow-lists (column expressions are constants; direction is asc|desc only)              */
/* -------------------------------------------------------------------------------------------- */

const LEAD_SORT: Record<LeadSort["field"], string> = {
  created_at: "created_at",
  tier: "tier",
  score: "score",
  org_name: "coalesce(org_name_latn, org_name)",
  country: "country",
  confidence: "confidence",
  last_event_date: "last_event_date",
}

const ORG_SORT: Record<OrgSort["field"], string> = {
  name: "coalesce(name_latn, name_orig)",
  country: "country",
  updated_at: "updated_at",
  status: "status",
  confidence: "coalesce(confidence, -1)",
  cost_usd: "coalesce(cost_usd, 0)",
  p_qual: "coalesce(p_qual, 0)",
}

/* -------------------------------------------------------------------------------------------- */
/* Campaign state machine (console side; the worker re-checks it)                               */
/* -------------------------------------------------------------------------------------------- */

const STATUS_TRANSITIONS: Record<CampaignStatus, CampaignStatus[]> = {
  draft: ["approved"],
  approved: ["running", "draft", "done"],
  running: ["paused", "done"],
  paused: ["running", "done"],
  budget_blocked: ["running", "done"],
  exhausted: ["running", "done"],
  done: [],
}

const COMMAND_LABEL: Record<CommandKind, string> = {
  "campaign.compile": "Compile",
  "campaign.start": "Start",
  "campaign.pause": "Pause",
  "campaign.resume": "Resume",
  "campaign.release": "Release",
  "campaign.cancel": "Mark as done",
  "org.rerun_stage": "Re-run",
}

const STAGE_TIMELINE: Partial<Record<PipelineStage, { status: OrgStatus; label: string }>> = {
  crawl: { status: "fetched", label: "Website crawled" },
  prefilter: { status: "prefiltered", label: "Prefilter" },
  qualify: { status: "qualifying", label: "LLM qualification" },
  social: { status: "social_pending", label: "Social profiles checked" },
  people: { status: "people_pending", label: "People search" },
  email: { status: "email_pending", label: "Emails checked" },
}

/* -------------------------------------------------------------------------------------------- */
/* Row mappers                                                                                   */
/* -------------------------------------------------------------------------------------------- */

function toCampaign(r: Row): Campaign {
  return {
    id: r.id,
    name: r.name,
    country: r.country,
    icp_keys: strs(r.icp_keys) as IcpKey[],
    condition_text: r.condition_text,
    condition_key: str(r.condition_key),
    personas: (Array.isArray(r.personas) ? r.personas : [])
      .map((p: unknown) => (typeof p === "string" ? p : str(obj(p).key)))
      .filter((p: string | null): p is string => Boolean(p)) as PersonaKey[],
    persona_pack_id: str(r.persona_pack_id),
    lead_target: num(r.lead_target),
    lead_unit: r.lead_unit,
    min_contact_tier: r.min_contact_tier ?? null,
    budget_usd: num(r.budget_usd),
    max_cpl_usd: numOrNull(r.max_cpl_usd),
    daily_org_cap: numOrNull(r.daily_org_cap),
    recency_months: num(r.recency_months, 12),
    linkedin_mode: r.linkedin_mode,
    levers: obj(r.levers),
    max_people_per_org: num(r.max_people_per_org, 2),
    areas: strs(r.areas),
    max_places: numOrNull(r.max_places),
    duplicated_from: str(r.duplicated_from),
    deadline: str(r.deadline),
    status: r.status,
    current_spec_version: numOrNull(r.current_spec_version),
    created_by: str(r.created_by),
    approved_by: str(r.approved_by),
    approved_at: str(r.approved_at),
    created_at: r.created_at,
    updated_at: r.updated_at,
  }
}

function toSummary(r: Row): CampaignSummary {
  return {
    ...toCampaign(r),
    stats: {
      orgs_total: num(r.orgs_total),
      orgs_released: num(r.orgs_released),
      orgs_qualified: num(r.orgs_qualified),
      orgs_rejected: num(r.orgs_rejected),
      orgs_in_flight: num(r.orgs_in_flight),
      leads_total: num(r.leads_total),
      leads_counted: num(r.leads_counted),
      spend_usd: round6(num(r.spend_usd)),
      cost_per_lead_usd: numOrNull(r.cost_per_lead_usd),
      progress: num(r.progress),
      budget_used: num(r.budget_used),
      last_activity_at: str(r.last_activity_at),
      commands_pending: num(r.commands_pending),
      last_command_kind: r.last_command_kind ?? null,
      last_command_status: r.last_command_status ?? null,
    },
  }
}

function toCommand(r: Row): PipelineCommand {
  return {
    id: r.id,
    kind: r.kind,
    campaign_id: r.campaign_id,
    org_id: str(r.org_id),
    payload: obj(r.payload),
    status: r.status,
    attempts: num(r.attempts),
    error: str(r.error),
    result: r.result ? obj(r.result) : null,
    created_by: str(r.created_by),
    created_at: r.created_at,
    started_at: str(r.started_at),
    finished_at: str(r.finished_at),
  }
}

function toLeadRow(r: Row): LeadRow {
  return {
    lead_id: r.lead_id,
    campaign_id: r.campaign_id,
    campaign_name: r.campaign_name ?? "",
    org_id: r.org_id,
    person_id: str(r.person_id),
    tier: r.tier,
    persona_key: r.persona_key ?? null,
    score: numOrNull(r.score),
    counted: Boolean(r.counted),
    qa_status: r.qa_status,
    lead_status: r.lead_status,
    exported_at: str(r.exported_at),
    created_at: r.created_at,
    org_name: r.org_name,
    org_name_latn: str(r.org_name_latn),
    country: r.country,
    icp_class: r.icp_class ?? null,
    municipality: str(r.municipality),
    city: str(r.city),
    website_url: str(r.website_url),
    website_domain: str(r.website_domain),
    person_name: str(r.person_name),
    person_role_raw: str(r.person_role_raw),
    person_role: str(r.person_role),
    person_role_tier: r.person_role_tier ?? null,
    person_linkedin_url: str(r.person_linkedin_url),
    person_source_url: str(r.person_source_url),
    person_last_confirmed: str(r.person_last_confirmed),
    contact_channel: r.contact_channel ?? null,
    contact_value: str(r.contact_value),
    email_class: r.email_class ?? null,
    contact_verify_status: r.contact_verify_status ?? null,
    contact_provenance: r.contact_provenance ?? null,
    contact_source_url: str(r.contact_source_url),
    verdict_id: str(r.verdict_id),
    verdict: r.verdict ?? null,
    evidence_tier: r.evidence_tier ?? null,
    confidence: numOrNull(r.confidence),
    last_event_date: str(r.last_event_date),
    evidence_quote: str(r.evidence_quote),
    evidence_quote_en: str(r.evidence_quote_en),
    evidence_url: str(r.evidence_url),
    evidence_date: str(r.evidence_date),
    evidence_verified: r.evidence_verified ?? null,
    evidence_count: num(r.evidence_count),
    phone: str(r.phone),
    icp_types: strs(r.icp_types) as IcpKey[],
  }
}

function toMembership(r: Row): CampaignOrg | null {
  if (!r.campaign_org_id) return null
  return {
    id: r.campaign_org_id,
    campaign_id: r.campaign_id,
    campaign_name: r.campaign_name ?? "",
    org_id: r.org_id,
    status: r.status,
    p_qual: numOrNull(r.p_qual),
    p_contact: numOrNull(r.p_contact),
    est_cost_usd: numOrNull(r.est_cost_usd),
    priority: num(r.priority),
    wave_no: numOrNull(r.wave_no),
    prefilter_band: r.prefilter_band ?? null,
    verdict_id: str(r.verdict_id),
    verdict: r.verdict ?? null,
    confidence: numOrNull(r.confidence),
    cost_usd: num(r.cost_usd),
    attempts: num(r.attempts),
    last_error_class: str(r.last_error_class),
    released_at: str(r.released_at),
    created_at: r.membership_created_at,
    updated_at: r.membership_updated_at,
  }
}

function toOrgRow(r: Row): OrgRow {
  return {
    id: r.org_id,
    name_orig: r.name_orig,
    name_latn: str(r.name_latn),
    script: r.script ?? null,
    country: r.country,
    icp_class: r.icp_class ?? null,
    icp_types: strs(r.icp_types) as IcpKey[],
    city: str(r.city),
    municipality: str(r.municipality),
    website_url: str(r.website_url),
    website_domain: str(r.website_domain),
    has_own_domain: r.has_own_domain ?? null,
    lifecycle: r.lifecycle,
    campaign_org: toMembership(r),
    n_campaigns: num(r.n_campaigns),
    n_leads: num(r.n_leads),
    best_tier: r.best_tier ?? null,
    socials: (Array.isArray(r.socials) ? r.socials : []).map((s: Row) => ({ platform: s.platform, handle: s.handle, url: str(s.url) })),
    identifiers: (Array.isArray(r.identifiers) ? r.identifiers : []).map((i: Row) => ({ scheme: String(i.scheme), value: String(i.value) })),
    evidence_count: num(r.evidence_count),
    updated_at: r.updated_at,
  }
}

function toOrg(r: Row): Org {
  return {
    id: r.id,
    country: r.country,
    org_kind: r.org_kind,
    parent_org_id: str(r.parent_org_id),
    icp_class: r.icp_class ?? null,
    icp_types: strs(r.icp_types) as IcpKey[],
    name_orig: r.name_orig,
    script: r.script ?? null,
    name_latn: str(r.name_latn),
    legal_form: str(r.legal_form),
    nace: strs(r.nace),
    municipality: str(r.municipality),
    city: str(r.city),
    address: str(r.address),
    lat: numOrNull(r.lat),
    lng: numOrNull(r.lng),
    website_url: str(r.website_url),
    website_domain: str(r.website_domain),
    has_own_domain: r.has_own_domain ?? null,
    phones_e164: strs(r.phones_e164),
    status: r.status,
    first_seen: r.first_seen,
    refreshed_at: str(r.refreshed_at),
    created_at: r.created_at,
    updated_at: r.updated_at,
  }
}

function toProviderRoute(r: Row): ProviderRoute {
  return {
    id: r.id,
    capability: r.capability,
    purpose: r.purpose,
    country: r.country ?? null,
    rank: num(r.rank),
    provider: r.provider,
    adapter: r.adapter,
    params: obj(r.params),
    enabled: Boolean(r.enabled),
    circuit_state: r.circuit_state,
    circuit_until: str(r.circuit_until),
    daily_cap_usd: numOrNull(r.daily_cap_usd),
    residency: r.residency ?? null,
    pii_allowed: Boolean(r.pii_allowed),
    tos_class: r.tos_class ?? null,
    note: str(r.note),
    created_at: r.created_at,
    updated_at: r.updated_at,
  }
}

function toModelRoute(r: Row): ModelRoute {
  let last_eval: ModelRouteEval | null = null
  if (r.eval_id) {
    const m = obj(r.eval_metrics)
    const score = numOrNull(m.score ?? m.f1 ?? m.verdict_f1 ?? m.accuracy)
    last_eval = {
      run_id: r.eval_id,
      score: score ?? 0,
      metric: str(m.metric) ?? (m.verdict_f1 !== undefined || m.f1 !== undefined ? "verdict F1" : "score"),
      passed: r.eval_passed ?? null,
      n_items: num(m.n_items ?? m.n),
      cost_usd: num(r.eval_cost_usd),
      finished_at: str(r.eval_finished_at) ?? r.eval_started_at,
    }
  }
  return {
    id: r.id,
    purpose: r.purpose,
    rank: num(r.rank),
    endpoint: r.endpoint,
    model_id: r.model_id,
    provider_params: obj(r.provider_params),
    reasoning: r.reasoning,
    max_tokens: numOrNull(r.max_tokens),
    price_in_per_mtok: numOrNull(r.price_in_per_mtok),
    price_out_per_mtok: numOrNull(r.price_out_per_mtok),
    prompt_version: str(r.prompt_version),
    eval_run_id: str(r.eval_run_id),
    last_eval,
    enabled: Boolean(r.enabled),
    note: str(r.note),
    created_at: r.created_at,
    updated_at: r.updated_at,
  }
}

function toSettings(r: Row): AppSettings {
  return {
    workspace_name: r.workspace_name,
    default_country: r.default_country,
    default_recency_months: num(r.default_recency_months, 12),
    default_linkedin_mode: r.default_linkedin_mode,
    monthly_budget_usd: num(r.monthly_budget_usd),
    default_campaign_budget_usd: num(r.default_campaign_budget_usd),
    budget_alert_threshold: num(r.budget_alert_threshold, 0.8),
    qa_sample_rate: num(r.qa_sample_rate),
    qa_min_precision: num(r.qa_min_precision),
  }
}

const range = (v: unknown, fallback: { low: number; high: number }): { low: number; high: number } => {
  const o = obj(v)
  return o.low === undefined && o.high === undefined ? fallback : { low: num(o.low), high: num(o.high) }
}

/**
 * campaign_spec row → CampaignSpec. Specs come from two compilers (the console's preview and the
 * pipeline's bizhack.compile) and older demo rows are sparse, so every block falls back to the
 * seed data for the campaign's country, ICPs and personas.
 */
function toSpec(r: Row, c: Pick<Campaign, "country" | "icp_keys" | "personas" | "condition_text" | "recency_months" | "lead_target">): CampaignSpec {
  const lex = obj(r.lexicon)
  const terms = obj(lex.terms)
  const seed = lexiconPreview(c.country)
  const hasTerms = ["aud", "act", "strong", "neg"].some((k) => strs(terms[k]).length > 0)
  const lexicon = {
    key: str(lex.key) ?? str(lex.condition_key) ?? c.country,
    version: num(lex.version, 1),
    description: str(lex.description) ?? "",
    window_tokens: num(lex.window_tokens, 25),
    groups: strs(lex.groups).length ? strs(lex.groups) : seed.groups,
    terms: hasTerms ? { aud: strs(terms.aud), act: strs(terms.act), strong: strs(terms.strong), neg: strs(terms.neg) } : seed.terms,
    term_count: num(lex.term_count, seed.term_count),
  }
  const rub = obj(r.rubric)
  const rubric = {
    condition_text: str(rub.condition_text) ?? c.condition_text,
    recency_months: num(rub.recency_months, c.recency_months),
    yes_requires: strs(rub.yes_requires),
    no_requires: strs(rub.no_requires),
    uncertain_when: strs(rub.uncertain_when),
    examples: (Array.isArray(rub.examples) ? rub.examples : [])
      .map((e: unknown) => obj(e))
      .filter((e: Record<string, unknown>) => typeof e.text === "string")
      .map((e: Record<string, unknown>) => ({ label: (str(e.label) ?? "uncertain") as "yes", text: String(e.text), text_en: str(e.text_en) ?? "" })),
  }
  const icpMap: Partial<Record<IcpKey, IcpMappingEntry>> = {}
  const rawIcp = obj(r.icp_mapping)
  for (const key of new Set([...c.icp_keys, ...(Object.keys(rawIcp) as IcpKey[])])) {
    const m = obj(rawIcp[key])
    let def: IcpDef | null = null
    try {
      def = getIcp(key)
    } catch {
      def = null
    }
    icpMap[key] = {
      label: str(m.label) ?? def?.label ?? key,
      nace: strs(m.nace).length ? strs(m.nace) : (def?.nace ?? []),
      osm_tags: strs(m.osm_tags).length ? strs(m.osm_tags) : (def?.osm_tags ?? []),
      dataforseo_categories: strs(m.dataforseo_categories).length ? strs(m.dataforseo_categories) : (def?.dataforseo_categories ?? []),
      overture_categories: strs(m.overture_categories).length ? strs(m.overture_categories) : (def?.overture_categories ?? []),
      name_terms: strs(m.maps_terms).length ? strs(m.maps_terms) : strs(m.name_terms).length ? strs(m.name_terms) : (def?.name_terms ?? []),
      registry_selectors: strs(m.registry_selectors),
    }
  }
  const personaMap: Partial<Record<PersonaKey, PersonaMapEntry>> = {}
  const rawPersonas = obj(r.persona_map)
  for (const key of new Set([...c.personas, ...(Object.keys(rawPersonas) as PersonaKey[])])) {
    const p = obj(rawPersonas[key])
    let def: PersonaDef | null = null
    try {
      def = getPersona(key)
    } catch {
      def = null
    }
    personaMap[key] = {
      label: str(p.label) ?? def?.label ?? key,
      tier: (str(p.tier) ?? def?.tiers[c.country] ?? def?.tier ?? "T2") as PersonaMapEntry["tier"],
      titles: strs(p.titles).length ? strs(p.titles) : personaTitles(key, c.country),
    }
  }
  const f = obj(r.feasibility)
  const universe = num(f.universe_size ?? f.universe)
  const maxLeads = f.est_max_leads !== undefined ? range(f.est_max_leads, { low: 0, high: 0 }) : { low: num(f.max_feasible_leads), high: num(f.max_feasible_leads) }
  const prior = obj(r.prior_weights)
  return {
    id: r.id,
    campaign_id: r.campaign_id,
    version: num(r.version, 1),
    icp_mapping: icpMap,
    lexicon,
    rubric,
    persona_map: personaMap,
    prior_weights: Object.fromEntries(Object.entries(prior).filter(([, v]) => typeof v === "number")) as Record<string, number>,
    signal_queries: strs(r.signal_queries),
    feasibility: {
      universe_size: universe,
      by_icp: (Array.isArray(f.by_icp) ? f.by_icp : []).map((x: unknown) => ({ icp_key: str(obj(x).icp_key) as IcpKey, count: num(obj(x).count) })),
      with_website_share: num(f.with_website_share),
      est_qualified_rate: range(f.est_qualified_rate, { low: 0, high: 0 }),
      est_max_leads: maxLeads,
      est_cost_usd: range(f.est_cost_usd, { low: 0, high: 0 }),
      est_cost_per_lead_usd: range(f.est_cost_per_lead_usd, { low: 0, high: 0 }),
      lead_target_feasible: typeof f.lead_target_feasible === "boolean" ? f.lead_target_feasible : maxLeads.high === 0 || maxLeads.high >= c.lead_target,
      warnings: strs(f.warnings),
      expansions: strs(f.expansions),
    },
    compiled_by: str(r.compiled_by),
    created_at: r.created_at,
    approved_at: str(r.approved_at),
    approved_by: str(r.approved_by),
  }
}

function validateInput(input: CampaignInput) {
  if (!input.name?.trim()) throw new DataSourceError("invalid", "Campaign name is required")
  if (!COUNTRIES.some((c) => c.code === input.country)) throw new DataSourceError("invalid", `Unknown country ${input.country}`)
  if (!input.icp_keys?.length) throw new DataSourceError("invalid", "Pick at least one organisation type")
  if (!input.condition_text?.trim()) throw new DataSourceError("invalid", "Qualification condition is required")
  if (!(input.lead_target > 0)) throw new DataSourceError("invalid", "Lead target must be greater than 0")
  if (!(input.budget_usd >= 0)) throw new DataSourceError("invalid", "Budget must be 0 or more")
  if (!(input.recency_months >= 1 && input.recency_months <= 60)) throw new DataSourceError("invalid", "Recency window must be 1–60 months")
  if (input.max_places !== undefined && input.max_places !== null && !(input.max_places >= 1)) throw new DataSourceError("invalid", "Max places must be at least 1")
}

function paged<T>(items: T[], total: number, page: number, page_size: number): Paginated<T> {
  return { items, total, page, page_size, page_count: Math.max(1, Math.ceil(total / page_size)) }
}

function clampPage(total: number, req?: PageRequest): { page: number; page_size: number; offset: number } {
  const page_size = Math.max(1, Math.min(20_000, req?.page_size ?? 50))
  const page_count = Math.max(1, Math.ceil(total / page_size))
  const page = Math.min(Math.max(1, req?.page ?? 1), page_count)
  return { page, page_size, offset: (page - 1) * page_size }
}

/* -------------------------------------------------------------------------------------------- */
/* PostgresDataSource                                                                            */
/* -------------------------------------------------------------------------------------------- */

export class PostgresDataSource implements DataSource {
  readonly kind = "postgres" as const

  private get sql(): Sql {
    return getSql()
  }

  /** Keeps reads out of prerendered shells (Cache Components) and maps driver errors. */
  private async read<T>(fn: (sql: Sql) => Promise<T>): Promise<T> {
    await io()
    try {
      return await fn(this.sql)
    } catch (err) {
      throw this.mapError(err)
    }
  }

  private async write<T>(fn: (sql: Sql) => Promise<T>): Promise<T> {
    try {
      return await fn(this.sql)
    } catch (err) {
      throw this.mapError(err)
    }
  }

  private mapError(err: unknown): unknown {
    if (err instanceof DataSourceError) return err
    const code = pgErrorCode(err)
    if (code === "23505") return new DataSourceError("conflict", "That change conflicts with an existing row")
    if (code === "23514" || code === "22P02" || code === "23502" || code === "22003") return new DataSourceError("invalid", "The database rejected that value")
    if (code === "23503") return new DataSourceError("conflict", "A referenced row no longer exists")
    if (code === "42P01" || code === "42703") {
      return new DataSourceError("upstream", "The database schema is out of date: run `uv run bizhack db migrate` in pipeline/")
    }
    if (code === "ECONNREFUSED" || code === "ENOTFOUND" || code === "CONNECT_TIMEOUT" || code === "CONNECTION_CLOSED" || code === "28P01" || code === "3D000") {
      console.error("[postgres]", code, (err as Error).message)
      return new DataSourceError("upstream", "Can't reach the database. Check DATABASE_URL and that Postgres is running.")
    }
    return err
  }

  private and(conds: Frag[]): Frag {
    const sql = this.sql
    return conds.reduce((acc, c) => sql`${acc} and ${c}`, sql`true`)
  }

  /** Every word of the folded query must appear in the folded haystack (constant column list). */
  private matchWords(columns: string[], q: string | undefined): Frag[] {
    const words = foldForMatch(q ?? "").split(" ").filter(Boolean).slice(0, 8)
    if (!words.length) return []
    const hay = this.sql.unsafe(foldExpr(`concat_ws(' ', ${columns.join(", ")})`))
    return words.map((w) => this.sql`${hay} like ${`%${escapeLike(w)}%`}`)
  }

  private async insertCommand(
    sql: Sql,
    kind: CommandKind,
    campaignId: string,
    opts: { orgId?: string | null; payload?: Record<string, unknown>; dedupe?: boolean } = {},
  ): Promise<PipelineCommand> {
    const actor = await currentActor()
    if (opts.dedupe !== false) {
      // Idempotent clicks: an identical request that is still pending is returned instead of queued twice.
      const [existing] = await sql<Row[]>`
        select * from command
        where campaign_id = ${campaignId} and kind = ${kind} and status = 'pending'
          and org_id is not distinct from ${opts.orgId ?? null}::uuid
          and payload = ${sql.json((opts.payload ?? {}) as postgres.JSONValue)}::jsonb
        order by created_at desc limit 1`
      if (existing) return toCommand(existing)
    }
    const [row] = await sql<Row[]>`
      insert into command (kind, campaign_id, org_id, payload, created_by)
      values (${kind}, ${campaignId}, ${opts.orgId ?? null}, ${sql.json((opts.payload ?? {}) as postgres.JSONValue)}, ${actor})
      returning *`
    return toCommand(row)
  }

  private async campaignRow(sql: Sql, id: string): Promise<Campaign | null> {
    if (!isUuid(id)) return null
    const [row] = await sql<Row[]>`select * from campaign where id = ${id}`
    return row ? toCampaign(row) : null
  }

  /* Campaigns -------------------------------------------------------------------------------- */

  async listCampaigns(filters?: { status?: CampaignStatus[]; country?: CountryCode[]; q?: string }): Promise<CampaignSummary[]> {
    return this.read(async (sql) => {
      const conds: Frag[] = []
      if (filters?.status?.length) conds.push(sql`status = any(${filters.status}::text[])`)
      if (filters?.country?.length) conds.push(sql`country = any(${filters.country}::text[])`)
      conds.push(...this.matchWords(["name", "condition_text", "country"], filters?.q))
      const rows = await sql<Row[]>`
        select * from v_campaign_summary where ${this.and(conds)}
        order by coalesce(last_activity_at, updated_at) desc, id`
      return rows.map(toSummary)
    })
  }

  async getCampaign(id: string): Promise<CampaignSummary | null> {
    if (!isUuid(id)) return null
    return this.read(async (sql) => {
      const [row] = await sql<Row[]>`select * from v_campaign_summary where id = ${id}`
      return row ? toSummary(row) : null
    })
  }

  async createCampaign(input: CampaignInput): Promise<CampaignChange> {
    validateInput(input)
    const preview = compileSpec(input)
    const areas = [...new Set((input.areas ?? []).map((a) => a.trim()).filter(Boolean))]
    const duplicatedFrom = isUuid(input.duplicated_from) ? input.duplicated_from : null
    return this.write(async (sql) => {
      const { campaign, command } = await sql.begin(async (tx) => {
        const t = tx as unknown as Sql
        const [row] = await t<Row[]>`
          insert into campaign (
            name, country, icp_keys, condition_text, condition_key, personas, lead_target, lead_unit,
            min_contact_tier, budget_usd, max_cpl_usd, recency_months, linkedin_mode, levers,
            max_people_per_org, areas, max_places, duplicated_from, deadline, status, current_spec_version
          ) values (
            ${input.name.trim()}, ${input.country}, ${input.icp_keys}::text[],
            ${input.condition_text.trim()},
            (select condition_key from condition where condition_key = 'kids_family_events'),
            ${t.json(input.personas)}, ${input.lead_target}, ${input.lead_unit ?? "org"},
            ${input.min_contact_tier ?? null}, ${input.budget_usd}, ${input.max_cpl_usd ?? null},
            ${input.recency_months}, ${input.linkedin_mode}, ${t.json(input.levers as postgres.JSONValue)},
            ${input.max_people_per_org ?? 2}, ${areas}::text[], ${input.max_places ?? null},
            (select id from campaign where id = ${duplicatedFrom}::uuid), ${input.deadline ?? null}::date,
            'draft', 1
          ) returning *`
        const { est_compile_cost_usd: _ignored, ...spec } = preview
        void _ignored
        await t`
          insert into campaign_spec (campaign_id, version, icp_mapping, lexicon, rubric, persona_map, prior_weights, signal_queries, feasibility, compiled_by)
          values (
            ${row.id}, 1, ${t.json(spec.icp_mapping as postgres.JSONValue)}, ${t.json(spec.lexicon as unknown as postgres.JSONValue)},
            ${t.json(spec.rubric as unknown as postgres.JSONValue)}, ${t.json(spec.persona_map as postgres.JSONValue)},
            ${t.json(spec.prior_weights)}, ${t.json(spec.signal_queries)},
            ${t.json({ ...spec.feasibility, discovery: { areas, max_places: input.max_places ?? null } } as unknown as postgres.JSONValue)},
            ${"console preview (templates)"}
          )`
        // The pipeline's S0 compile (bizhack.compile) writes the authoritative spec v2 with the discovery plan.
        const command = await this.insertCommand(t, "campaign.compile", row.id, { dedupe: false })
        return { campaign: toCampaign(row), command }
      })
      return { ...campaign, command }
    })
  }

  async updateCampaignStatus(id: string, status: CampaignStatus): Promise<CampaignChange> {
    return this.write(async (sql) => {
      const c = await this.campaignRow(sql, id)
      if (!c) throw new DataSourceError("not_found", "Campaign not found")
      if (c.status === status) return { ...c, command: null }
      if (!STATUS_TRANSITIONS[c.status].includes(status)) {
        throw new DataSourceError("conflict", `Can't change a ${c.status.replace("_", " ")} campaign to ${status.replace("_", " ")}`)
      }
      // Console-only transitions: approval and back to draft.
      if (status === "approved" || status === "draft") {
        const [row] = await sql.begin(async (tx) => {
          const t = tx as unknown as Sql
          const rows = await t<Row[]>`
            update campaign
            set status = ${status}, approved_at = ${status === "approved" ? sql`now()` : sql`null`}
            where id = ${id} and status = ${c.status}
            returning *`
          if (rows.length && status === "approved") {
            await t`
              update campaign_spec set approved_at = now()
              where campaign_id = ${id} and version = coalesce(${c.current_spec_version}::int, (select max(version) from campaign_spec where campaign_id = ${id}))`
          }
          return rows
        })
        if (!row) throw new DataSourceError("conflict", "The campaign changed in the meantime. Reload and try again.")
        return { ...toCampaign(row), command: null }
      }
      // Pipeline transitions: queue a command; the worker changes the status.
      if (status === "running" && (c.status === "paused" || c.status === "budget_blocked")) {
        const [spend] = await sql<Row[]>`select coalesce(sum(coalesce(actual_usd, est_usd)), 0) as s from provider_call where campaign_id = ${id}`
        if (num(spend?.s) >= c.budget_usd) throw new DataSourceError("conflict", "Raise the budget above current spend before resuming")
      }
      const kind: CommandKind =
        status === "running" ? (c.status === "approved" || c.status === "exhausted" ? "campaign.start" : "campaign.resume") : status === "paused" ? "campaign.pause" : "campaign.cancel"
      const command = await this.insertCommand(sql, kind, id)
      return { ...c, command }
    })
  }

  async updateCampaignLimits(id: string, patch: { budget_usd?: number; lead_target?: number; max_cpl_usd?: number | null }): Promise<Campaign> {
    if (patch.budget_usd !== undefined && !(patch.budget_usd >= 0)) throw new DataSourceError("invalid", "Budget must be 0 or more")
    if (patch.lead_target !== undefined && !(patch.lead_target > 0)) throw new DataSourceError("invalid", "Lead target must be greater than 0")
    return this.write(async (sql) => {
      if (!isUuid(id)) throw new DataSourceError("not_found", "Campaign not found")
      const [row] = await sql<Row[]>`
        update campaign set
          budget_usd = coalesce(${patch.budget_usd ?? null}::numeric, budget_usd),
          lead_target = coalesce(${patch.lead_target ?? null}::int, lead_target),
          max_cpl_usd = ${patch.max_cpl_usd !== undefined ? sql`${patch.max_cpl_usd}::numeric` : sql`max_cpl_usd`}
        where id = ${id}
        returning *`
      if (!row) throw new DataSourceError("not_found", "Campaign not found")
      return toCampaign(row)
    })
  }

  async compileSpecPreview(input: CampaignInput): Promise<CampaignSpecPreview> {
    validateInput(input)
    return compileSpec(input)
  }

  async getCampaignSpec(campaignId: string, version?: number): Promise<CampaignSpec | null> {
    if (!isUuid(campaignId)) return null
    return this.read(async (sql) => {
      const c = await this.campaignRow(sql, campaignId)
      if (!c) return null
      const [row] =
        version !== undefined
          ? await sql<Row[]>`select * from campaign_spec where campaign_id = ${campaignId} and version = ${version}`
          : await sql<Row[]>`select * from campaign_spec where campaign_id = ${campaignId} order by version desc limit 1`
      return row ? toSpec(row, c) : null
    })
  }

  async listCampaignActivity(campaignId: string, opts?: { limit?: number }): Promise<ActivityEvent[]> {
    if (!isUuid(campaignId)) return []
    return this.read(async (sql) => {
      const [summary] = await sql<Row[]>`select * from v_campaign_summary where id = ${campaignId}`
      if (!summary) return []
      const c = toSummary(summary)
      const [specs, commands, leadDays, errorDays, settings] = await Promise.all([
        sql<Row[]>`select version, compiled_by, created_at, approved_at from campaign_spec where campaign_id = ${campaignId} order by version`,
        sql<Row[]>`select * from command where campaign_id = ${campaignId} order by created_at desc limit 200`,
        sql<Row[]>`
          select (created_at at time zone ${DISPLAY_TIME_ZONE})::date::text as day, max(created_at) as at, count(*)::int as n,
                 count(*) filter (where tier in ('A1', 'A2'))::int as n_a, count(*) filter (where tier in ('B1', 'B2'))::int as n_b
          from lead where campaign_id = ${campaignId} and status <> 'suppressed'
          group by 1 order by 1 desc limit 60`,
        sql<Row[]>`
          select (ts at time zone ${DISPLAY_TIME_ZONE})::date::text as day, max(ts) as at, count(*)::int as n,
                 string_agg(distinct adapter, ', ') as adapters
          from provider_call where campaign_id = ${campaignId} and status = 'error'
          group by 1 having count(*) >= 3 order by 1 desc limit 30`,
        sql<Row[]>`select budget_alert_threshold from app_settings where id`,
      ])
      const events: ActivityEvent[] = []
      const push = (e: Omit<ActivityEvent, "id" | "campaign_id">, key: string) => events.push({ id: `${campaignId}:${key}`, campaign_id: campaignId, ...e })
      push({ at: c.created_at, kind: "created", title: "Campaign created", detail: `${getCountry(c.country).name} · ${c.icp_keys.map((k) => ICPS.find((i) => i.key === k)?.short_label ?? k).join(", ")}${c.areas.length ? ` · ${c.areas.join(", ")}` : ""}`, actor: c.created_by ?? undefined }, "created")
      for (const s of specs) {
        push({ at: s.created_at, kind: "spec_compiled", title: `Spec v${s.version} compiled`, detail: str(s.compiled_by) ?? undefined }, `spec:${s.version}`)
        if (s.approved_at) push({ at: s.approved_at, kind: "approved", title: "Spec approved", detail: `Spec v${s.version} approved for discovery` }, `approved:${s.version}`)
      }
      if (c.approved_at && !specs.some((s) => s.approved_at)) push({ at: c.approved_at, kind: "approved", title: "Spec approved" }, "approved")
      for (const cmd of commands.map(toCommand)) {
        const label = COMMAND_LABEL[cmd.kind]
        const at = cmd.finished_at ?? cmd.started_at ?? cmd.created_at
        const actor = cmd.created_by ?? undefined
        if (cmd.status === "failed") {
          push({ at, kind: "error_spike", title: `${label} failed`, detail: cmd.error ?? undefined, actor }, `cmd:${cmd.id}`)
          continue
        }
        const pending = cmd.status === "pending" || cmd.status === "running"
        const suffix = cmd.status === "pending" ? " queued" : cmd.status === "running" ? " running" : ""
        const note = str(cmd.result?.note)
        switch (cmd.kind) {
          case "campaign.start":
            push({ at, kind: "started", title: pending ? `Start${suffix}` : "Campaign started", detail: note ?? undefined, actor }, `cmd:${cmd.id}`)
            break
          case "campaign.resume":
            push({ at, kind: "resumed", title: pending ? `Resume${suffix}` : "Campaign resumed", detail: note ?? undefined, actor }, `cmd:${cmd.id}`)
            break
          case "campaign.pause":
            push({ at, kind: "paused", title: pending ? `Pause${suffix}` : "Campaign paused", actor }, `cmd:${cmd.id}`)
            break
          case "campaign.cancel":
            push({ at, kind: "completed", title: pending ? `Mark as done${suffix}` : "Campaign marked done", actor }, `cmd:${cmd.id}`)
            break
          case "campaign.release": {
            const n = num(cmd.payload.n)
            const released = numOrNull(cmd.result?.released)
            push(
              { at, kind: "wave_released", title: pending ? `Release of ${n} orgs${suffix}` : `${released ?? n} orgs released`, detail: note ?? (pending ? undefined : `Requested ${n}`), actor },
              `cmd:${cmd.id}`,
            )
            break
          }
          case "campaign.compile":
            if (pending || note) push({ at, kind: "spec_compiled", title: pending ? `Pipeline compile${suffix}` : "Pipeline compile", detail: note ?? undefined, actor }, `cmd:${cmd.id}`)
            break
          case "org.rerun_stage":
            break
        }
      }
      for (const d of leadDays) {
        push({ at: d.at, kind: "leads_ready", title: `${d.n} new ${d.n === 1 ? "lead" : "leads"}`, detail: `${d.n_a} A-tier · ${d.n_b} B-tier` }, `leads:${d.day}`)
      }
      for (const d of errorDays) push({ at: d.at, kind: "error_spike", title: `${d.n} provider errors`, detail: str(d.adapters) ?? undefined }, `errors:${d.day}`)
      const threshold = num(settings[0]?.budget_alert_threshold, 0.8)
      if (c.status === "budget_blocked") push({ at: c.stats.last_activity_at ?? c.updated_at, kind: "budget_blocked", title: "Budget reached", detail: `Spent ${c.stats.spend_usd.toFixed(2)} of ${c.budget_usd.toFixed(2)} USD` }, "budget_blocked")
      else if (c.budget_usd > 0 && c.stats.budget_used >= threshold && summary.last_call_at) {
        push({ at: summary.last_call_at, kind: "budget_alert", title: `${Math.round(c.stats.budget_used * 100)}% of budget used`, detail: `Spent ${c.stats.spend_usd.toFixed(2)} of ${c.budget_usd.toFixed(2)} USD` }, "budget_alert")
      }
      return events.sort((a, b) => b.at.localeCompare(a.at)).slice(0, opts?.limit ?? 200)
    })
  }

  async releaseBatch(campaignId: string, n: number): Promise<{ released: number; command: PipelineCommand | null }> {
    if (!(n > 0)) throw new DataSourceError("invalid", "Release at least 1 org")
    return this.write(async (sql) => {
      const c = await this.campaignRow(sql, campaignId)
      if (!c) throw new DataSourceError("not_found", "Campaign not found")
      if (!["running", "approved", "paused"].includes(c.status)) {
        throw new DataSourceError("conflict", "Orgs can only be released for approved, running or paused campaigns")
      }
      const command = await this.insertCommand(sql, "campaign.release", campaignId, { payload: { n: Math.floor(n) }, dedupe: false })
      return { released: 0, command }
    })
  }

  /* Commands -------------------------------------------------------------------------------- */

  async getCommand(id: string): Promise<PipelineCommand | null> {
    if (!isUuid(id)) return null
    return this.read(async (sql) => {
      const [row] = await sql<Row[]>`select * from command where id = ${id}`
      return row ? toCommand(row) : null
    })
  }

  async listCommands(campaignId: string, opts?: { limit?: number; status?: CommandStatus[] }): Promise<PipelineCommand[]> {
    if (!isUuid(campaignId)) return []
    return this.read(async (sql) => {
      const rows = await sql<Row[]>`
        select * from command
        where campaign_id = ${campaignId} ${opts?.status?.length ? sql`and status = any(${opts.status}::text[])` : sql``}
        order by created_at desc, id
        limit ${Math.max(1, Math.min(500, opts?.limit ?? 50))}`
      return rows.map(toCommand)
    })
  }

  /* Funnel, spend, tiers ---------------------------------------------------------------------- */

  async getCampaignFunnel(campaignId: string): Promise<CampaignFunnel | null> {
    if (!isUuid(campaignId)) return null
    return this.read(async (sql) => {
      const [summary] = await sql<Row[]>`select * from v_campaign_summary where id = ${campaignId}`
      if (!summary) return null
      const c = toSummary(summary)
      const rows = await sql<Row[]>`select * from v_campaign_funnel where campaign_id = ${campaignId}`
      const by_status = rows.map((r) => ({
        campaign_id: campaignId,
        status: r.status as OrgStatus,
        n_orgs: num(r.n_orgs),
        cost_usd: round6(num(r.cost_usd)),
        last_change_at: str(r.last_change_at),
      }))
      const counts: Partial<Record<OrgStatus, number>> = {}
      for (const r of by_status) counts[r.status] = r.n_orgs
      // The pipeline's 'parked' is an end state after crawl + prefilter (no_signal), not "held back"
      // as in the mock, and "people found" means a named person exists: count stages from row facts.
      const [f] = await sql<Row[]>`
        select
          count(*)::int as universe,
          count(*) filter (where co.status <> 'candidate' or co.released_at is not null)::int as released,
          count(*) filter (where exists (select 1 from page p where p.org_id = co.org_id)
            or exists (select 1 from social_profile sp join social_post s on s.profile_id = sp.id where sp.org_id = co.org_id))::int as fetched,
          count(*) filter (where co.prefilter_band in ('strong', 'weak'))::int as prefiltered,
          count(*) filter (where co.status in ('qualified', 'people_pending', 'email_pending', 'lead_ready', 'no_contact'))::int as qualified,
          count(*) filter (where co.status in ('qualified', 'people_pending', 'email_pending', 'lead_ready', 'no_contact')
            and exists (select 1 from person pe where pe.org_id = co.org_id))::int as people_found,
          count(*) filter (where co.status = 'lead_ready')::int as lead_ready
        from campaign_org co where co.campaign_id = ${campaignId}`
      const stages = funnelStages(counts).map((s) => ({ ...s, count: num(f?.[s.key]) }))
      return { campaign_id: campaignId, by_status, stages, eta: etaFrom(c, c.stats, Date.now()) }
    })
  }

  async getCampaignSpend(campaignId: string, opts?: { days?: number }): Promise<CampaignSpend | null> {
    if (!isUuid(campaignId)) return null
    return this.read(async (sql) => {
      const c = await this.campaignRow(sql, campaignId)
      if (!c) return null
      const [rows, providers, days, bounds] = await Promise.all([
        sql<Row[]>`select * from v_campaign_spend where campaign_id = ${campaignId} order by spend_usd desc`,
        this.spendByProvider(sql, sql`campaign_id = ${campaignId}`),
        this.spendDays(sql, sql`campaign_id = ${campaignId}`),
        sql<Row[]>`select min(ts) as first, max(ts) as last from provider_call where campaign_id = ${campaignId}`,
      ])
      const spendRows: CampaignSpendRow[] = rows.map((r) => ({
        campaign_id: campaignId,
        provider: r.provider,
        stage: (r.stage ?? "discovery") as PipelineStage,
        n_calls: num(r.n_calls),
        n_cache_hits: num(r.n_cache_hits),
        n_errors: num(r.n_errors),
        est_usd: round6(num(r.est_usd)),
        actual_usd: numOrNull(r.actual_usd),
        spend_usd: round6(num(r.spend_usd)),
        first_call_at: r.first_call_at,
        last_call_at: r.last_call_at,
      }))
      const by_stage: SpendByStage[] = PIPELINE_STAGES.map((stage) => {
        const rs = spendRows.filter((r) => r.stage === stage)
        return { stage, n_calls: rs.reduce((s, r) => s + r.n_calls, 0), spend_usd: round6(rs.reduce((s, r) => s + r.spend_usd, 0)) }
      })
      const now = Date.now()
      const first = bounds[0]?.first ? Date.parse(bounds[0].first) : Date.parse(c.created_at)
      const last = c.status === "running" ? now : bounds[0]?.last ? Date.parse(bounds[0].last) : now
      const from = opts?.days ? Math.max(first, now - opts.days * DAY_MS) : first
      return {
        campaign_id: campaignId,
        total_usd: round6(spendRows.reduce((s, r) => s + r.spend_usd, 0)),
        budget_usd: c.budget_usd,
        by_stage,
        by_provider: providers,
        by_day: this.fillDays(days, from, Math.max(from, last)),
        rows: spendRows,
      }
    })
  }

  private async spendByProvider(sql: Sql, where: Frag): Promise<SpendByProvider[]> {
    const rows = await sql<Row[]>`
      select provider, count(*)::int as n_calls, count(*) filter (where cache_hit)::int as n_cache_hits,
             count(*) filter (where status = 'error')::int as n_errors,
             coalesce(sum(coalesce(actual_usd, est_usd)), 0) as spend_usd,
             count(*) filter (where coalesce(actual_usd, est_usd) > 0)::int as billable
      from provider_call where ${where}
      group by provider order by spend_usd desc`
    return rows.map((r) => ({
      provider: r.provider,
      n_calls: num(r.n_calls),
      n_cache_hits: num(r.n_cache_hits),
      n_errors: num(r.n_errors),
      spend_usd: round6(num(r.spend_usd)),
      unit_cost_usd: num(r.billable) > 0 ? round6(num(r.spend_usd) / num(r.billable)) : null,
    }))
  }

  private async spendDays(sql: Sql, where: Frag): Promise<Row[]> {
    return sql<Row[]>`
      select (ts at time zone ${DISPLAY_TIME_ZONE})::date::text as day, coalesce(stage, 'discovery') as stage,
             coalesce(sum(coalesce(actual_usd, est_usd)), 0) as spend_usd
      from provider_call where ${where}
      group by 1, 2`
  }

  private fillDays(rows: Row[], fromMs: number, toMs: number): SpendByDay[] {
    const days = new Map<string, SpendByDay>()
    for (const d of dateRange(fromMs, toMs)) days.set(d, { date: d, spend_usd: 0, by_stage: {} })
    for (const r of rows) {
      const day = days.get(r.day)
      if (!day) continue
      const s = num(r.spend_usd)
      day.spend_usd = round6(day.spend_usd + s)
      const stage = r.stage as PipelineStage
      day.by_stage[stage] = round6((day.by_stage[stage] ?? 0) + s)
    }
    return [...days.values()]
  }

  async getTierBreakdown(campaignId?: string): Promise<TierBreakdown> {
    if (campaignId !== undefined && !isUuid(campaignId)) return { campaign_id: campaignId, total_leads: 0, rows: CONTACT_TIERS.map((tier) => ({ tier, n_leads: 0, n_counted: 0, share: 0, cost_per_lead_usd: null })) }
    return this.read(async (sql) => {
      const scope = campaignId ? sql`l.campaign_id = ${campaignId}` : sql`true`
      const [tiers, spend] = await Promise.all([
        sql<Row[]>`
          with x as (
            select l.tier, l.counted, coalesce(co.cost_usd, 0) as cost,
                   count(*) over (partition by l.campaign_id, l.org_id) as n_at_org
            from lead l
            left join campaign_org co on co.campaign_id = l.campaign_id and co.org_id = l.org_id
            where l.status <> 'suppressed' and ${scope}
          )
          select tier, count(*)::int as n_leads, count(*) filter (where counted)::int as n_counted,
                 coalesce(sum(cost / greatest(n_at_org, 1)), 0) as attributed
          from x group by tier`,
        campaignId
          ? sql<Row[]>`select coalesce(sum(coalesce(actual_usd, est_usd)), 0) as s from provider_call where campaign_id = ${campaignId}`
          : sql<Row[]>`select coalesce(sum(coalesce(actual_usd, est_usd)), 0) as s from provider_call where campaign_id is not null`,
      ])
      const total = tiers.reduce((s, r) => s + num(r.n_leads), 0)
      const attributed = tiers.reduce((s, r) => s + num(r.attributed), 0)
      const overheadPerLead = total ? Math.max(0, num(spend[0]?.s) - attributed) / total : 0
      const rows = CONTACT_TIERS.map((tier) => {
        const r = tiers.find((x) => x.tier === tier)
        const n = num(r?.n_leads)
        return {
          tier,
          n_leads: n,
          n_counted: num(r?.n_counted),
          share: total ? n / total : 0,
          cost_per_lead_usd: n ? round6((num(r?.attributed) + overheadPerLead * n) / n) : null,
        }
      })
      return { campaign_id: campaignId ?? null, total_leads: total, rows }
    })
  }

  async getSpendOverview(opts?: { days?: number }): Promise<SpendOverview> {
    const days = Math.max(1, Math.min(366, opts?.days ?? 30))
    return this.read(async (sql) => {
      const now = Date.now()
      const from = now - days * DAY_MS
      const fromIso = new Date(from).toISOString()
      const monthStart = `${isoDateInDisplayTz(now).slice(0, 7)}-01`
      const window = sql`ts >= ${fromIso}::timestamptz`
      const [providers, adapters, dayRows, mtd, campaigns] = await Promise.all([
        this.spendByProvider(sql, window),
        sql<Row[]>`
          select provider, adapter, count(*)::int as n_calls, count(*) filter (where cache_hit)::int as n_cache_hits,
                 count(*) filter (where status = 'error')::int as n_errors,
                 coalesce(sum(coalesce(actual_usd, est_usd)), 0) as spend_usd,
                 count(*) filter (where coalesce(actual_usd, est_usd) > 0)::int as billable
          from provider_call where ${window}
          group by provider, adapter order by spend_usd desc`,
        this.spendDays(sql, window),
        sql<Row[]>`
          select coalesce(sum(coalesce(actual_usd, est_usd)), 0) as s from provider_call
          where (ts at time zone ${DISPLAY_TIME_ZONE})::date >= ${monthStart}::date`,
        sql<Row[]>`select id, name, status, budget_usd, spend_usd from v_campaign_summary order by spend_usd desc, name`,
      ])
      const by_adapter: SpendByAdapter[] = adapters.map((r) => ({
        provider: r.provider,
        adapter: r.adapter,
        n_calls: num(r.n_calls),
        n_cache_hits: num(r.n_cache_hits),
        n_errors: num(r.n_errors),
        spend_usd: round6(num(r.spend_usd)),
        unit_cost_usd: num(r.billable) > 0 ? round6(num(r.spend_usd) / num(r.billable)) : null,
      }))
      return {
        days,
        total_usd: round6(providers.reduce((s, p) => s + p.spend_usd, 0)),
        month_to_date_usd: round6(num(mtd[0]?.s)),
        by_provider: providers,
        by_adapter,
        by_day: this.fillDays(dayRows, from, now),
        by_campaign: campaigns.map((c) => ({ campaign_id: c.id, name: c.name, status: c.status, budget_usd: num(c.budget_usd), spend_usd: round6(num(c.spend_usd)) })),
      }
    })
  }

  /* Leads ----------------------------------------------------------------------------------- */

  private leadConditions(sql: Sql, f: LeadFilters): Frag[] {
    const conds: Frag[] = []
    if (f.campaign_id) conds.push(isUuid(f.campaign_id) ? sql`campaign_id = ${f.campaign_id}` : sql`false`)
    if (f.country?.length) conds.push(sql`country = any(${f.country}::text[])`)
    if (f.tier?.length) conds.push(sql`tier = any(${f.tier}::text[])`)
    if (f.lead_status?.length) conds.push(sql`lead_status = any(${f.lead_status}::text[])`)
    if (f.qa_status?.length) conds.push(sql`qa_status = any(${f.qa_status}::text[])`)
    if (f.persona_key?.length) conds.push(sql`persona_key = any(${f.persona_key}::text[])`)
    if (f.counted !== undefined) conds.push(sql`counted = ${f.counted}`)
    if (f.icp_type?.length) conds.push(sql`icp_types && ${f.icp_type}::text[]`)
    if (f.has_linkedin !== undefined) conds.push(f.has_linkedin ? sql`person_linkedin_url is not null` : sql`person_linkedin_url is null`)
    if (f.freemail_only) conds.push(sql`is_freemail`)
    conds.push(...this.matchWords(["org_name", "org_name_latn", "person_name", "person_name_latn", "contact_value", "email", "phone", "city", "website_domain"], f.q))
    return conds
  }

  async listLeads(filters: LeadFilters = {}, sort: LeadSort = { field: "created_at", dir: "desc" }, page?: PageRequest): Promise<Paginated<LeadRow>> {
    return this.read(async (sql) => {
      const where = this.and(this.leadConditions(sql, filters))
      const [{ n }] = await sql<Row[]>`select count(*)::int as n from v_lead_list where ${where}`
      const p = clampPage(num(n), page)
      const dir = sort.dir === "asc" ? "asc" : "desc"
      const order = sql.unsafe(`${LEAD_SORT[sort.field] ?? "created_at"} ${dir} nulls last, lead_id ${dir}`)
      const rows = await sql<Row[]>`select * from v_lead_list where ${where} order by ${order} limit ${p.page_size} offset ${p.offset}`
      return paged(rows.map(toLeadRow), num(n), p.page, p.page_size)
    })
  }

  async getLead(id: string): Promise<LeadDetail | null> {
    if (!isUuid(id)) return null
    return this.read(async (sql) => {
      const [row] = await sql<Row[]>`select * from v_lead_list where lead_id = ${id}`
      if (!row) return null
      const lead = toLeadRow(row)
      const [[org], person, contacts, verdict, socials, campaign, siblings] = await Promise.all([
        sql<Row[]>`select *, ST_Y(geom::geometry) as lat, ST_X(geom::geometry) as lng from org where id = ${lead.org_id}`,
        lead.person_id ? sql<Row[]>`select * from person where id = ${lead.person_id}` : Promise.resolve([] as Row[]),
        sql<Row[]>`
          select * from contact_point
          where org_id = ${lead.org_id} and (person_id is null or person_id is not distinct from ${lead.person_id}::uuid)
          order by tier nulls last, observed_at`,
        lead.verdict_id ? this.verdict(sql, lead.verdict_id) : Promise.resolve(null),
        sql<Row[]>`select * from social_profile where org_id = ${lead.org_id} order by platform, handle`,
        sql<Row[]>`select * from v_campaign_summary where id = ${lead.campaign_id}`,
        sql<Row[]>`select * from v_lead_list where org_id = ${lead.org_id} and campaign_id = ${lead.campaign_id} and lead_id <> ${id} order by tier, created_at`,
      ])
      if (!org || !campaign[0]) return null
      return {
        lead,
        org: toOrg(org),
        person: person[0] ? toPerson(person[0]) : null,
        contacts: contacts.map(toContact),
        verdict,
        socials: socials.map(toSocial),
        campaign: toSummary(campaign[0]),
        siblings: siblings.map(toLeadRow),
      }
    })
  }

  private async verdict(sql: Sql, verdictId: string): Promise<VerdictRecord | null> {
    const [[v], ev] = await Promise.all([
      sql<Row[]>`select * from verdict where id = ${verdictId}`,
      sql<Row[]>`
        select e.*, p.lang from evidence e left join page p on p.id = e.page_id
        where e.verdict_id = ${verdictId}
        order by e.verified desc, e.rank, e.event_date desc nulls last, e.created_at`,
    ])
    if (!v) return null
    return {
      id: v.id,
      org_id: v.org_id,
      condition_key: v.condition_key,
      prompt_version: v.prompt_version,
      model_id: str(v.model_id),
      verdict: v.verdict,
      evidence_tier: v.evidence_tier ?? null,
      confidence: numOrNull(v.confidence),
      audience: strs(v.audience),
      event_types: strs(v.event_types),
      last_event_date: str(v.last_event_date),
      coverage_months: numOrNull(v.coverage_months),
      rationale: str(v.rationale),
      escalated: Boolean(v.escalated),
      tokens_in: numOrNull(v.tokens_in),
      tokens_out: numOrNull(v.tokens_out),
      cost_usd: num(v.cost_usd),
      created_at: v.created_at,
      evidence: ev.map(
        (e): Evidence => ({
          id: e.id,
          verdict_id: e.verdict_id,
          channel: e.channel,
          url: e.url,
          quote_orig: e.quote_orig,
          quote_en: str(e.quote_en),
          lang: str(e.lang),
          event_date: str(e.event_date),
          verified: Boolean(e.verified),
          rank: num(e.rank),
          created_at: e.created_at,
        }),
      ),
    }
  }

  async updateLeadStatus(id: string, status: LeadStatus): Promise<LeadRow> {
    const res = await this.bulkUpdateLeadStatus([id], status)
    if (res.updated === 0) throw new DataSourceError("not_found", "Lead not found")
    return this.leadRowOrThrow(id)
  }

  async updateLeadQa(id: string, qa_status: QaStatus, reason?: string): Promise<LeadRow> {
    const res = await this.bulkUpdateLeadQa([id], qa_status, reason)
    if (res.updated === 0) throw new DataSourceError("not_found", "Lead not found")
    return this.leadRowOrThrow(id)
  }

  private async leadRowOrThrow(id: string): Promise<LeadRow> {
    return this.write(async (sql) => {
      const [row] = await sql<Row[]>`select * from v_lead_list where lead_id = ${id}`
      if (!row) throw new DataSourceError("not_found", "Lead not found")
      return toLeadRow(row)
    })
  }

  async bulkUpdateLeadStatus(ids: string[], status: LeadStatus): Promise<BulkResult> {
    const unique = [...new Set(ids)]
    const valid = unique.filter(isUuid)
    if (!valid.length) return { updated: 0, missing: unique }
    return this.write(async (sql) => {
      const rows = await sql<Row[]>`
        update lead set status = ${status}, updated_at = now(),
          exported_at = case when ${status} = 'exported' then coalesce(exported_at, now()) else exported_at end
        where id = any(${valid}::uuid[])
        returning id`
      const found = new Set(rows.map((r) => r.id as string))
      return { updated: rows.length, missing: unique.filter((id) => !found.has(id)) }
    })
  }

  async bulkUpdateLeadQa(ids: string[], qa_status: QaStatus, reason?: string): Promise<BulkResult> {
    const unique = [...new Set(ids)]
    const valid = unique.filter(isUuid)
    if (!valid.length) return { updated: 0, missing: unique }
    return this.write(async (sql) => {
      const rows = await sql<Row[]>`
        update lead set qa_status = ${qa_status}, qa_reason = ${reason?.trim() || null}, updated_at = now()
        where id = any(${valid}::uuid[])
        returning id`
      const found = new Set(rows.map((r) => r.id as string))
      return { updated: rows.length, missing: unique.filter((id) => !found.has(id)) }
    })
  }

  /* Orgs ------------------------------------------------------------------------------------ */

  async listOrgs(filters: OrgFilters = {}, sort: OrgSort = { field: "updated_at", dir: "desc" }, page?: PageRequest): Promise<Paginated<OrgRow>> {
    return this.read(async (sql) => {
      const conds: Frag[] = []
      if (filters.campaign_id) conds.push(isUuid(filters.campaign_id) ? sql`campaign_id = ${filters.campaign_id}` : sql`false`)
      else conds.push(sql`is_latest_membership`)
      if (filters.country?.length) conds.push(sql`country = any(${filters.country}::text[])`)
      if (filters.icp_type?.length) conds.push(sql`icp_types && ${filters.icp_type}::text[]`)
      if (filters.status?.length) conds.push(sql`status = any(${filters.status}::text[])`)
      if (filters.verdict?.length) conds.push(sql`verdict = any(${filters.verdict}::text[])`)
      if (filters.prefilter_band?.length) conds.push(sql`prefilter_band = any(${filters.prefilter_band}::text[])`)
      if (filters.has_website !== undefined) conds.push(sql`coalesce(has_own_domain, false) = ${filters.has_website}`)
      if (filters.has_leads !== undefined) conds.push(filters.has_leads ? sql`n_leads > 0` : sql`n_leads = 0`)
      conds.push(...this.matchWords(["name_orig", "name_latn", "city", "municipality", "website_domain"], filters.q))
      const where = this.and(conds)
      const [{ n }] = await sql<Row[]>`select count(*)::int as n from v_org_list where ${where}`
      const p = clampPage(num(n), page)
      const dir = sort.dir === "asc" ? "asc" : "desc"
      const order = sql.unsafe(`${ORG_SORT[sort.field] ?? "updated_at"} ${dir} nulls last, org_id ${dir}`)
      const rows = await sql<Row[]>`select * from v_org_list where ${where} order by ${order} limit ${p.page_size} offset ${p.offset}`
      return paged(rows.map(toOrgRow), num(n), p.page, p.page_size)
    })
  }

  async getOrg(id: string, opts?: { campaignId?: string }): Promise<OrgDetail | null> {
    if (!isUuid(id)) return null
    return this.read(async (sql) => {
      const [org] = await sql<Row[]>`select *, ST_Y(geom::geometry) as lat, ST_X(geom::geometry) as lng from org where id = ${id}`
      if (!org) return null
      const membershipRows = await sql<Row[]>`
        select co.id as campaign_org_id, co.campaign_id, c.name as campaign_name, co.org_id, co.status, co.p_qual, co.p_contact,
               co.est_cost_usd, co.priority, co.wave_no, co.prefilter_band, co.verdict_id, v.verdict, v.confidence,
               co.cost_usd, co.attempts, co.last_error_class, co.released_at,
               co.created_at as membership_created_at, co.updated_at as membership_updated_at
        from campaign_org co join campaign c on c.id = co.campaign_id left join verdict v on v.id = co.verdict_id
        where co.org_id = ${id}
        order by co.updated_at desc, co.id`
      const memberships = membershipRows.map(toMembership).filter((m): m is CampaignOrg => m !== null)
      const co = opts?.campaignId ? (memberships.find((m) => m.campaign_id === opts.campaignId) ?? null) : (memberships[0] ?? null)
      const callScope = co ? sql`and campaign_id = ${co.campaign_id}` : sql``
      const [identifiers, verdict, socials, people, contacts, pages, costs, stageCalls, leads] = await Promise.all([
        sql<Row[]>`select scheme, value from org_identifier where org_id = ${id} order by scheme, value`,
        co?.verdict_id ? this.verdict(sql, co.verdict_id) : Promise.resolve(null),
        sql<Row[]>`select * from social_profile where org_id = ${id} order by platform, handle`,
        sql<Row[]>`select * from person where org_id = ${id} order by role_tier nulls last, full_name`,
        sql<Row[]>`select * from contact_point where org_id = ${id} order by tier nulls last, channel, observed_at`,
        sql<Row[]>`select * from page where org_id = ${id} order by fetched_at desc limit 50`,
        sql<Row[]>`
          select coalesce(stage, 'discovery') as stage, provider, count(*)::int as n_calls,
                 coalesce(sum(coalesce(actual_usd, est_usd)), 0) as spend_usd
          from provider_call where org_id = ${id} ${callScope}
          group by 1, 2`,
        co
          ? sql<Row[]>`
              select stage, min(ts) as first_at, max(ts) as last_at, count(*)::int as n,
                     coalesce(sum(coalesce(actual_usd, est_usd)), 0) as spend_usd, (array_agg(provider order by ts))[1] as provider,
                     count(*) filter (where status = 'error')::int as n_errors
              from provider_call where org_id = ${id} and campaign_id = ${co.campaign_id} and stage is not null
              group by stage`
          : Promise.resolve([] as Row[]),
        sql<Row[]>`select * from v_lead_list where org_id = ${id} order by created_at desc`,
      ])
      const leadRows = leads.map(toLeadRow)
      const orgCosts: OrgCost[] = costs
        .map((r) => ({ stage: r.stage as PipelineStage, provider: r.provider, n_calls: num(r.n_calls), spend_usd: round6(num(r.spend_usd)) }))
        .sort((a, b) => PIPELINE_STAGES.indexOf(a.stage) - PIPELINE_STAGES.indexOf(b.stage))
      return {
        org: toOrg(org),
        identifiers: identifiers.map((i) => ({ scheme: i.scheme, value: i.value })),
        memberships,
        campaign_org: co,
        timeline: co ? buildTimeline(co, stageCalls, verdict, leadRows.filter((l) => l.campaign_id === co.campaign_id), pages) : [],
        verdict,
        socials: socials.map(toSocial),
        people: people.map(toPerson),
        contacts: contacts.map(toContact),
        pages: pages.map(toPage),
        costs: orgCosts,
        leads: leadRows,
      }
    })
  }

  async requeueOrg(campaignId: string, orgId: string, fromStage: RerunStage = "qualify"): Promise<PipelineCommand | null> {
    return this.write(async (sql) => {
      if (!isUuid(campaignId) || !isUuid(orgId)) throw new DataSourceError("not_found", "Org is not part of this campaign")
      const [m] = await sql<Row[]>`select id from campaign_org where campaign_id = ${campaignId} and org_id = ${orgId}`
      if (!m) throw new DataSourceError("not_found", "Org is not part of this campaign")
      return this.insertCommand(sql, "org.rerun_stage", campaignId, { orgId, payload: { stage: fromStage } })
    })
  }

  /* Manual queue ---------------------------------------------------------------------------- */

  async createManualTasks(tasks: ManualTaskInput[]): Promise<{ created: number; skipped_duplicate: number }> {
    if (!tasks.length) return { created: 0, skipped_duplicate: 0 }
    for (const t of tasks) {
      if (!t.campaign_id && !t.org_id && !t.lead_id) throw new DataSourceError("invalid", "A task needs a campaign, org or lead")
      for (const v of [t.campaign_id, t.org_id, t.lead_id, t.person_id]) if (v && !isUuid(v)) throw new DataSourceError("invalid", "Invalid id")
    }
    return this.write(async (sql) => {
      const byKind = new Map<string, string[]>()
      for (const t of tasks) if (t.lead_id) byKind.set(t.kind, [...(byKind.get(t.kind) ?? []), t.lead_id])
      const queued = new Set<string>()
      for (const [kind, leadIds] of byKind) {
        const rows = await sql<Row[]>`
          select lead_id from manual_task
          where kind = ${kind} and status in ('open', 'in_progress') and lead_id = any(${leadIds}::uuid[])`
        for (const r of rows) queued.add(`${kind}|${r.lead_id}`)
      }
      const fresh = tasks.filter((t) => !t.lead_id || !queued.has(`${t.kind}|${t.lead_id}`))
      // Same lead twice in one request: keep the first.
      const seen = new Set<string>()
      const unique = fresh.filter((t) => {
        if (!t.lead_id) return true
        const k = `${t.kind}|${t.lead_id}`
        if (seen.has(k)) return false
        seen.add(k)
        return true
      })
      const actor = await currentActor()
      for (const t of unique) {
        await sql`
          insert into manual_task (kind, campaign_id, org_id, lead_id, person_id, payload, script)
          values (${t.kind}, ${t.campaign_id ?? null}, ${t.org_id ?? null}, ${t.lead_id ?? null}, ${t.person_id ?? null},
                  ${sql.json({ ...(t.payload ?? {}), requested_by: actor } as postgres.JSONValue)}, ${t.script ?? null})`
      }
      return { created: unique.length, skipped_duplicate: tasks.length - unique.length }
    })
  }

  /* Settings -------------------------------------------------------------------------------- */

  async listProviderRoutes(): Promise<ProviderRoute[]> {
    return this.read(async (sql) => (await sql<Row[]>`select * from provider_route order by capability, purpose, country nulls first, rank, adapter`).map(toProviderRoute))
  }

  async updateProviderRoute(id: string, patch: ProviderRoutePatch): Promise<ProviderRoute> {
    if (patch.daily_cap_usd !== undefined && patch.daily_cap_usd !== null && patch.daily_cap_usd < 0) throw new DataSourceError("invalid", "Daily cap must be 0 or more")
    if (patch.rank !== undefined && patch.rank < 0) throw new DataSourceError("invalid", "Rank must be 0 or more")
    return this.write(async (sql) => {
      if (!isUuid(id)) throw new DataSourceError("not_found", "Provider route not found")
      const sets: Frag[] = []
      if (patch.enabled !== undefined) sets.push(sql`enabled = ${patch.enabled}`)
      if (patch.rank !== undefined) sets.push(sql`rank = ${patch.rank}`)
      if (patch.daily_cap_usd !== undefined) sets.push(sql`daily_cap_usd = ${patch.daily_cap_usd}::numeric`)
      if (patch.params !== undefined) sets.push(sql`params = ${sql.json(patch.params as postgres.JSONValue)}`)
      if (patch.pii_allowed !== undefined) sets.push(sql`pii_allowed = ${patch.pii_allowed}`)
      if (patch.circuit_state !== undefined) {
        sets.push(sql`circuit_state = ${patch.circuit_state}`)
        if (patch.circuit_state === "closed") sets.push(sql`circuit_until = null`)
      }
      const [row] = sets.length
        ? await sql<Row[]>`update provider_route set ${sets.reduce((a, s) => sql`${a}, ${s}`)} where id = ${id} returning *`
        : await sql<Row[]>`select * from provider_route where id = ${id}`
      if (!row) throw new DataSourceError("not_found", "Provider route not found")
      return toProviderRoute(row)
    })
  }

  async listModelRoutes(): Promise<ModelRoute[]> {
    return this.read(async (sql) => {
      const rows = await sql<Row[]>`
        select mr.*, er.id as eval_id, er.metrics as eval_metrics, er.passed as eval_passed, er.cost_usd as eval_cost_usd,
               er.finished_at as eval_finished_at, er.started_at as eval_started_at
        from model_route mr left join eval_run er on er.id = mr.eval_run_id
        order by mr.purpose, mr.rank, mr.model_id`
      return rows.map(toModelRoute)
    })
  }

  async updateModelRoute(id: string, patch: ModelRoutePatch): Promise<ModelRoute> {
    if (patch.max_tokens !== undefined && patch.max_tokens !== null && patch.max_tokens <= 0) throw new DataSourceError("invalid", "Max tokens must be greater than 0")
    return this.write(async (sql) => {
      if (!isUuid(id)) throw new DataSourceError("not_found", "Model route not found")
      const sets: Frag[] = []
      if (patch.enabled !== undefined) sets.push(sql`enabled = ${patch.enabled}`)
      if (patch.rank !== undefined) sets.push(sql`rank = ${patch.rank}`)
      if (patch.reasoning !== undefined) sets.push(sql`reasoning = ${patch.reasoning}`)
      if (patch.max_tokens !== undefined) sets.push(sql`max_tokens = ${patch.max_tokens}`)
      if (sets.length) {
        const rows = await sql<Row[]>`update model_route set ${sets.reduce((a, s) => sql`${a}, ${s}`)} where id = ${id} returning id`
        if (!rows.length) throw new DataSourceError("not_found", "Model route not found")
      }
      const [row] = await sql<Row[]>`
        select mr.*, er.id as eval_id, er.metrics as eval_metrics, er.passed as eval_passed, er.cost_usd as eval_cost_usd,
               er.finished_at as eval_finished_at, er.started_at as eval_started_at
        from model_route mr left join eval_run er on er.id = mr.eval_run_id where mr.id = ${id}`
      if (!row) throw new DataSourceError("not_found", "Model route not found")
      return toModelRoute(row)
    })
  }

  async getAppSettings(): Promise<AppSettings> {
    return this.read(async (sql) => {
      const [row] = await sql<Row[]>`select * from app_settings where id`
      if (row) return toSettings(row)
      const [created] = await sql<Row[]>`insert into app_settings (id) values (true) on conflict (id) do update set id = excluded.id returning *`
      return toSettings(created)
    })
  }

  async updateAppSettings(patch: Partial<AppSettings>): Promise<AppSettings> {
    if (patch.workspace_name !== undefined && !patch.workspace_name.trim()) throw new DataSourceError("invalid", "Workspace name is required")
    return this.write(async (sql) => {
      await sql`insert into app_settings (id) values (true) on conflict (id) do nothing`
      const sets: Frag[] = []
      if (patch.workspace_name !== undefined) sets.push(sql`workspace_name = ${patch.workspace_name.trim()}`)
      if (patch.default_country !== undefined) sets.push(sql`default_country = ${patch.default_country}`)
      if (patch.default_recency_months !== undefined) sets.push(sql`default_recency_months = ${patch.default_recency_months}`)
      if (patch.default_linkedin_mode !== undefined) sets.push(sql`default_linkedin_mode = ${patch.default_linkedin_mode}`)
      if (patch.monthly_budget_usd !== undefined) sets.push(sql`monthly_budget_usd = ${patch.monthly_budget_usd}::numeric`)
      if (patch.default_campaign_budget_usd !== undefined) sets.push(sql`default_campaign_budget_usd = ${patch.default_campaign_budget_usd}::numeric`)
      if (patch.budget_alert_threshold !== undefined) sets.push(sql`budget_alert_threshold = ${patch.budget_alert_threshold}::numeric`)
      if (patch.qa_sample_rate !== undefined) sets.push(sql`qa_sample_rate = ${patch.qa_sample_rate}::numeric`)
      if (patch.qa_min_precision !== undefined) sets.push(sql`qa_min_precision = ${patch.qa_min_precision}::numeric`)
      const [row] = sets.length
        ? await sql<Row[]>`update app_settings set ${sets.reduce((a, s) => sql`${a}, ${s}`)} where id returning *`
        : await sql<Row[]>`select * from app_settings where id`
      return toSettings(row)
    })
  }

  /* Reference data (generated from the repo YAML, same as the pipeline) ------------------------ */

  async listCountries(): Promise<CountryPack[]> {
    return structuredClone(COUNTRIES)
  }

  async listIcps(): Promise<IcpDef[]> {
    return structuredClone(ICPS)
  }

  async listPersonas(country?: CountryCode): Promise<PersonaDef[]> {
    if (!country) return structuredClone(PERSONAS)
    return PERSONAS.map((p) => ({ ...structuredClone(p), titles: p.titles[country] ? { [country]: [...p.titles[country]!] } : {} }))
  }

  /** Planning heuristics (lib/data/mock-spec) plus how many matching orgs the database already has. */
  async getUniverseEstimate(country: CountryCode, icps: IcpKey[]): Promise<UniverseEstimate> {
    const estimate = estimateUniverse(country, icps)
    return this.read(async (sql) => {
      const [row] = await sql<Row[]>`select count(*)::int as n from org where country = ${country} and icp_types && ${icps}::text[]`
      const known = num(row?.n)
      return known > 0 ? { ...estimate, notes: [`${known.toLocaleString("en-US")} already in the database from earlier discovery runs.`, ...estimate.notes] } : estimate
    })
  }

  /* Search ---------------------------------------------------------------------------------- */

  async search(q: string, opts?: { limit?: number; types?: SearchResult["type"][] }): Promise<SearchResult[]> {
    if (!foldForMatch(q)) return []
    const limit = Math.max(1, Math.min(50, opts?.limit ?? 8))
    const types = opts?.types ?? ["campaign", "org", "lead"]
    return this.read(async (sql) => {
      const [campaigns, orgs, leads] = await Promise.all([
        types.includes("campaign")
          ? sql<Row[]>`select id, name, status, country from campaign where ${this.and(this.matchWords(["name", "country"], q))} order by updated_at desc limit ${limit}`
          : Promise.resolve([] as Row[]),
        types.includes("org")
          ? sql<Row[]>`
              select id, name_orig, name_latn, city, country from org
              where ${this.and(this.matchWords(["name_orig", "name_latn", "key_ascii_dj", "city", "website_domain"], q))}
              order by updated_at desc limit ${limit}`
          : Promise.resolve([] as Row[]),
        types.includes("lead")
          ? sql<Row[]>`
              select lead_id, tier, person_name, contact_value, org_name, country from v_lead_list
              where ${this.and(this.matchWords(["person_name", "person_name_latn", "contact_value", "email", "org_name", "org_name_latn"], q))}
              order by created_at desc limit ${limit}`
          : Promise.resolve([] as Row[]),
      ])
      return [
        ...campaigns.map((c): SearchResult => ({ type: "campaign", id: c.id, title: c.name, subtitle: String(c.status).replace("_", " "), country: c.country, href: `/campaigns/${c.id}` })),
        ...orgs.map((o): SearchResult => ({
          type: "org",
          id: o.id,
          title: o.name_orig,
          subtitle: [o.name_latn !== o.name_orig ? o.name_latn : null, o.city].filter(Boolean).join(" · ") || null,
          country: o.country,
          href: `/organizations/${o.id}`,
        })),
        ...leads.map((l): SearchResult => ({
          type: "lead",
          id: l.lead_id,
          title: l.person_name ?? l.org_name,
          subtitle: `${TIER_META[l.tier as keyof typeof TIER_META]?.tier ?? l.tier} · ${l.person_name ? l.org_name : (l.contact_value ?? "org-level")}`,
          country: l.country,
          href: `/leads?lead=${l.lead_id}`,
        })),
      ]
    })
  }
}

/* -------------------------------------------------------------------------------------------- */
/* More mappers                                                                                  */
/* -------------------------------------------------------------------------------------------- */

function toPerson(r: Row): Person {
  return {
    id: r.id,
    org_id: r.org_id,
    campaign_id: str(r.campaign_id),
    full_name: r.full_name,
    name_latn: str(r.name_latn),
    role_raw: str(r.role_raw),
    role_norm: str(r.role_norm),
    persona_key: r.persona_key ?? null,
    role_tier: r.role_tier ?? null,
    source_type: r.source_type,
    source_url: str(r.source_url),
    linkedin_url: str(r.linkedin_url),
    first_seen: r.first_seen,
    last_confirmed: str(r.last_confirmed),
    stale_flag: Boolean(r.stale_flag),
  }
}

function toContact(r: Row): ContactPoint {
  return {
    id: r.id,
    org_id: r.org_id,
    person_id: str(r.person_id),
    channel: r.channel,
    value: r.value,
    email_class: r.email_class ?? null,
    provenance: r.provenance,
    source_url: str(r.source_url),
    excerpt: str(r.excerpt),
    observed_at: r.observed_at,
    verify_status: r.verify_status,
    verifier: str(r.verifier),
    verified_at: str(r.verified_at),
    tier: r.tier ?? null,
  }
}

function toSocial(r: Row): SocialProfile {
  return {
    id: r.id,
    org_id: str(r.org_id),
    platform: r.platform,
    handle: r.handle,
    url: str(r.url),
    match_method: str(r.match_method),
    match_score: numOrNull(r.match_score),
    followers: numOrNull(r.followers),
    last_post_at: str(r.last_post_at),
    fetched_at: str(r.fetched_at),
  }
}

function toPage(r: Row): CrawledPage {
  return {
    id: r.id,
    org_id: str(r.org_id),
    url_canonical: r.url_canonical,
    kind: r.kind,
    http_status: numOrNull(r.http_status),
    script: r.script ?? null,
    lang: str(r.lang),
    render_mode: r.render_mode,
    text_len: numOrNull(r.text_len),
    fetched_at: r.fetched_at,
  }
}

/**
 * An org's pipeline timeline within one campaign, reconstructed from what the stages leave behind
 * (membership timestamps, ledger rows per stage, pages, the verdict and leads): the schema keeps
 * no separate event log.
 */
function buildTimeline(co: CampaignOrg, stageCalls: Row[], verdict: VerdictRecord | null, leads: LeadRow[], pages: Row[]): StageEvent[] {
  const events: StageEvent[] = [{ status: "candidate", stage: "discovery", at: co.created_at, label: "Added to universe" }]
  if (co.released_at) events.push({ status: "released", stage: null, at: co.released_at, label: co.wave_no ? `Released in wave ${co.wave_no}` : "Released" })
  const crawlCall = stageCalls.some((s) => s.stage === "crawl")
  if (!crawlCall && pages.length) {
    const first = pages.map((p) => p.fetched_at as string).sort()[0]
    events.push({ status: "fetched", stage: "crawl", at: first, label: "Website crawled", detail: `${pages.length} ${pages.length === 1 ? "page" : "pages"}` })
  }
  for (const s of stageCalls) {
    const meta = STAGE_TIMELINE[s.stage as PipelineStage]
    if (!meta) continue
    const detail = [`${s.n} ${s.n === 1 ? "call" : "calls"}`, num(s.n_errors) ? `${s.n_errors} failed` : null].filter(Boolean).join(" · ")
    events.push({
      status: meta.status,
      stage: s.stage as PipelineStage,
      at: s.first_at,
      label: s.stage === "crawl" && pages.length ? `${meta.label} (${pages.length} ${pages.length === 1 ? "page" : "pages"})` : meta.label,
      detail,
      cost_usd: round6(num(s.spend_usd)),
      provider: str(s.provider) ?? undefined,
    })
  }
  if (verdict) {
    const status: OrgStatus = verdict.verdict === "yes" ? "qualified" : verdict.verdict === "no" ? "rejected" : "uncertain"
    events.push({
      status,
      stage: "qualify",
      at: verdict.created_at,
      label: `Verdict: ${verdict.verdict.replace("_", " ")}`,
      detail: [verdict.confidence !== null ? `confidence ${Math.round(verdict.confidence * 100)}%` : null, verdict.model_id].filter(Boolean).join(" · ") || undefined,
      cost_usd: verdict.cost_usd || undefined,
    })
  }
  if (leads.length) {
    const first = leads.map((l) => l.created_at).sort()[0]
    events.push({ status: "lead_ready", stage: "email", at: first, label: `${leads.length} ${leads.length === 1 ? "lead" : "leads"} ready`, detail: leads.map((l) => l.tier).join(", ") })
  }
  const last = events.map((e) => e.at).sort().at(-1) ?? co.created_at
  if (!events.some((e) => e.status === co.status) && co.updated_at >= last) {
    events.push({ status: co.status, stage: null, at: co.updated_at, label: ORG_STATUS_META[co.status]?.label ?? co.status, detail: co.last_error_class ?? undefined })
  }
  return events.sort((a, b) => a.at.localeCompare(b.at))
}
