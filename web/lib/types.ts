/**
 * Domain types for the BizHack console.
 *
 * Field names are snake_case and mirror the SQL columns of the pipeline's Postgres schema
 * (db/migrations: plain SQL that runs on any PostgreSQL 16+), so rows map 1:1.
 * Enum unions mirror the CHECK constraints. Timestamps are ISO-8601 strings (timestamptz), plain
 * dates are "YYYY-MM-DD" strings, numeric(…) columns are numbers (USD).
 * Types that do not exist as a table (aggregates, inputs, pages) are marked "view model".
 *
 * Country codes, ICP keys and persona keys are generated from the pipeline YAML
 * (scripts/gen-seeds.mjs → lib/seed/generated/keys.ts), so they cannot drift from the workers.
 */

import { COUNTRY_CODES, ICP_KEYS, PERSONA_KEYS } from "@/lib/seed/generated/keys"

/* -------------------------------------------------------------------------------------------- */
/* Enums                                                                                         */
/* -------------------------------------------------------------------------------------------- */

export { COUNTRY_CODES, ICP_KEYS, PERSONA_KEYS }
export type CountryCode = (typeof COUNTRY_CODES)[number]

/** ISO 15924 script codes. SQL org.script currently allows Cyrl | Latn | mixed; Grek is needed for GR. */
export type ScriptCode = "Cyrl" | "Latn" | "Grek"
export type OrgScript = ScriptCode | "mixed"

export const CAMPAIGN_STATUSES = [
  "draft",
  "approved",
  "running",
  "paused",
  "budget_blocked",
  "exhausted",
  "done",
] as const
export type CampaignStatus = (typeof CAMPAIGN_STATUSES)[number]

/** campaign_org.status — the per-org state machine. */
export const ORG_STATUSES = [
  "candidate",
  "released",
  "fetching",
  "fetched",
  "prefiltered",
  "qualifying",
  "qualified",
  "rejected",
  "uncertain",
  "parked",
  "social_pending",
  "people_pending",
  "email_pending",
  "lead_ready",
  "no_contact",
  "failed",
] as const
export type OrgStatus = (typeof ORG_STATUSES)[number]

export const CONTACT_TIERS = ["A1", "A2", "B1", "B2", "C", "D"] as const
export type ContactTier = (typeof CONTACT_TIERS)[number]

export const VERDICTS = ["yes", "no", "uncertain", "no_signal"] as const
export type Verdict = (typeof VERDICTS)[number]

export type EvidenceTier = "A" | "B"
export type EvidenceChannel = "web" | "fb" | "ig" | "event" | "registry"

export const LINKEDIN_MODES = ["xray", "apify", "off"] as const
export type LinkedInMode = (typeof LINKEDIN_MODES)[number]

export type LeadUnit = "org" | "person"

export const LEAD_STATUSES = ["ready", "exported", "in_outreach", "replied", "suppressed", "expired"] as const
export type LeadStatus = (typeof LEAD_STATUSES)[number]

export const QA_STATUSES = ["pending", "pass", "fail", "skipped"] as const
export type QaStatus = (typeof QA_STATUSES)[number]

/** org.icp_class. ICP definitions may also be "mixed" (public and private members). */
export type IcpClass = "public" | "ngo_club" | "private"
export type OrgKind = "legal_entity" | "location"
export type OrgLifecycle = "active" | "closed" | "parked"
export type PrefilterBand = "strong" | "weak" | "none"
export type RoleTier = "T1" | "T2" | "T3"

export type PersonSourceType =
  | "registry"
  | "org_site"
  | "org_pdf"
  | "org_social"
  | "linkedin_xray"
  | "linkedin_apify"
  | "vendor"
  | "manual"

export type ContactChannel = "email" | "phone" | "form" | "fb_inbox" | "ig_dm" | "linkedin"
export type EmailClass = "personal_work" | "role" | "org_freemail" | "personal_freemail"
/** 'org_published' | 'registry' | 'org_social' | 'pattern' | 'finder[:name]' | 'vendor[:name]' */
export type ContactProvenance =
  | "org_published"
  | "registry"
  | "org_social"
  | "pattern"
  | `finder${"" | `:${string}`}`
  | `vendor${"" | `:${string}`}`
export type VerifyStatus =
  | "valid"
  | "invalid"
  | "catch_all"
  | "unknown"
  | "disposable"
  | "freemail_published"
  | "not_checked"

export type SocialPlatform = "facebook" | "instagram" | "linkedin" | "tiktok" | "youtube" | "x"
export type PageKind = "home" | "events" | "about" | "contact" | "team" | "pdf_plan" | "other"
export type RenderMode = "http" | "playwright" | "cf_browser" | "jina"

export type ManualTaskKind = "call" | "linkedin" | "form" | "fb_inbox" | "ig_dm" | "research"
export type ManualTaskStatus = "open" | "in_progress" | "done" | "skipped"

export type ProviderCallStatus = "ok" | "error" | "fallback" | "budget_blocked"
export type CircuitState = "closed" | "open" | "half_open"
export type Residency = "eu" | "us" | "cn" | "mixed"
export type TosClass = "official" | "licensed" | "scraping_grey"
export type ModelEndpoint = "openrouter" | "google_byok" | "vertex_eu" | "mistral_eu"
export type ReasoningLevel = "off" | "low" | "medium" | "high"

/** provider_call.stage values written by the pipeline (spend is reported per stage). */
export const PIPELINE_STAGES = [
  "compile",
  "discovery",
  "crawl",
  "prefilter",
  "qualify",
  "social",
  "people",
  "email",
] as const
export type PipelineStage = (typeof PIPELINE_STAGES)[number]

/** provider_route.capability values (PLAN.md "Provider gateway"). */
export type Capability =
  | "discovery"
  | "registry"
  | "fetch"
  | "render"
  | "serp"
  | "social_profile"
  | "social_events"
  | "person_source"
  | "linkedin"
  | "email_verify"
  | "email_find"
  | "llm"

/** Keys of lexicons/icp_nace.yaml. */
export type IcpKey = (typeof ICP_KEYS)[number]

/** Keys of lexicons/personas.yaml (union over every country pack). */
export type PersonaKey = (typeof PERSONA_KEYS)[number]

/* -------------------------------------------------------------------------------------------- */
/* Reference data (country packs, ICPs, personas)                                                */
/* -------------------------------------------------------------------------------------------- */

export interface LanguagePack {
  /** BCP-47 language subtag, e.g. "sr", "mk", "el", "sq", "cnr". */
  code: string
  name: string
  scripts: ScriptCode[]
}

export interface CountryPack {
  code: CountryCode
  name: string
  /** Native name in the main script (countries.yaml name.native). */
  name_local: string
  /** Other native spellings / scripts (name.native_alt). */
  name_alt: string[]
  flag: string
  /** Main language first, then minority / regional languages that matter for discovery. */
  languages: LanguagePack[]
  /** Scripts in use, main script first (ISO 15924). */
  scripts: ScriptCode[]
  /** Script most public institutions publish in (= scripts[0]). */
  primary_script: ScriptCode
  tlds: string[]
  phone_prefix: string
  /** Lexicon groups the prefilter uses (lexicons/conditions/*.yaml country_groups). */
  lexicon_groups: string[]
  /** Key into lexicons/personas.yaml countries. */
  persona_pack: string
  /** seeded = hand-reviewed lexicon + persona pack exists; draft = compiled by the LLM only. */
  pack_status: "seeded" | "draft"
  /** Registry / open-data source names (countries.yaml registry_sources[].name). */
  registries: string[]
  /** org_identifier.scheme values used for this country (HR_OIB, RS_MB, …). */
  id_schemes: string[]
  /** Display time zone for the country. */
  time_zone: string
  /** S1 discovery areas (countries.yaml areas), largest first. */
  areas: CountryArea[]
}

/** A city / municipality of a country pack (countries.yaml areas[]). */
export interface CountryArea {
  /** Stable snake_case id, e.g. "novi_sad". */
  key: string
  en: string
  /** Main language, main script ("Нови Сад"). */
  native: string
  /** Latin form ("Novi Sad"): what the console stores in campaign.areas. */
  latn: string
  /** Other scripts / minority-language names ("Újvidék"). */
  alt: string[]
}

export interface IcpDef {
  key: IcpKey
  label: string
  short_label: string
  icp_class: IcpClass | "mixed"
  nace: string[]
  osm_tags: string[]
  dataforseo_categories: string[]
  overture_categories: string[]
  name_terms: string[]
  notes?: string
  /** National activity codes per country (BG KID, GR KAD, RO CAEN), all versions merged. */
  national_codes?: Partial<Record<CountryCode, { scheme: string; codes: string[] }>>
}

export interface PersonaDef {
  key: PersonaKey
  label: string
  /** Headline tier (the one most country packs use). */
  tier: RoleTier
  /** Tier per country pack, where it differs from pack to pack. */
  tiers: Partial<Record<CountryCode, RoleTier>>
  description?: string
  /** Localised titles per country pack (lexicons/personas.yaml); absent = not used in that pack. */
  titles: Partial<Record<CountryCode, string[]>>
}

/* -------------------------------------------------------------------------------------------- */
/* Campaigns                                                                                     */
/* -------------------------------------------------------------------------------------------- */

/** campaign.levers jsonb. */
export interface CampaignLevers {
  /** S8: buy FB/IG evidence for orgs whose website is missing or inconclusive. */
  social_rescue?: boolean
  /** R1: reverse FB-events channel (Apify events actor over lexicon × cities). */
  reverse_fb_events?: boolean
  /** S3: ticket/venue portals and JSON-LD events as free priors. */
  ticket_portals?: boolean
  /** Qualify on registry text (HR Registar udruga goals, RS APR NGO areas). */
  registry_text?: boolean
  /** Allow stronger-model escalation for UNCERTAIN verdicts (<= 15%). */
  llm_escalation?: boolean
}

export const LEVER_KEYS = [
  "social_rescue",
  "reverse_fb_events",
  "ticket_portals",
  "registry_text",
  "llm_escalation",
] as const satisfies readonly (keyof CampaignLevers)[]

/** Row of `campaign`. */
export interface Campaign {
  id: string
  name: string
  country: CountryCode
  icp_keys: IcpKey[]
  condition_text: string
  condition_key: string | null
  /** campaign.personas jsonb array — persona keys. */
  personas: PersonaKey[]
  persona_pack_id: string | null
  lead_target: number
  lead_unit: LeadUnit
  min_contact_tier: ContactTier | null
  budget_usd: number
  max_cpl_usd: number | null
  daily_org_cap: number | null
  recency_months: number
  linkedin_mode: LinkedInMode
  levers: CampaignLevers
  /** People the pipeline looks for per qualified org (1–3, best persona first). */
  max_people_per_org: number
  /** S1 discovery areas (cities / municipalities, pack Latin names); empty = the whole country. */
  areas: string[]
  /** S1 discovery cap: at most this many places per actor run (null = no cap). */
  max_places: number | null
  /** Campaign this one was duplicated from (null = created from scratch). */
  duplicated_from: string | null
  deadline: string | null
  status: CampaignStatus
  current_spec_version: number | null
  created_by: string | null
  approved_by: string | null
  approved_at: string | null
  created_at: string
  updated_at: string
}

/** View model: campaign + headline numbers for lists and headers. */
export interface CampaignStats {
  orgs_total: number
  orgs_released: number
  orgs_qualified: number
  orgs_rejected: number
  orgs_in_flight: number
  leads_total: number
  /** Leads that count toward lead_target (one per org when lead_unit = 'org'). */
  leads_counted: number
  spend_usd: number
  /** spend_usd / leads_counted, null when there are no counted leads. */
  cost_per_lead_usd: number | null
  /** leads_counted / lead_target, 0..1 (can exceed 1). */
  progress: number
  /** budget used, 0..1 (can exceed 1). */
  budget_used: number
  last_activity_at: string | null
  /** Pipeline commands of this campaign that are still pending or running (outbox). */
  commands_pending: number
  /** Most recent pipeline command (null = none yet). */
  last_command_kind: CommandKind | null
  last_command_status: CommandStatus | null
}

export interface CampaignSummary extends Campaign {
  stats: CampaignStats
}

/** Input of the campaign wizard (createCampaign / compileSpecPreview). */
export interface CampaignInput {
  name: string
  country: CountryCode
  icp_keys: IcpKey[]
  condition_text: string
  personas: PersonaKey[]
  lead_target: number
  lead_unit?: LeadUnit
  min_contact_tier?: ContactTier | null
  budget_usd: number
  max_cpl_usd?: number | null
  recency_months: number
  linkedin_mode: LinkedInMode
  levers: CampaignLevers
  /** 1–3; defaults to 2. */
  max_people_per_org?: number
  /** S1 discovery areas (cities from the country pack, or typed names); empty = whole country. */
  areas?: string[]
  /** S1 discovery cap per actor run (null = no cap). */
  max_places?: number | null
  /** Set when the wizard was opened with ?from=<campaign id>. */
  duplicated_from?: string | null
  deadline?: string | null
}

/* -------------------------------------------------------------------------------------------- */
/* Pipeline commands (outbox table `command`)                                                    */
/* -------------------------------------------------------------------------------------------- */

export const COMMAND_KINDS = [
  "campaign.compile",
  "campaign.start",
  "campaign.pause",
  "campaign.resume",
  "campaign.release",
  "campaign.cancel",
  "org.rerun_stage",
] as const
export type CommandKind = (typeof COMMAND_KINDS)[number]
export type CommandStatus = "pending" | "running" | "done" | "failed"

/** Row of `command`: a console request the pipeline worker executes (`bizhack worker commands`). */
export interface PipelineCommand {
  id: string
  kind: CommandKind
  campaign_id: string
  org_id: string | null
  payload: Record<string, unknown>
  status: CommandStatus
  attempts: number
  error: string | null
  result: Record<string, unknown> | null
  created_by: string | null
  created_at: string
  started_at: string | null
  finished_at: string | null
}

/** Result of a campaign mutation: the campaign row, plus the pipeline command it queued (if any). */
export type CampaignChange = Campaign & { command: PipelineCommand | null }

export interface IcpMappingEntry {
  label: string
  nace: string[]
  osm_tags: string[]
  dataforseo_categories: string[]
  overture_categories: string[]
  name_terms: string[]
  registry_selectors: string[]
}

export interface LexiconTerms {
  aud: string[]
  act: string[]
  strong: string[]
  neg: string[]
}

export interface SpecLexicon {
  key: string
  version: number
  description: string
  window_tokens: number
  groups: string[]
  /** Preview subset of terms per role (local scripts, as compiled). */
  terms: LexiconTerms
  term_count: number
}

export interface SpecRubric {
  condition_text: string
  recency_months: number
  yes_requires: string[]
  no_requires: string[]
  uncertain_when: string[]
  examples: { label: Verdict; text: string; text_en: string }[]
}

export interface PersonaMapEntry {
  label: string
  tier: RoleTier
  titles: string[]
}

export interface SpecFeasibility {
  universe_size: number
  by_icp: { icp_key: IcpKey; count: number }[]
  with_website_share: number
  est_qualified_rate: { low: number; high: number }
  est_max_leads: { low: number; high: number }
  est_cost_usd: { low: number; high: number }
  est_cost_per_lead_usd: { low: number; high: number }
  lead_target_feasible: boolean
  warnings: string[]
  /** Suggested expansions when the universe is too small for the target. */
  expansions: string[]
}

/** Row of `campaign_spec` (jsonb columns typed for the UI). */
export interface CampaignSpec {
  id: string
  campaign_id: string
  version: number
  icp_mapping: Partial<Record<IcpKey, IcpMappingEntry>>
  lexicon: SpecLexicon
  rubric: SpecRubric
  persona_map: Partial<Record<PersonaKey, PersonaMapEntry>>
  prior_weights: Record<string, number>
  signal_queries: string[]
  feasibility: SpecFeasibility
  compiled_by: string | null
  created_at: string
  approved_at: string | null
  approved_by: string | null
}

/** View model: the compiled spec before a campaign exists (wizard preview). */
export type CampaignSpecPreview = Omit<
  CampaignSpec,
  "id" | "campaign_id" | "version" | "created_at" | "approved_at" | "approved_by"
> & { est_compile_cost_usd: number }

/** View model: a campaign activity feed entry. */
export interface ActivityEvent {
  id: string
  campaign_id: string
  at: string
  kind:
    | "created"
    | "spec_compiled"
    | "approved"
    | "started"
    | "paused"
    | "resumed"
    | "wave_released"
    | "budget_alert"
    | "budget_blocked"
    | "exhausted"
    | "completed"
    | "leads_ready"
    | "qa_sample"
    | "error_spike"
  title: string
  detail?: string
  actor?: string
}

/* -------------------------------------------------------------------------------------------- */
/* Funnel, spend, tiers                                                                          */
/* -------------------------------------------------------------------------------------------- */

/** Row of view `v_campaign_funnel`. */
export interface CampaignFunnelRow {
  campaign_id: string
  status: OrgStatus
  n_orgs: number
  cost_usd: number
  last_change_at: string | null
}

/** View model: cumulative funnel stages (each stage counts orgs that reached it). */
export interface FunnelStage {
  key: "universe" | "released" | "fetched" | "prefiltered" | "qualified" | "people_found" | "lead_ready"
  label: string
  count: number
}

export interface CampaignFunnel {
  campaign_id: string
  by_status: CampaignFunnelRow[]
  stages: FunnelStage[]
  /** Projection based on throughput so far; null when not running. */
  eta: { leads_per_day: number; days_to_target: number | null } | null
}

/** Row of view `v_campaign_spend`. */
export interface CampaignSpendRow {
  campaign_id: string
  provider: string
  stage: PipelineStage
  n_calls: number
  n_cache_hits: number
  n_errors: number
  est_usd: number
  actual_usd: number | null
  spend_usd: number
  first_call_at: string
  last_call_at: string
}

export interface SpendByStage {
  stage: PipelineStage
  n_calls: number
  spend_usd: number
}

export interface SpendByProvider {
  provider: string
  n_calls: number
  n_cache_hits: number
  n_errors: number
  spend_usd: number
  /** spend_usd / billable calls. */
  unit_cost_usd: number | null
}

export interface SpendByDay {
  /** YYYY-MM-DD */
  date: string
  spend_usd: number
  by_stage: Partial<Record<PipelineStage, number>>
}

export interface CampaignSpend {
  campaign_id: string
  total_usd: number
  budget_usd: number
  by_stage: SpendByStage[]
  by_provider: SpendByProvider[]
  by_day: SpendByDay[]
  rows: CampaignSpendRow[]
}

export interface TierBreakdownRow {
  tier: ContactTier
  n_leads: number
  n_counted: number
  share: number
  /** Attributed spend / leads of this tier; null when there are none. */
  cost_per_lead_usd: number | null
}

export interface TierBreakdown {
  campaign_id: string | null
  total_leads: number
  rows: TierBreakdownRow[]
}

/** View model: workspace-wide spend (settings → budgets). */
/** Spend per gateway adapter (several adapters can share one provider, e.g. Apify actors). */
export interface SpendByAdapter extends SpendByProvider {
  adapter: string
}

export interface SpendOverview {
  days: number
  total_usd: number
  month_to_date_usd: number
  by_provider: SpendByProvider[]
  by_adapter: SpendByAdapter[]
  by_day: SpendByDay[]
  by_campaign: { campaign_id: string; name: string; status: CampaignStatus; budget_usd: number; spend_usd: number }[]
}

/* -------------------------------------------------------------------------------------------- */
/* Orgs, evidence, people, contacts                                                              */
/* -------------------------------------------------------------------------------------------- */

/** Row of `org` (geometry and match keys omitted). */
export interface Org {
  id: string
  country: CountryCode
  org_kind: OrgKind
  parent_org_id: string | null
  icp_class: IcpClass | null
  icp_types: IcpKey[]
  name_orig: string
  script: OrgScript | null
  name_latn: string | null
  legal_form: string | null
  nace: string[]
  municipality: string | null
  city: string | null
  address: string | null
  lat: number | null
  lng: number | null
  website_url: string | null
  website_domain: string | null
  has_own_domain: boolean | null
  phones_e164: string[]
  status: OrgLifecycle
  first_seen: string
  refreshed_at: string | null
  created_at: string
  updated_at: string
}

export interface OrgIdentifier {
  scheme: string
  value: string
}

/** Row of `campaign_org` + campaign name (view model). */
export interface CampaignOrg {
  id: string
  campaign_id: string
  campaign_name: string
  org_id: string
  status: OrgStatus
  p_qual: number | null
  p_contact: number | null
  est_cost_usd: number | null
  priority: number
  wave_no: number | null
  prefilter_band: PrefilterBand | null
  verdict_id: string | null
  verdict: Verdict | null
  confidence: number | null
  cost_usd: number
  attempts: number
  last_error_class: string | null
  released_at: string | null
  created_at: string
  updated_at: string
}

/** A social profile link as shown in lists (subset of SocialProfile). */
export interface SocialLink {
  platform: SocialPlatform
  handle: string
  url: string | null
}

/** View model: org list row. */
export interface OrgRow {
  id: string
  name_orig: string
  name_latn: string | null
  script: OrgScript | null
  country: CountryCode
  icp_class: IcpClass | null
  icp_types: IcpKey[]
  city: string | null
  municipality: string | null
  website_url: string | null
  website_domain: string | null
  has_own_domain: boolean | null
  lifecycle: OrgLifecycle
  /** Membership in the filtered campaign, or the most recently updated one. */
  campaign_org: CampaignOrg | null
  n_campaigns: number
  /** Leads at the org (within the filtered campaign, when one is set). */
  n_leads: number
  best_tier: ContactTier | null
  /** Matched social profiles. */
  socials: SocialLink[]
  /** Registry and source identifiers (org_identifier). */
  identifiers: OrgIdentifier[]
  /** Evidence quotes behind the verdict of `campaign_org` (0 when there is no verdict). */
  evidence_count: number
  updated_at: string
}

/** Row of `evidence`. */
export interface Evidence {
  id: string
  verdict_id: string
  channel: EvidenceChannel
  url: string
  /** Verbatim quote in the source language/script. */
  quote_orig: string
  quote_en: string | null
  /** BCP-47 tag of quote_orig (view model; derived from page.lang). */
  lang: string | null
  event_date: string | null
  verified: boolean
  rank: number
  created_at: string
}

/** Row of `verdict` + its evidence. */
export interface VerdictRecord {
  id: string
  org_id: string
  condition_key: string
  prompt_version: string
  model_id: string | null
  verdict: Verdict
  evidence_tier: EvidenceTier | null
  confidence: number | null
  audience: string[]
  event_types: string[]
  last_event_date: string | null
  coverage_months: number | null
  rationale: string | null
  escalated: boolean
  tokens_in: number | null
  tokens_out: number | null
  cost_usd: number
  created_at: string
  evidence: Evidence[]
}

/** Row of `social_profile`. */
export interface SocialProfile {
  id: string
  org_id: string | null
  platform: SocialPlatform
  handle: string
  url: string | null
  match_method: string | null
  match_score: number | null
  followers: number | null
  last_post_at: string | null
  fetched_at: string | null
}

/** Row of `person`. */
export interface Person {
  id: string
  org_id: string
  campaign_id: string | null
  full_name: string
  name_latn: string | null
  role_raw: string | null
  role_norm: string | null
  persona_key: PersonaKey | null
  role_tier: RoleTier | null
  source_type: PersonSourceType
  source_url: string | null
  linkedin_url: string | null
  first_seen: string
  last_confirmed: string | null
  stale_flag: boolean
}

/** Row of `contact_point`. */
export interface ContactPoint {
  id: string
  org_id: string
  person_id: string | null
  channel: ContactChannel
  value: string
  email_class: EmailClass | null
  provenance: ContactProvenance
  source_url: string | null
  excerpt: string | null
  observed_at: string
  verify_status: VerifyStatus
  verifier: string | null
  verified_at: string | null
  tier: ContactTier | null
}

/** Row of `page` (crawl log; storage keys omitted). */
export interface CrawledPage {
  id: string
  org_id: string | null
  url_canonical: string
  kind: PageKind
  http_status: number | null
  script: OrgScript | null
  lang: string | null
  render_mode: RenderMode
  text_len: number | null
  fetched_at: string
}

/** View model: one step of an org's pipeline timeline within a campaign. */
export interface StageEvent {
  status: OrgStatus
  stage: PipelineStage | null
  at: string
  label: string
  detail?: string
  cost_usd?: number
  provider?: string
}

/** View model: provider spend for one org. */
export interface OrgCost {
  stage: PipelineStage
  provider: string
  n_calls: number
  spend_usd: number
}

export interface OrgDetail {
  org: Org
  identifiers: OrgIdentifier[]
  memberships: CampaignOrg[]
  /** Membership the timeline/verdict refer to (requested campaign or latest). */
  campaign_org: CampaignOrg | null
  timeline: StageEvent[]
  verdict: VerdictRecord | null
  socials: SocialProfile[]
  people: Person[]
  contacts: ContactPoint[]
  pages: CrawledPage[]
  costs: OrgCost[]
  leads: LeadRow[]
}

/* -------------------------------------------------------------------------------------------- */
/* Leads                                                                                         */
/* -------------------------------------------------------------------------------------------- */

/** Row of view `v_lead_export` + campaign name. */
export interface LeadRow {
  lead_id: string
  campaign_id: string
  campaign_name: string
  org_id: string
  person_id: string | null
  tier: ContactTier
  persona_key: PersonaKey | null
  score: number | null
  counted: boolean
  qa_status: QaStatus
  lead_status: LeadStatus
  exported_at: string | null
  created_at: string
  org_name: string
  org_name_latn: string | null
  country: CountryCode
  icp_class: IcpClass | null
  municipality: string | null
  city: string | null
  website_url: string | null
  website_domain: string | null
  person_name: string | null
  person_role_raw: string | null
  person_role: string | null
  person_role_tier: RoleTier | null
  person_linkedin_url: string | null
  person_source_url: string | null
  person_last_confirmed: string | null
  contact_channel: ContactChannel | null
  contact_value: string | null
  email_class: EmailClass | null
  contact_verify_status: VerifyStatus | null
  contact_provenance: ContactProvenance | null
  contact_source_url: string | null
  verdict_id: string | null
  verdict: Verdict | null
  evidence_tier: EvidenceTier | null
  confidence: number | null
  last_event_date: string | null
  evidence_quote: string | null
  evidence_quote_en: string | null
  evidence_url: string | null
  evidence_date: string | null
  evidence_verified: boolean | null
  /** Evidence quotes behind the verdict (0 when there is no verdict). */
  evidence_count: number
  /** Best phone in E.164: the person's own, else the org's first published number. */
  phone: string | null
  /** org.icp_types of the lead's org. */
  icp_types: IcpKey[]
}

export interface LeadDetail {
  lead: LeadRow
  org: Org
  person: Person | null
  /** All contact points of the person (and org-level ones). */
  contacts: ContactPoint[]
  verdict: VerdictRecord | null
  socials: SocialProfile[]
  campaign: CampaignSummary
  /** Other leads at the same org (other personas). */
  siblings: LeadRow[]
}

/* -------------------------------------------------------------------------------------------- */
/* Routing (settings)                                                                            */
/* -------------------------------------------------------------------------------------------- */

/** Row of `provider_route`. */
export interface ProviderRoute {
  id: string
  capability: Capability
  purpose: string
  country: CountryCode | null
  rank: number
  provider: string
  adapter: string
  params: Record<string, unknown>
  enabled: boolean
  circuit_state: CircuitState
  circuit_until: string | null
  daily_cap_usd: number | null
  residency: Residency | null
  pii_allowed: boolean
  tos_class: TosClass | null
  /** Why the route is disabled or what it is for (routes.yaml `note`). */
  note: string | null
  created_at: string
  updated_at: string
}

export type ProviderRoutePatch = Partial<
  Pick<ProviderRoute, "enabled" | "rank" | "daily_cap_usd" | "params" | "circuit_state" | "pii_allowed">
>

/** Row of `model_route`. */
export interface ModelRoute {
  id: string
  purpose: string
  rank: number
  endpoint: ModelEndpoint
  model_id: string
  provider_params: Record<string, unknown>
  reasoning: ReasoningLevel
  max_tokens: number | null
  price_in_per_mtok: number | null
  price_out_per_mtok: number | null
  prompt_version: string | null
  /** eval_run that last scored this route (null = never evaluated). */
  eval_run_id: string | null
  /** Headline of that eval run (view model, from eval_run.metrics). */
  last_eval: ModelRouteEval | null
  enabled: boolean
  /** routes.yaml `note`. */
  note: string | null
  created_at: string
  updated_at: string
}

/** View model: the latest eval run of a model route (monthly ~$5 eval, PLAN.md "LLM routes"). */
export interface ModelRouteEval {
  run_id: string
  /** Headline score 0..1 (e.g. verdict F1 for qualify, field accuracy for extraction). */
  score: number
  /** What `score` measures, e.g. "verdict F1". */
  metric: string
  /** eval_run.passed: met the route's acceptance bar (null = no bar set). */
  passed: boolean | null
  n_items: number
  cost_usd: number
  finished_at: string
}

export type ModelRoutePatch = Partial<Pick<ModelRoute, "enabled" | "rank" | "reasoning" | "max_tokens">>

/** View model: workspace settings (settings → general). */
export interface AppSettings {
  workspace_name: string
  default_country: CountryCode
  default_recency_months: number
  default_linkedin_mode: LinkedInMode
  monthly_budget_usd: number
  /** Pre-fills the budget step of the campaign wizard (USD). */
  default_campaign_budget_usd: number
  /** Alert when a campaign reaches this share of its budget (0..1). */
  budget_alert_threshold: number
  qa_sample_rate: number
  qa_min_precision: number
}

/* -------------------------------------------------------------------------------------------- */
/* Universe estimate, search, paging                                                             */
/* -------------------------------------------------------------------------------------------- */

export interface UniverseEstimate {
  country: CountryCode
  icp_keys: IcpKey[]
  total: number
  by_icp: {
    icp_key: IcpKey
    count: number
    /** Share of the count by discovery source. */
    sources: { registry: number; maps: number; osm: number }
  }[]
  with_website_share: number
  est_qualified_rate: { low: number; high: number }
  est_max_leads: { low: number; high: number }
  est_cost_per_1k_orgs_usd: { low: number; high: number }
  notes: string[]
}

export type SearchResultType = "campaign" | "org" | "lead"

export interface SearchResult {
  type: SearchResultType
  id: string
  title: string
  subtitle: string | null
  country: CountryCode | null
  href: string
}

export interface PageRequest {
  /** 1-based. */
  page: number
  page_size: number
}

export interface Paginated<T> {
  items: T[]
  total: number
  page: number
  page_size: number
  page_count: number
}

export type SortDir = "asc" | "desc"

export interface LeadFilters {
  campaign_id?: string
  country?: CountryCode[]
  tier?: ContactTier[]
  lead_status?: LeadStatus[]
  qa_status?: QaStatus[]
  persona_key?: PersonaKey[]
  counted?: boolean
  /** Org has any of these ICP types (org.icp_types overlap). */
  icp_type?: IcpKey[]
  /** true: the person has a LinkedIn URL; false: they don't (org-level leads count as false). */
  has_linkedin?: boolean
  /** Only B2 / free-mail contacts. */
  freemail_only?: boolean
  /** Free-text over org name (orig + Latin), person name, email/phone, city. Script-insensitive. */
  q?: string
}

export interface LeadSort {
  field: "created_at" | "tier" | "score" | "org_name" | "country" | "confidence" | "last_event_date"
  dir: SortDir
}

export interface OrgFilters {
  campaign_id?: string
  country?: CountryCode[]
  icp_type?: IcpKey[]
  /** campaign_org.status (membership in campaign_id, or any campaign). */
  status?: OrgStatus[]
  verdict?: Verdict[]
  prefilter_band?: PrefilterBand[]
  has_website?: boolean
  /** Only orgs that have at least one lead. */
  has_leads?: boolean
  q?: string
}

export interface OrgSort {
  field: "name" | "country" | "updated_at" | "status" | "confidence" | "cost_usd" | "p_qual"
  dir: SortDir
}

/* -------------------------------------------------------------------------------------------- */
/* Raw rows used by data sources (not usually rendered directly)                                 */
/* -------------------------------------------------------------------------------------------- */

/** Row of `lead`. */
export interface Lead {
  id: string
  campaign_id: string
  org_id: string
  person_id: string | null
  best_contact_id: string | null
  tier: ContactTier
  persona_key: PersonaKey | null
  score: number | null
  counted: boolean
  count_reason: string | null
  qa_status: QaStatus
  qa_reason: string | null
  status: LeadStatus
  exported_at: string | null
  created_at: string
  updated_at: string
}

/** Row of `provider_call` (the cost ledger). */
export interface ProviderCall {
  id: string
  ts: string
  provider: string
  adapter: string
  adapter_version: string
  capability: Capability
  purpose: string
  campaign_id: string | null
  org_id: string | null
  stage: PipelineStage | null
  units: number
  unit_type: string
  est_usd: number
  actual_usd: number | null
  cache_hit: boolean
  status: ProviderCallStatus
  error_class: string | null
  latency_ms: number
}

/** View model: a ledger row with the org it was spent on (Activity → Provider calls). */
export interface ProviderCallRow extends ProviderCall {
  org_name: string | null
  org_name_latn: string | null
}

export interface ProviderCallFilters {
  stage?: PipelineStage[]
  provider?: string[]
  adapter?: string[]
  status?: ProviderCallStatus[]
  cache_hit?: boolean
}

/* -------------------------------------------------------------------------------------------- */
/* Manual queue                                                                                  */
/* -------------------------------------------------------------------------------------------- */

export const MANUAL_TASK_KINDS = ["call", "linkedin", "form", "fb_inbox", "ig_dm", "research"] as const satisfies readonly ManualTaskKind[]
export const MANUAL_TASK_STATUSES = ["open", "in_progress", "done", "skipped"] as const satisfies readonly ManualTaskStatus[]

/** Row of `manual_task` (LinkedIn / manual queue). */
export interface ManualTask {
  id: string
  kind: ManualTaskKind
  status: ManualTaskStatus
  campaign_id: string | null
  org_id: string | null
  lead_id: string | null
  person_id: string | null
  /** Inputs for the human: X-ray query URLs, phone, profile URL, call-script variables. */
  payload: Record<string, unknown>
  script: string | null
  outcome: string | null
  assigned_to: string | null
  done_by: string | null
  done_at: string | null
  created_at: string
  updated_at: string
}

/** View model: a manual task joined with its campaign, org, person and lead. */
export interface ManualTaskRow extends ManualTask {
  campaign_name: string | null
  org_name: string | null
  org_name_latn: string | null
  country: CountryCode | null
  person_name: string | null
  person_name_latn: string | null
  person_role: string | null
  tier: ContactTier | null
  /** Person profile, or payload.linkedin_url. */
  linkedin_url: string | null
  /** Best phone (payload.phone, the person's, then the org's). */
  phone: string | null
  website_url: string | null
}

export interface ManualTaskFilters {
  campaign_id?: string
  kind?: ManualTaskKind[]
  status?: ManualTaskStatus[]
  lead_id?: string[]
  /** Free text over org (orig + Latin), person and outcome. Script-insensitive. */
  q?: string
}

/** One task to create. At least one of campaign_id, org_id, lead_id is required. */
export interface ManualTaskInput {
  kind: ManualTaskKind
  campaign_id?: string | null
  org_id?: string | null
  lead_id?: string | null
  person_id?: string | null
  payload?: Record<string, unknown>
  script?: string | null
}

export interface ManualTaskPatch {
  status?: ManualTaskStatus
  outcome?: string | null
  assigned_to?: string | null
}

/** Result of a bulk mutation over ids. */
export interface BulkResult {
  updated: number
  /** Ids that do not exist (ignored). */
  missing: string[]
}
