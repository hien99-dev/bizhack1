import { getCountry } from "@/lib/countries"
import { CONTENT, ICP_PERSONAS, ICP_THEMES, NEGATIVE_THEMES, type CountryContent, type Quote } from "@/lib/data/mock-content"
import { compileSpec } from "@/lib/data/mock-spec"
import { getIcp } from "@/lib/seed/icps"
import { getPersona } from "@/lib/seed/personas"
import { MODEL_ROUTE_SEEDS, PROVIDER_ROUTE_SEEDS } from "@/lib/seed/routes"
import { compareTiers } from "@/lib/tiers"
import { detectScript, foldForMatch, transliterate } from "@/lib/translit"
import type {
  ActivityEvent,
  AppSettings,
  Campaign,
  CampaignLevers,
  CampaignOrg,
  CampaignSpec,
  CampaignStatus,
  Capability,
  ContactPoint,
  ContactTier,
  CountryCode,
  CrawledPage,
  Evidence,
  IcpClass,
  IcpKey,
  Lead,
  LeadStatus,
  LinkedInMode,
  ModelRoute,
  Org,
  OrgIdentifier,
  OrgStatus,
  Person,
  PersonaKey,
  PipelineStage,
  ProviderCall,
  ProviderRoute,
  SocialProfile,
  StageEvent,
  Verdict,
  VerdictRecord,
} from "@/lib/types"

/* ============================================================================================ */
/* Store shape                                                                                   */
/* ============================================================================================ */

export interface MockDb {
  now: number
  campaigns: Campaign[]
  specs: CampaignSpec[]
  activity: ActivityEvent[]
  orgs: Org[]
  identifiers: Record<string, OrgIdentifier[]>
  campaignOrgs: CampaignOrg[]
  /** keyed by campaign_org.id */
  timelines: Record<string, StageEvent[]>
  verdicts: VerdictRecord[]
  socials: SocialProfile[]
  people: Person[]
  contacts: ContactPoint[]
  pages: CrawledPage[]
  leads: Lead[]
  calls: ProviderCall[]
  providerRoutes: ProviderRoute[]
  modelRoutes: ModelRoute[]
  settings: AppSettings
}

/* ============================================================================================ */
/* Deterministic RNG                                                                             */
/* ============================================================================================ */

export class Rng {
  private s: number
  constructor(seed: number) {
    this.s = seed >>> 0
  }
  next(): number {
    // mulberry32
    this.s = (this.s + 0x6d2b79f5) >>> 0
    let t = this.s
    t = Math.imul(t ^ (t >>> 15), t | 1)
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61)
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296
  }
  float(min: number, max: number): number {
    return min + (max - min) * this.next()
  }
  int(min: number, max: number): number {
    return Math.floor(this.float(min, max + 1))
  }
  chance(p: number): boolean {
    return this.next() < p
  }
  pick<T>(arr: readonly T[]): T {
    return arr[Math.floor(this.next() * arr.length)]
  }
  weighted<T>(entries: readonly (readonly [T, number])[]): T {
    const total = entries.reduce((s, [, w]) => s + w, 0)
    let r = this.next() * total
    for (const [v, w] of entries) {
      r -= w
      if (r <= 0) return v
    }
    return entries[entries.length - 1][0]
  }
  shuffle<T>(arr: T[]): T[] {
    for (let i = arr.length - 1; i > 0; i--) {
      const j = Math.floor(this.next() * (i + 1))
      ;[arr[i], arr[j]] = [arr[j], arr[i]]
    }
    return arr
  }
  hex(n: number): string {
    let s = ""
    for (let i = 0; i < n; i++) s += Math.floor(this.next() * 16).toString(16)
    return s
  }
  digits(n: number): string {
    let s = ""
    for (let i = 0; i < n; i++) s += Math.floor(this.next() * 10).toString()
    return s
  }
  uuid(): string {
    const h = this.hex(32)
    return `${h.slice(0, 8)}-${h.slice(8, 12)}-4${h.slice(13, 16)}-${"89ab"[Math.floor(this.next() * 4)]}${h.slice(17, 20)}-${h.slice(20, 32)}`
  }
}

/* ============================================================================================ */
/* Constants & helpers                                                                           */
/* ============================================================================================ */

const MIN = 60_000
const HOUR = 60 * MIN
const DAY = 24 * HOUR

const SEED = 20261125

function slug(s: string): string {
  return foldForMatch(s)
    .replace(/[^a-z0-9\s-]/g, "")
    .trim()
    .replace(/\s+/g, "-")
}

function latin(s: string, content: CountryContent): string {
  if (!content.translit) return s
  return /[Ͱ-ϿЀ-ӿἀ-῿]/.test(s) ? transliterate(s, content.translit) : s
}

function round6(n: number): number {
  return Math.round(n * 1e6) / 1e6
}

const TIER_SCORE: Record<ContactTier, number> = { A1: 0.95, A2: 0.88, B1: 0.8, B2: 0.7, C: 0.6, D: 0.45 }

const THEME_FACTS: Record<string, { audience: string[]; event_types: string[]; rationale: string }> = {
  workshop: { audience: ["children"], event_types: ["workshop"], rationale: "Recurring creative workshops for children with an age range and schedule" },
  story: { audience: ["children"], event_types: ["story_hour"], rationale: "Weekly story hour for pre-school children run by the org" },
  show: { audience: ["children"], event_types: ["puppet_show"], rationale: "Puppet show for young children hosted by the org" },
  birthday: { audience: ["children", "families"], event_types: ["birthday_party"], rationale: "Org organises children's birthday parties with animators" },
  family_day: { audience: ["children", "families"], event_types: ["family_day", "workshop"], rationale: "Family day with workshops for children and parents" },
  kids_club: { audience: ["children", "families"], event_types: ["kids_club"], rationale: "Daily mini club with an animation programme for children" },
  camp: { audience: ["children"], event_types: ["summer_camp"], rationale: "Summer day camp for primary-school children" },
  mall_event: { audience: ["children", "families"], event_types: ["mall_event"], rationale: "Kids' weekend programme organised by the centre" },
}

/* ============================================================================================ */
/* Campaign plans                                                                                */
/* ============================================================================================ */

interface CampaignPlan {
  name: string
  country: CountryCode
  icp_keys: IcpKey[]
  condition_text: string
  personas: PersonaKey[]
  lead_target: number
  budget_usd: number
  recency_months: number
  linkedin_mode: LinkedInMode
  levers: CampaignLevers
  status: CampaignStatus
  min_contact_tier?: ContactTier | null
  max_cpl_usd?: number | null
  daily_org_cap?: number | null
  createdAgo: number
  approvedAgo: number | null
  runStartAgo: number | null
  /** null while running. */
  runEndAgo: number | null
  statusCounts: Partial<Record<OrgStatus, number>>
  tierWeights: [ContactTier, number][]
  leadStatusWeights: [LeadStatus, number][]
  /** Set budget just under the spend after generation (budget_blocked). */
  budgetFromSpend?: boolean
  createdBy: string
  /** S1 discovery areas (pack Latin names); empty = whole country. */
  areas?: string[]
  max_places?: number | null
}

const CONDITION_KIDS = "Runs events or activities for kids or families (workshops, shows, story hours, camps, family days)"

const PLANS: CampaignPlan[] = [
  {
    name: "Serbia · Cultural institutions with kids' programmes",
    country: "RS",
    areas: ["Beograd", "Novi Sad", "Niš"],
    max_places: 500,
    icp_keys: ["museum", "cultural_centre", "library"],
    condition_text: CONDITION_KIDS,
    personas: ["head", "program_events", "museum_educator", "children_librarian"],
    lead_target: 60,
    budget_usd: 15,
    recency_months: 12,
    linkedin_mode: "xray",
    levers: { social_rescue: true, ticket_portals: true, llm_escalation: true },
    status: "running",
    createdAgo: 16 * DAY,
    approvedAgo: 15 * DAY + 3 * HOUR,
    runStartAgo: 15 * DAY,
    runEndAgo: null,
    statusCounts: {
      lead_ready: 34, qualified: 3, people_pending: 3, email_pending: 2, social_pending: 3, qualifying: 3,
      fetching: 2, fetched: 1, prefiltered: 2, released: 6, candidate: 14, rejected: 15, uncertain: 4, no_contact: 2, failed: 1,
    },
    tierWeights: [["A1", 12], ["A2", 14], ["B1", 32], ["B2", 14], ["C", 12], ["D", 16]],
    leadStatusWeights: [["ready", 84], ["exported", 12], ["in_outreach", 4]],
    createdBy: "Ana K.",
  },
  {
    name: "Croatia · Libraries & museums, family programmes",
    country: "HR",
    areas: ["Zagreb", "Split", "Rijeka"],
    icp_keys: ["library", "museum"],
    condition_text: CONDITION_KIDS,
    personas: ["head", "children_librarian", "museum_educator", "program_events"],
    lead_target: 30,
    budget_usd: 10,
    recency_months: 12,
    linkedin_mode: "xray",
    levers: { registry_text: true, ticket_portals: true, llm_escalation: true },
    status: "done",
    createdAgo: 46 * DAY,
    approvedAgo: 45 * DAY + 5 * HOUR,
    runStartAgo: 45 * DAY,
    runEndAgo: 33 * DAY,
    statusCounts: { lead_ready: 32, rejected: 26, uncertain: 5, no_contact: 4, failed: 2, parked: 3, candidate: 8 },
    tierWeights: [["A1", 26], ["A2", 14], ["B1", 30], ["B2", 8], ["C", 10], ["D", 12]],
    leadStatusWeights: [["exported", 55], ["in_outreach", 20], ["replied", 7], ["ready", 15], ["suppressed", 3]],
    createdBy: "Marko P.",
  },
  {
    name: "North Macedonia · Malls & play centres",
    country: "MK",
    icp_keys: ["shopping_mall", "play_centre"],
    condition_text: "Hosts kids' or family events (birthday parties, kids' weekends, workshops, shows)",
    personas: ["mall_manager", "marketing_pr", "owner", "playroom_manager"],
    lead_target: 25,
    budget_usd: 8,
    recency_months: 6,
    linkedin_mode: "apify",
    levers: { social_rescue: true },
    status: "paused",
    createdAgo: 21 * DAY,
    approvedAgo: 20 * DAY + 2 * HOUR,
    runStartAgo: 20 * DAY,
    runEndAgo: 6 * DAY,
    statusCounts: { lead_ready: 9, qualified: 1, people_pending: 1, social_pending: 2, released: 4, candidate: 8, rejected: 7, uncertain: 2, no_contact: 1 },
    tierWeights: [["A1", 5], ["A2", 8], ["B1", 22], ["B2", 35], ["C", 15], ["D", 15]],
    leadStatusWeights: [["ready", 90], ["exported", 10]],
    createdBy: "Ana K.",
  },
  {
    name: "Greece · Museums & cultural centres, family days",
    country: "GR",
    icp_keys: ["museum", "cultural_centre"],
    condition_text: CONDITION_KIDS,
    personas: ["head", "museum_educator", "program_events", "marketing_pr"],
    lead_target: 40,
    budget_usd: 20,
    recency_months: 12,
    linkedin_mode: "xray",
    levers: { social_rescue: true, llm_escalation: true },
    status: "running",
    createdAgo: 5 * DAY,
    approvedAgo: 4 * DAY + 6 * HOUR,
    runStartAgo: 4 * DAY,
    runEndAgo: null,
    statusCounts: {
      lead_ready: 5, qualified: 2, people_pending: 2, email_pending: 1, qualifying: 4, fetching: 3, fetched: 2,
      prefiltered: 3, released: 8, candidate: 13, rejected: 5, uncertain: 2,
    },
    tierWeights: [["A1", 15], ["A2", 15], ["B1", 35], ["B2", 10], ["C", 10], ["D", 15]],
    leadStatusWeights: [["ready", 100]],
    createdBy: "Elena D.",
  },
  {
    name: "Montenegro coast · Hotels with kids clubs",
    country: "ME",
    icp_keys: ["hotel"],
    condition_text: "Runs a kids club or family animation programme",
    personas: ["head", "marketing_pr", "program_events"],
    lead_target: 25,
    budget_usd: 4,
    recency_months: 12,
    linkedin_mode: "apify",
    levers: { social_rescue: true, reverse_fb_events: true },
    status: "budget_blocked",
    max_cpl_usd: 0.5,
    createdAgo: 12 * DAY,
    approvedAgo: 11 * DAY + 4 * HOUR,
    runStartAgo: 11 * DAY,
    runEndAgo: 2 * DAY,
    statusCounts: { lead_ready: 9, qualified: 2, social_pending: 2, parked: 6, candidate: 2, rejected: 6, uncertain: 2, no_contact: 1 },
    tierWeights: [["A1", 8], ["A2", 12], ["B1", 30], ["B2", 25], ["C", 10], ["D", 15]],
    leadStatusWeights: [["ready", 100]],
    budgetFromSpend: true,
    createdBy: "Marko P.",
  },
  {
    name: "Romania · Shopping malls with family events",
    country: "RO",
    icp_keys: ["shopping_mall"],
    condition_text: "Hosts kids' or family events (kids' weekends, workshops, shows, holiday programmes)",
    personas: ["mall_manager", "marketing_pr", "program_events"],
    lead_target: 40,
    budget_usd: 10,
    recency_months: 6,
    linkedin_mode: "xray",
    levers: { social_rescue: true },
    status: "exhausted",
    min_contact_tier: "C",
    createdAgo: 30 * DAY,
    approvedAgo: 29 * DAY + 3 * HOUR,
    runStartAgo: 29 * DAY,
    runEndAgo: 18 * DAY,
    statusCounts: { lead_ready: 17, rejected: 18, uncertain: 4, no_contact: 4, failed: 2 },
    tierWeights: [["A1", 10], ["A2", 20], ["B1", 30], ["B2", 15], ["C", 10], ["D", 15]],
    leadStatusWeights: [["exported", 40], ["ready", 50], ["expired", 5], ["suppressed", 5]],
    createdBy: "Elena D.",
  },
  {
    name: "Albania · Kindergartens & play centres",
    country: "AL",
    icp_keys: ["kindergarten", "play_centre"],
    condition_text: CONDITION_KIDS,
    personas: ["head", "owner", "program_events"],
    lead_target: 30,
    budget_usd: 10,
    recency_months: 12,
    linkedin_mode: "off",
    levers: { social_rescue: true },
    status: "approved",
    createdAgo: 2 * DAY,
    approvedAgo: 6 * HOUR,
    runStartAgo: null,
    runEndAgo: null,
    statusCounts: { candidate: 25 },
    tierWeights: [["B1", 1]],
    leadStatusWeights: [["ready", 1]],
    createdBy: "Ana K.",
  },
  {
    name: "Bulgaria · Chitalishta & libraries, reading clubs",
    country: "BG",
    icp_keys: ["cultural_centre", "library"],
    condition_text: "Runs reading clubs, story hours or workshops for children",
    personas: ["head", "secretary", "children_librarian"],
    lead_target: 50,
    budget_usd: 12,
    recency_months: 12,
    linkedin_mode: "xray",
    levers: { registry_text: true, social_rescue: true },
    status: "draft",
    createdAgo: 3 * HOUR,
    approvedAgo: null,
    runStartAgo: null,
    runEndAgo: null,
    statusCounts: {},
    tierWeights: [["B1", 1]],
    leadStatusWeights: [["ready", 1]],
    createdBy: "Marko P.",
  },
]

/** Universe-only orgs (not in any campaign yet). */
const UNIVERSE_ONLY: { country: CountryCode; icp: IcpKey; n: number }[] = [
  { country: "BA", icp: "play_centre", n: 7 },
  { country: "BA", icp: "sports_club", n: 5 },
  { country: "BA", icp: "cultural_centre", n: 5 },
  { country: "BA", icp: "library", n: 4 },
  { country: "SI", icp: "kindergarten", n: 6 },
  { country: "SI", icp: "sports_club", n: 5 },
  { country: "SI", icp: "library", n: 4 },
  { country: "XK", icp: "cultural_centre", n: 4 },
  { country: "XK", icp: "library", n: 3 },
  { country: "XK", icp: "play_centre", n: 5 },
  { country: "BG", icp: "cultural_centre", n: 13 },
  { country: "BG", icp: "library", n: 7 },
  { country: "AL", icp: "play_centre", n: 5 },
  { country: "RS", icp: "play_centre", n: 6 },
  { country: "HR", icp: "kindergarten", n: 6 },
]

/* ============================================================================================ */
/* Generator                                                                                     */
/* ============================================================================================ */

class SeedBuilder {
  readonly rng = new Rng(SEED)
  readonly now: number
  readonly db: MockDb
  private usedNames = new Set<string>()
  private usedDomains = new Set<string>()
  private usedHandles = new Set<string>()
  private routeByAdapter = new Map<string, ProviderRoute>()
  /** Social handle per org id. */
  private orgHandle = new Map<string, string>()
  /** First / last name parts per person id (for email local parts). */
  private personParts = new Map<string, { first: string; last: string }>()

  constructor(now: number) {
    this.now = now
    this.db = {
      now,
      campaigns: [],
      specs: [],
      activity: [],
      orgs: [],
      identifiers: {},
      campaignOrgs: [],
      timelines: {},
      verdicts: [],
      socials: [],
      people: [],
      contacts: [],
      pages: [],
      leads: [],
      calls: [],
      providerRoutes: [],
      modelRoutes: [],
      settings: {
        workspace_name: "BizHack",
        default_country: "RS",
        default_recency_months: 12,
        default_linkedin_mode: "xray",
        monthly_budget_usd: 150,
        default_campaign_budget_usd: 15,
        budget_alert_threshold: 0.8,
        qa_sample_rate: 0.05,
        qa_min_precision: 0.9,
      },
    }
  }

  iso(ms: number): string {
    return new Date(Math.min(ms, this.now)).toISOString()
  }

  /* ------------------------------------------------------------------------------------------ */
  build(): MockDb {
    this.buildRoutes()
    for (const plan of PLANS) this.buildCampaign(plan)
    for (const u of UNIVERSE_ONLY) {
      for (let i = 0; i < u.n; i++) this.createOrg(u.country, u.icp)
    }
    this.db.calls.sort((a, b) => a.ts.localeCompare(b.ts))
    this.db.activity.sort((a, b) => b.at.localeCompare(a.at))
    return this.db
  }

  /* ------------------------------------------------------------------------------------------ */
  private buildRoutes() {
    const created = this.iso(this.now - 60 * DAY)
    for (const seed of PROVIDER_ROUTE_SEEDS) {
      const route: ProviderRoute = {
        ...seed,
        id: this.rng.uuid(),
        circuit_until: seed.circuit_state === "half_open" ? this.iso(this.now + 20 * MIN) : null,
        created_at: created,
        updated_at: this.iso(this.now - this.rng.int(1, 20) * DAY),
      }
      this.db.providerRoutes.push(route)
      this.routeByAdapter.set(route.adapter, route)
    }
    for (const seed of MODEL_ROUTE_SEEDS) {
      this.db.modelRoutes.push({
        ...seed,
        id: this.rng.uuid(),
        created_at: created,
        updated_at: this.iso(this.now - this.rng.int(1, 30) * DAY),
      })
    }
  }

  /* ------------------------------------------------------------------------------------------ */
  private call(
    c: Omit<ProviderCall, "id" | "actual_usd" | "latency_ms" | "status" | "error_class" | "cache_hit" | "adapter_version"> & Partial<ProviderCall>,
  ): ProviderCall {
    const est = round6(c.est_usd)
    const call: ProviderCall = {
      id: this.rng.uuid(),
      adapter_version: c.adapter_version ?? "1",
      actual_usd: c.actual_usd !== undefined ? c.actual_usd : this.rng.chance(0.85) ? round6(est * this.rng.float(0.92, 1.05)) : null,
      latency_ms: c.latency_ms ?? this.rng.int(180, 2400),
      status: c.status ?? "ok",
      error_class: c.error_class ?? null,
      cache_hit: c.cache_hit ?? false,
      ...c,
      est_usd: est,
    }
    if (call.cache_hit) {
      call.est_usd = 0
      call.actual_usd = 0
    }
    this.db.calls.push(call)
    return call
  }

  /* ------------------------------------------------------------------------------------------ */
  private buildCampaign(plan: CampaignPlan) {
    const rng = this.rng
    const id = rng.uuid()
    const createdAt = this.now - plan.createdAgo
    const approvedAt = plan.approvedAgo !== null ? this.now - plan.approvedAgo : null
    const runStart = plan.runStartAgo !== null ? this.now - plan.runStartAgo : null
    const runEnd = plan.runEndAgo !== null ? this.now - plan.runEndAgo : this.now
    const campaign: Campaign = {
      id,
      name: plan.name,
      country: plan.country,
      icp_keys: plan.icp_keys,
      condition_text: plan.condition_text,
      condition_key: `kids_family_events@${plan.recency_months}m`,
      personas: plan.personas,
      persona_pack_id: null,
      lead_target: plan.lead_target,
      lead_unit: "org",
      min_contact_tier: plan.min_contact_tier ?? null,
      budget_usd: plan.budget_usd,
      max_cpl_usd: plan.max_cpl_usd ?? null,
      daily_org_cap: plan.daily_org_cap ?? null,
      recency_months: plan.recency_months,
      linkedin_mode: plan.linkedin_mode,
      levers: plan.levers,
      max_people_per_org: 2,
      areas: plan.areas ?? [],
      max_places: plan.max_places ?? null,
      duplicated_from: null,
      deadline: null,
      status: plan.status,
      current_spec_version: 1,
      created_by: plan.createdBy,
      approved_by: approvedAt ? plan.createdBy : null,
      approved_at: approvedAt ? this.iso(approvedAt) : null,
      created_at: this.iso(createdAt),
      updated_at: this.iso(plan.runEndAgo !== null ? this.now - plan.runEndAgo : approvedAt ?? createdAt),
    }
    this.db.campaigns.push(campaign)

    // Spec v1 (+ compile call)
    const preview = compileSpec({
      name: plan.name,
      country: plan.country,
      icp_keys: plan.icp_keys,
      condition_text: plan.condition_text,
      personas: plan.personas,
      lead_target: plan.lead_target,
      budget_usd: plan.budget_usd,
      recency_months: plan.recency_months,
      linkedin_mode: plan.linkedin_mode,
      levers: plan.levers,
    })
    const { est_compile_cost_usd, ...specBody } = preview
    const compileAt = createdAt + 2 * MIN
    this.db.specs.push({
      ...specBody,
      id: rng.uuid(),
      campaign_id: id,
      version: 1,
      created_at: this.iso(compileAt),
      approved_at: campaign.approved_at,
      approved_by: campaign.approved_by,
    })
    this.call({
      ts: this.iso(compileAt),
      provider: "openrouter",
      adapter: "openrouter",
      capability: "llm",
      purpose: "compile",
      campaign_id: id,
      org_id: null,
      stage: "compile",
      units: rng.int(14000, 19000),
      unit_type: "tokens",
      est_usd: est_compile_cost_usd * rng.float(0.8, 1.15),
      latency_ms: rng.int(28000, 64000),
    })

    this.activity(id, createdAt, "created", "Campaign created", `${getCountry(plan.country).name} · ${plan.icp_keys.map((k) => getIcp(k).short_label).join(", ")}`, plan.createdBy)
    this.activity(id, compileAt + MIN, "spec_compiled", "Spec v1 compiled", `Universe ≈ ${preview.feasibility.universe_size.toLocaleString("en-US")} orgs · ${preview.lexicon.term_count} lexicon terms`)
    if (approvedAt) this.activity(id, approvedAt, "approved", "Spec approved", "Spec v1 approved for discovery", plan.createdBy)

    // Discovery (universe build) once approved
    if (approvedAt) {
      const nDisc = rng.int(6, 14)
      const discStart = approvedAt + 10 * MIN
      for (let i = 0; i < nDisc; i++) {
        const places = rng.int(40, 220)
        this.call({
          ts: this.iso(discStart + i * rng.int(3, 9) * MIN),
          provider: "apify",
          adapter: "kaix_maps",
          capability: "discovery",
          purpose: "maps",
          campaign_id: id,
          org_id: null,
          stage: "discovery",
          units: places,
          unit_type: "places",
          est_usd: places * 0.00014,
          latency_ms: rng.int(40000, 180000),
        })
      }
      if (plan.country === "RS" || plan.country === "HR") {
        this.call({
          ts: this.iso(discStart + 2 * MIN),
          provider: plan.country === "RS" ? "apr" : "registar_udruga",
          adapter: plan.country === "RS" ? "rs_apr_open_data" : "hr_registar_udruga",
          capability: "registry",
          purpose: "*",
          campaign_id: id,
          org_id: null,
          stage: "discovery",
          units: rng.int(300, 1200),
          unit_type: "records",
          est_usd: 0,
          actual_usd: 0,
        })
      }
      if (plan.levers.reverse_fb_events) {
        for (let i = 0; i < 2; i++) {
          const events = rng.int(420, 560)
          this.call({
            ts: this.iso(discStart + (40 + i * 1440) * MIN),
            provider: "apify",
            adapter: "apify_fb_events_alfalfa",
            capability: "social_events",
            purpose: "reverse_fb_events",
            campaign_id: id,
            org_id: null,
            stage: "discovery",
            units: events,
            unit_type: "events",
            est_usd: events * 0.0028,
            latency_ms: rng.int(90000, 300000),
          })
        }
      }
    }

    if (runStart) this.activity(id, runStart, "started", "Campaign started", `Lead target ${plan.lead_target} · budget $${plan.budget_usd.toFixed(2)}`, plan.createdBy)

    // Orgs + campaign_orgs
    const statuses: OrgStatus[] = []
    for (const [s, n] of Object.entries(plan.statusCounts) as [OrgStatus, number][]) {
      for (let i = 0; i < n; i++) statuses.push(s)
    }
    rng.shuffle(statuses)
    const waveLen = 2 * DAY
    let maxWave = 0
    for (const status of statuses) {
      const icp = rng.pick(plan.icp_keys)
      const org = this.createOrg(plan.country, icp)
      const wave = this.simulate(campaign, plan, org, icp, status, runStart, runEnd, waveLen)
      maxWave = Math.max(maxWave, wave ?? 0)
    }
    if (runStart) {
      for (let w = 1; w <= maxWave; w++) {
        const at = runStart + (w - 1) * waveLen + 5 * MIN
        if (at > runEnd) break
        const n = this.db.campaignOrgs.filter((co) => co.campaign_id === id && co.wave_no === w).length
        this.activity(id, at, "wave_released", `Wave ${w} released`, `${n} orgs released by priority`)
      }
    }

    // Leads summary events (one per active day with new leads)
    const leads = this.db.leads.filter((l) => l.campaign_id === id && l.counted)
    const byDay = new Map<string, number>()
    for (const l of leads) {
      const d = l.created_at.slice(0, 10)
      byDay.set(d, (byDay.get(d) ?? 0) + 1)
    }
    for (const [d, n] of byDay) {
      this.activity(id, Date.parse(`${d}T18:00:00Z`), "leads_ready", `${n} new ${n === 1 ? "lead" : "leads"}`, "Counted toward the lead target")
    }
    const failed = this.db.campaignOrgs.filter((co) => co.campaign_id === id && co.status === "failed").length
    if (failed > 0 && runStart) {
      this.activity(id, runStart + 1 * DAY + 3 * HOUR, "error_spike", `${failed} ${failed === 1 ? "org" : "orgs"} failed`, "Fetch errors after 3 retries (timeouts, blocked by host)")
    }
    if (runStart && leads.length > 0) {
      this.activity(id, runStart + 2 * DAY + 2 * HOUR, "qa_sample", "QA sample drawn", "5% of leads plus all escalated verdicts")
    }

    // Spend-dependent states
    const spend = this.db.calls.filter((c) => c.campaign_id === id).reduce((s, c) => s + (c.actual_usd ?? c.est_usd), 0)
    if (plan.budgetFromSpend) {
      campaign.budget_usd = Math.floor(spend * 100) / 100
      this.activity(id, this.now - (plan.runEndAgo ?? 0) - 9 * HOUR, "budget_alert", "80% of budget used", `$${(campaign.budget_usd * 0.8).toFixed(2)} of $${campaign.budget_usd.toFixed(2)}`)
    }
    switch (plan.status) {
      case "paused":
        this.activity(id, runEnd, "paused", "Campaign paused", "Paused to review B2 (free-mail) share", plan.createdBy)
        break
      case "budget_blocked":
        this.activity(id, runEnd, "budget_blocked", "Blocked at budget cap", `Spend $${spend.toFixed(2)} reached the $${campaign.budget_usd.toFixed(2)} budget`)
        break
      case "exhausted":
        this.activity(id, runEnd, "exhausted", "Universe exhausted", `All ${statuses.length} orgs processed before reaching ${plan.lead_target} leads`)
        break
      case "done":
        this.activity(id, runEnd, "completed", "Lead target reached", `${leads.length} counted leads`)
        break
    }
  }

  private activity(campaignId: string, at: number, kind: ActivityEvent["kind"], title: string, detail?: string, actor?: string) {
    if (at > this.now) return
    this.db.activity.push({ id: this.rng.uuid(), campaign_id: campaignId, at: this.iso(at), kind, title, detail, actor })
  }

  /* ------------------------------------------------------------------------------------------ */
  createOrg(country: CountryCode, icp: IcpKey): Org {
    const rng = this.rng
    const content = CONTENT[country]
    const def = getIcp(icp)
    const latinTpl = content.latinTemplates?.[icp]
    const templates = latinTpl ?? content.orgTemplates[icp] ?? content.orgTemplates[Object.keys(content.orgTemplates)[0] as IcpKey] ?? ["{ep} {city}"]
    const useLatin = Boolean(latinTpl)

    let name = ""
    let city = rng.pick(content.cities)
    let epithet = ""
    for (let attempt = 0; attempt < 40; attempt++) {
      city = rng.pick(content.cities)
      epithet = rng.pick(content.epithets)
      const tpl = rng.pick(templates)
      const cityName = useLatin ? latin(city.name, content) : city.name
      const ep = useLatin ? latin(epithet, content) : epithet
      name = tpl.replace("{city}", cityName).replace("{ep}", ep)
      if (!tpl.includes("{ep}")) epithet = ""
      if (!this.usedNames.has(name)) break
    }
    this.usedNames.add(name)

    const script = detectScript(name)
    const nameLatn = script === "Latn" ? null : latin(name, content)
    const cityLatn = latin(city.name, content)

    const icpClass: IcpClass = def.icp_class === "mixed" ? (rng.chance(0.6) ? "public" : "private") : def.icp_class
    const websiteShare: Partial<Record<IcpKey, number>> = { play_centre: 0.55, sports_club: 0.3, kindergarten: 0.7, hotel: 0.98, shopping_mall: 0.95 }
    const hasSite = rng.chance(websiteShare[icp] ?? 0.9)

    // Domain
    const base = epithet ? `${slug(latin(epithet, content))}-${slug(cityLatn)}` : this.initialsDomain(nameLatn ?? name, cityLatn)
    let domain = `${base}.${content.tld}`
    let n = 2
    while (this.usedDomains.has(domain)) domain = `${base}${n++}.${content.tld}`
    this.usedDomains.add(domain)

    const handle = this.handle(epithet ? `${latin(epithet, content)} ${cityLatn}` : (nameLatn ?? name))
    let website_url: string | null = null
    let website_domain: string | null = null
    let has_own_domain: boolean | null = null
    if (hasSite) {
      website_url = `https://www.${domain}/`
      website_domain = domain
      has_own_domain = true
    } else if (rng.chance(0.6)) {
      website_url = `https://www.facebook.com/${handle}`
      website_domain = "facebook.com"
      has_own_domain = false
    }

    const created = this.now - rng.int(60, 400) * DAY
    const phones = [`${content.phone.prefix}${rng.pick(content.phone.areas)}${rng.digits(6)}`]
    if (rng.chance(0.3)) phones.push(`${content.phone.prefix}6${rng.int(0, 9)}${rng.digits(7)}`)
    const org: Org = {
      id: rng.uuid(),
      country,
      org_kind: "legal_entity",
      parent_org_id: null,
      icp_class: icpClass,
      icp_types: [icp],
      name_orig: name,
      script,
      name_latn: nameLatn,
      legal_form: icpClass === "private" ? content.legalForms.private : icpClass === "ngo_club" ? content.legalForms.ngo_club : content.legalForms.public,
      nace: def.nace,
      municipality: city.name,
      city: city.name,
      address: `${rng.pick(content.streets)} ${rng.int(1, 120)}`,
      lat: Math.round((city.lat + rng.float(-0.02, 0.02)) * 1e5) / 1e5,
      lng: Math.round((city.lng + rng.float(-0.02, 0.02)) * 1e5) / 1e5,
      website_url,
      website_domain,
      has_own_domain,
      phones_e164: phones,
      status: "active",
      first_seen: this.iso(created),
      refreshed_at: this.iso(this.now - rng.int(1, 40) * DAY),
      created_at: this.iso(created),
      updated_at: this.iso(this.now - rng.int(1, 20) * DAY),
    }
    this.db.orgs.push(org)
    this.db.identifiers[org.id] = this.identifiersFor(country, icpClass)
    this.orgHandle.set(org.id, handle)
    return org
  }

  private initialsDomain(nameLatn: string, cityLatn: string): string {
    const cityParts = new Set(slug(cityLatn).split("-"))
    const words = slug(nameLatn)
      .split("-")
      .filter((w) => w && !cityParts.has(w) && w.length > 1)
    const initials = words.map((w) => w[0]).join("").slice(0, 4) || "org"
    return `${initials}${slug(cityLatn).replace(/-/g, "")}`
  }

  private handle(source: string): string {
    const base = slug(source).replace(/-/g, ".").slice(0, 28) || "org"
    let h = base
    let n = 2
    while (this.usedHandles.has(h)) h = `${base}${n++}`
    this.usedHandles.add(h)
    return h
  }

  private identifiersFor(country: CountryCode, icpClass: IcpClass): OrgIdentifier[] {
    const r = this.rng
    const ids: OrgIdentifier[] = []
    switch (country) {
      case "RS":
        ids.push({ scheme: "RS_MB", value: r.digits(8) }, { scheme: "RS_PIB", value: r.digits(9) })
        break
      case "HR":
        ids.push({ scheme: "HR_OIB", value: r.digits(11) })
        break
      case "BA":
        ids.push({ scheme: "BA_JIB", value: `4${r.digits(12)}` })
        break
      case "ME":
        ids.push({ scheme: "ME_PIB", value: `0${r.digits(7)}` })
        break
      case "MK":
        ids.push({ scheme: "MK_EMBS", value: r.digits(7) })
        break
      case "SI":
        ids.push({ scheme: "SI_MATICNA", value: r.digits(10) })
        break
      case "AL":
        ids.push({ scheme: "AL_NIPT", value: `L${r.digits(8)}${"ABCDEFGHJK"[r.int(0, 9)]}` })
        break
      case "XK":
        ids.push({ scheme: "XK_NUI", value: `81${r.digits(7)}` })
        break
      case "BG":
        ids.push({ scheme: "BG_EIK", value: r.digits(9) })
        break
      case "GR":
        ids.push({ scheme: "GR_AFM", value: `0${r.digits(8)}` })
        break
      case "RO":
        ids.push({ scheme: "RO_CUI", value: `RO${r.digits(8)}` })
        break
    }
    if (icpClass === "private" || r.chance(0.4)) ids.push({ scheme: "GMAPS_CID", value: r.digits(19) })
    if (r.chance(0.5)) ids.push({ scheme: "OSM_NODE", value: r.digits(10) })
    return ids
  }

  /* ------------------------------------------------------------------------------------------ */
  /** Simulate one org through the pipeline up to `status`. Returns the wave number. */
  private simulate(
    campaign: Campaign,
    plan: CampaignPlan,
    org: Org,
    icp: IcpKey,
    status: OrgStatus,
    runStart: number | null,
    runEnd: number,
    waveLen: number,
  ): number | null {
    const rng = this.rng
    const content = CONTENT[org.country]
    const handle = this.orgHandle.get(org.id) ?? slug(org.name_latn ?? org.name_orig)
    const socialFirst = ["play_centre", "shopping_mall", "hotel"].includes(icp)
    const pQual = Math.round(rng.float(0.2, 0.92) * 100) / 100
    const estCost = Math.round(rng.float(0.004, 0.02) * 1e6) / 1e6

    const coId = rng.uuid()
    const timeline: StageEvent[] = []
    const co: CampaignOrg = {
      id: coId,
      campaign_id: campaign.id,
      campaign_name: campaign.name,
      org_id: org.id,
      status,
      p_qual: pQual,
      p_contact: Math.round(rng.float(0.4, 0.95) * 100) / 100,
      est_cost_usd: estCost,
      priority: Math.round((pQual / estCost) * 10) / 10,
      wave_no: null,
      prefilter_band: null,
      verdict_id: null,
      verdict: null,
      confidence: null,
      cost_usd: 0,
      attempts: 0,
      last_error_class: null,
      released_at: null,
      created_at: campaign.approved_at ?? campaign.created_at,
      updated_at: campaign.approved_at ?? campaign.created_at,
    }
    this.db.campaignOrgs.push(co)
    this.db.timelines[coId] = timeline

    timeline.push({ status: "candidate", stage: "discovery", at: co.created_at, label: "Added to universe", detail: "Discovered via registry / maps sweep" })
    if (status === "candidate" || !runStart) return null

    const inFlight = ["released", "fetching", "fetched", "prefiltered", "qualifying", "social_pending", "people_pending", "email_pending", "qualified"].includes(status)
    const isRunning = campaign.status === "running"
    const span = Math.max(HOUR, runEnd - runStart)

    if (status === "parked") {
      const at = Math.min(runEnd, runStart + rng.float(0.5, 1) * span)
      co.status = "parked"
      co.updated_at = this.iso(at)
      timeline.push({ status: "parked", stage: null, at: this.iso(at), label: "Parked", detail: campaign.status === "budget_blocked" ? "Held back at the budget cap" : "Held back: lead target reached" })
      return null
    }

    // Release time: in-flight orgs of a running campaign were released recently.
    const depthHours: Partial<Record<OrgStatus, [number, number]>> = {
      released: [0.2, 3],
      fetching: [0.1, 0.5],
      fetched: [0.5, 2],
      prefiltered: [0.5, 2],
      qualifying: [0.5, 3],
      qualified: [2, 8],
      social_pending: [2, 6],
      people_pending: [3, 8],
      email_pending: [5, 10],
    }
    let releaseAt: number
    if (inFlight && isRunning) {
      const [lo, hi] = depthHours[status] ?? [0.3, 10]
      releaseAt = this.now - rng.float(lo, hi) * HOUR
    }
    else if (inFlight) releaseAt = runEnd - rng.float(2, 30) * HOUR
    else releaseAt = runStart + rng.float(0, 0.85) * span
    releaseAt = Math.max(runStart, releaseAt)
    const wave = Math.floor((releaseAt - runStart) / waveLen) + 1
    co.wave_no = wave
    co.released_at = this.iso(releaseAt)
    let t = releaseAt
    const stamp = (s: OrgStatus, stage: PipelineStage | null, label: string, detail?: string, cost?: number, provider?: string) => {
      timeline.push({ status: s, stage, at: this.iso(t), label, detail, cost_usd: cost === undefined ? undefined : round6(cost), provider })
    }
    stamp("released", null, `Released in wave ${wave}`, `Priority ${co.priority.toFixed(1)} · p(qual) ${pQual.toFixed(2)}`)
    const finish = (s: OrgStatus) => {
      co.status = s
      co.updated_at = this.iso(t)
      co.cost_usd = round6(this.db.calls.filter((c) => c.org_id === org.id && c.campaign_id === campaign.id).reduce((sum, c) => sum + (c.actual_usd ?? c.est_usd), 0))
      return wave
    }
    if (status === "released") return finish("released")

    // ---- Fetch -----------------------------------------------------------------------------
    t += rng.float(2, 40) * MIN
    co.attempts = 1
    stamp("fetching", "crawl", "Fetching website", org.website_domain ?? "No website — social only")
    if (status === "fetching") return finish("fetching")

    const hasOwnSite = Boolean(org.has_own_domain)
    if (hasOwnSite) {
      const pagesN = rng.int(3, 6)
      const fail = status === "failed"
      t += rng.float(0.5, 4) * MIN
      const call = this.call({
        ts: this.iso(t),
        provider: "crawlee",
        adapter: "crawlee_http",
        capability: "fetch",
        purpose: "*",
        campaign_id: campaign.id,
        org_id: org.id,
        stage: "crawl",
        units: fail ? 1 : pagesN,
        unit_type: "pages",
        est_usd: (fail ? 1 : pagesN) * 0.00005,
        status: fail ? "error" : "ok",
        error_class: fail ? rng.pick(["http_timeout", "dns_error", "tls_error", "blocked_403"]) : null,
      })
      if (fail) {
        co.attempts = 3
        co.last_error_class = call.error_class
        t += 45 * MIN
        stamp("failed", "crawl", "Fetch failed", `${call.error_class} after 3 attempts`, call.actual_usd ?? call.est_usd, "crawlee")
        return finish("failed")
      }
      if (rng.chance(0.12)) {
        this.call({
          ts: this.iso(t + 20_000),
          provider: "cloudflare",
          adapter: "cf_browser_run",
          capability: "render",
          purpose: "*",
          campaign_id: campaign.id,
          org_id: org.id,
          stage: "crawl",
          units: 1,
          unit_type: "pages",
          est_usd: 0.0009,
        })
      }
      this.addPages(org, content, pagesN, t)
      stamp("fetched", "crawl", "Pages fetched", `${pagesN} pages · text cached for 90 days`, call.actual_usd ?? call.est_usd, "crawlee")
    } else {
      t += rng.float(0.2, 1) * MIN
      if (status === "failed") {
        co.last_error_class = "no_source"
        stamp("failed", "crawl", "No crawlable source", "No website and no social profile found")
        return finish("failed")
      }
      stamp("fetched", "crawl", "No website", "Routed to social evidence (S8)")
    }
    if (status === "fetched") return finish("fetched")

    // ---- Prefilter --------------------------------------------------------------------------
    t += rng.float(0.2, 2) * MIN
    const outcome: "yes" | "no" | "uncertain" =
      ["qualified", "people_pending", "email_pending", "lead_ready", "no_contact"].includes(status)
        ? "yes"
        : status === "rejected"
          ? "no"
          : status === "uncertain" || status === "social_pending"
            ? "uncertain"
            : rng.weighted([["yes", 0.6], ["no", 0.3], ["uncertain", 0.1]] as const)
    const noSignal = outcome === "no" && rng.chance(0.4)
    co.prefilter_band = noSignal ? "none" : outcome === "yes" ? rng.weighted([["strong", 0.75], ["weak", 0.25]] as const) : outcome === "uncertain" ? "weak" : rng.weighted([["weak", 0.6], ["strong", 0.4]] as const)
    stamp("prefiltered", "prefilter", "Prefiltered", `Band: ${co.prefilter_band}${co.prefilter_band === "none" ? " — no lexicon hits" : ""}`)
    if (status === "prefiltered") return finish("prefiltered")

    if (noSignal) {
      const v = this.addVerdict(campaign, org, icp, "no_signal", content, t, 0)
      co.verdict_id = v.id
      co.verdict = v.verdict
      co.confidence = v.confidence
      t += rng.float(0.1, 1) * MIN
      stamp("rejected", "prefilter", "Rejected — no signal", "No relevant text on crawled pages")
      return finish("rejected")
    }

    // ---- Qualify ----------------------------------------------------------------------------
    t += rng.float(2, 50) * MIN
    stamp("qualifying", "qualify", "Qualifying", "LLM qualification with verbatim evidence")
    if (status === "qualifying") return finish("qualifying")
    const cacheHit = rng.chance(0.05)
    const tokensIn = rng.int(1800, 3400)
    const tokensOut = rng.int(120, 420)
    const llmCost = (tokensIn * 0.12 + tokensOut * 0.38) / 1e6
    t += rng.float(3, 40) * 1000
    const schemaFail = rng.chance(0.03)
    this.call({
      ts: this.iso(t),
      provider: "openrouter",
      adapter: "openrouter",
      capability: "llm",
      purpose: "qualify",
      campaign_id: campaign.id,
      org_id: org.id,
      stage: "qualify",
      units: tokensIn + tokensOut,
      unit_type: "tokens",
      est_usd: llmCost,
      cache_hit: cacheHit,
      status: schemaFail ? "fallback" : "ok",
      error_class: schemaFail ? "schema_invalid" : null,
      latency_ms: rng.int(1400, 6200),
    })
    let qualifyCost = cacheHit ? 0 : llmCost
    if (schemaFail) {
      const fbCost = (tokensIn * 0.25 + tokensOut * 1.5) / 1e6
      qualifyCost += fbCost
      this.call({
        ts: this.iso(t + 4000),
        provider: "openrouter",
        adapter: "openrouter",
        capability: "llm",
        purpose: "qualify",
        campaign_id: campaign.id,
        org_id: org.id,
        stage: "qualify",
        units: tokensIn + tokensOut,
        unit_type: "tokens",
        est_usd: fbCost,
      })
    }
    const escalated = plan.levers.llm_escalation === true && (outcome === "uncertain" ? rng.chance(0.6) : rng.chance(0.07))
    if (escalated) {
      const escCost = (rng.int(2500, 4200) * 0.75 + rng.int(400, 1200) * 3.75) / 1e6
      qualifyCost += escCost
      this.call({
        ts: this.iso(t + 9000),
        provider: "openrouter",
        adapter: "openrouter",
        capability: "llm",
        purpose: "qualify_escalate",
        campaign_id: campaign.id,
        org_id: org.id,
        stage: "qualify",
        units: rng.int(3000, 5000),
        unit_type: "tokens",
        est_usd: escCost,
        latency_ms: rng.int(4000, 14000),
      })
    }
    const verdictKind: Verdict = outcome
    const verdict = this.addVerdict(campaign, org, icp, verdictKind, content, t, qualifyCost, { tokensIn, tokensOut, escalated, handle })
    co.verdict_id = verdict.id
    co.verdict = verdict.verdict
    co.confidence = verdict.confidence

    // ---- Social (rescue / social-first) -----------------------------------------------------
    const needSocial = socialFirst || !hasOwnSite || outcome === "uncertain"
    const runSocial = needSocial && plan.levers.social_rescue === true && status !== "rejected"
    this.addSocials(org, handle, socialFirst, runSocial && status !== "social_pending" ? t : null)
    if (runSocial) {
      t += rng.float(5, 90) * MIN
      stamp("social_pending", "social", "Checking social profiles", "Facebook / Instagram evidence")
      if (status === "social_pending") return finish("social_pending")
      const socialCost = this.socialCalls(campaign, org, t)
      t += rng.float(1, 10) * MIN
      if (outcome === "uncertain") {
        stamp("uncertain", "social", "Still uncertain", "Social posts found but undated or too old", socialCost, "apify")
        return finish("uncertain")
      }
      timeline[timeline.length - 1].cost_usd = socialCost
    }

    if (outcome === "no") {
      t += rng.float(0.1, 1) * MIN
      stamp("rejected", "qualify", "Rejected", verdict.rationale ?? "Does not meet the condition", qualifyCost, "openrouter")
      return finish("rejected")
    }
    if (outcome === "uncertain") {
      t += rng.float(0.1, 1) * MIN
      stamp("uncertain", "qualify", "Uncertain", verdict.rationale ?? "Evidence inconclusive", qualifyCost, "openrouter")
      return finish("uncertain")
    }
    t += rng.float(0.1, 1) * MIN
    stamp("qualified", "qualify", "Qualified", `Confidence ${(verdict.confidence ?? 0).toFixed(2)}${verdict.escalated ? " · escalated" : ""}`, qualifyCost, "openrouter")
    if (status === "qualified") return finish("qualified")

    // ---- People -----------------------------------------------------------------------------
    t += rng.float(10, 120) * MIN
    stamp("people_pending", "people", "Finding people", "Website team pages, registries, LinkedIn")
    if (status === "people_pending") return finish("people_pending")
    const people = this.addPeople(campaign, org, icp, content, t, status === "no_contact" ? rng.int(0, 1) : rng.int(1, 3))
    const peopleCost = this.peopleCalls(campaign, org, t, people.length)
    t += rng.float(2, 20) * MIN
    timeline.push({ status: "people_pending", stage: "people", at: this.iso(t), label: `${people.length} ${people.length === 1 ? "person" : "people"} found`, cost_usd: round6(peopleCost), provider: campaign.linkedin_mode === "apify" ? "apify" : "openrouter" })

    if (status === "no_contact") {
      t += rng.float(5, 60) * MIN
      this.addOrgContacts(org, content, t, false)
      stamp("no_contact", "email", "No usable contact", "No verified email, phone or LinkedIn for a decision-maker")
      return finish("no_contact")
    }

    // ---- Email + tiering --------------------------------------------------------------------
    t += rng.float(5, 60) * MIN
    stamp("email_pending", "email", "Verifying emails", "Published emails first, then domain pattern")
    if (status === "email_pending") return finish("email_pending")
    const emailCost = this.leadsFor(campaign, plan, org, people, content, t)
    t += rng.float(1, 25) * MIN
    const nLeads = this.db.leads.filter((l) => l.org_id === org.id && l.campaign_id === campaign.id).length
    stamp("lead_ready", "email", "Lead ready", `${nLeads} ${nLeads === 1 ? "lead" : "leads"} · best tier ${this.bestTierFor(campaign.id, org.id)}`, emailCost, "reoon")
    return finish("lead_ready")
  }

  private bestTierFor(campaignId: string, orgId: string): string {
    const tiers = this.db.leads.filter((l) => l.org_id === orgId && l.campaign_id === campaignId).map((l) => l.tier)
    return tiers.sort(compareTiers)[0] ?? "—"
  }

  /* ------------------------------------------------------------------------------------------ */
  private addPages(org: Org, content: CountryContent, n: number, t: number) {
    const kinds: [CrawledPage["kind"], string][] = [
      ["home", ""],
      ["events", content.paths.events],
      ["contact", content.paths.contact],
      ["about", content.paths.about],
      ["team", content.paths.team],
      ["other", "galerija"],
    ]
    for (let i = 0; i < n && i < kinds.length; i++) {
      const [kind, path] = kinds[i]
      const status = this.rng.chance(0.05) ? 404 : 200
      this.db.pages.push({
        id: this.rng.uuid(),
        org_id: org.id,
        url_canonical: `https://www.${org.website_domain}/${path ? `${path}/` : ""}`,
        kind,
        http_status: status,
        script: org.script,
        lang: content.lang,
        render_mode: this.rng.chance(0.1) ? "playwright" : "http",
        text_len: status === 200 ? this.rng.int(900, 18000) : 0,
        fetched_at: this.iso(t - (n - i) * 4000),
      })
    }
  }

  /* ------------------------------------------------------------------------------------------ */
  private pickQuote(content: CountryContent, icp: IcpKey, kind: "pos" | "neg" | "old"): Quote {
    const rng = this.rng
    if (kind === "old") return content.quotes.find((q) => q.theme === "old") ?? content.quotes[0]
    if (kind === "neg") {
      const negs = content.quotes.filter((q) => NEGATIVE_THEMES.includes(q.theme))
      return negs.length ? rng.pick(negs) : content.quotes[content.quotes.length - 1]
    }
    const themes = ICP_THEMES[icp] ?? ["workshop"]
    const candidates = content.quotes.filter((q) => themes.includes(q.theme))
    if (candidates.length) return rng.pick(candidates)
    const pos = content.quotes.filter((q) => !NEGATIVE_THEMES.includes(q.theme) && q.theme !== "old")
    return pos.length ? rng.pick(pos) : content.quotes[0]
  }

  private addVerdict(
    campaign: Campaign,
    org: Org,
    icp: IcpKey,
    kind: Verdict,
    content: CountryContent,
    t: number,
    cost: number,
    llm?: { tokensIn: number; tokensOut: number; escalated: boolean; handle: string },
  ): VerdictRecord {
    const rng = this.rng
    const id = rng.uuid()
    const evidence: Evidence[] = []
    const domain = org.has_own_domain ? org.website_domain : null
    const handle = llm?.handle ?? "org"
    const evidenceUrl = (channel: Evidence["channel"], i: number) => {
      if (channel === "fb") return `https://www.facebook.com/${handle}/posts/${rng.digits(16)}`
      if (channel === "ig") return `https://www.instagram.com/p/${rng.hex(11)}/`
      const path = i === 0 ? content.paths.events : rng.pick([content.paths.events, content.paths.about])
      return `https://www.${domain}/${path}/${rng.int(100, 999)}`
    }
    const channelFor = (): Evidence["channel"] => {
      const social = ["play_centre", "shopping_mall", "hotel"].includes(icp)
      if (!domain) return rng.chance(0.6) ? "fb" : "ig"
      return rng.weighted<Evidence["channel"]>([
        ["web", social ? 0.45 : 0.75],
        ["event", social ? 0.05 : 0.12],
        ["fb", social ? 0.25 : 0.08],
        ["ig", social ? 0.25 : 0.05],
      ])
    }
    let lastEvent: string | null = null
    const recencyMs = campaign.recency_months * 30 * DAY
    if (kind === "yes") {
      const n = rng.int(1, 3)
      const used = new Set<string>()
      for (let i = 0; i < n; i++) {
        let q = this.pickQuote(content, icp, "pos")
        for (let tries = 0; used.has(q.orig) && tries < 6; tries++) q = this.pickQuote(content, icp, "pos")
        if (used.has(q.orig)) break
        used.add(q.orig)
        const channel = channelFor()
        const eventMs = rng.chance(0.25) ? t + rng.float(2, 25) * DAY : t - rng.float(3, Math.max(10, recencyMs / DAY - 10)) * DAY
        const event_date = new Date(eventMs).toISOString().slice(0, 10)
        if (!lastEvent || event_date > lastEvent) lastEvent = event_date
        evidence.push({
          id: rng.uuid(),
          verdict_id: id,
          channel,
          url: evidenceUrl(channel, i),
          quote_orig: q.orig,
          quote_en: q.en,
          lang: content.lang,
          event_date,
          verified: rng.chance(0.94),
          rank: i,
          created_at: this.iso(t),
        })
      }
      // Strongest (verified, most recent) first.
      evidence.sort((a, b) => Number(b.verified) - Number(a.verified) || (b.event_date ?? "").localeCompare(a.event_date ?? ""))
      evidence.forEach((e, i) => (e.rank = i))
    } else if (kind === "no") {
      const q = this.pickQuote(content, icp, "neg")
      const channel: Evidence["channel"] = domain ? "web" : "fb"
      evidence.push({
        id: rng.uuid(),
        verdict_id: id,
        channel,
        url: evidenceUrl(channel, 1),
        quote_orig: q.orig,
        quote_en: q.en,
        lang: content.lang,
        event_date: null,
        verified: true,
        rank: 0,
        created_at: this.iso(t),
      })
    } else if (kind === "uncertain") {
      const q = this.pickQuote(content, icp, "old")
      const channel = channelFor()
      const event_date = new Date(t - rng.float(recencyMs / DAY + 30, recencyMs / DAY + 400) * DAY).toISOString().slice(0, 10)
      lastEvent = event_date
      evidence.push({
        id: rng.uuid(),
        verdict_id: id,
        channel,
        url: evidenceUrl(channel, 0),
        quote_orig: q.orig,
        quote_en: q.en,
        lang: content.lang,
        event_date: rng.chance(0.5) ? event_date : null,
        verified: rng.chance(0.8),
        rank: 0,
        created_at: this.iso(t),
      })
    }
    const theme = kind === "yes" ? (content.quotes.find((q) => q.orig === evidence[0]?.quote_orig)?.theme ?? "workshop") : null
    const facts = theme ? THEME_FACTS[theme] : undefined
    const rationale =
      kind === "yes"
        ? `${facts?.rationale ?? "Qualifying activity for children"}; dated within the ${campaign.recency_months}-month window.`
        : kind === "no"
          ? "Only opening hours / adult programmes or collision terms; at least 6 months of coverage with no kids' activity."
          : kind === "uncertain"
            ? `Kids' activity found but older than ${campaign.recency_months} months or undated; coverage under 6 months.`
            : "No lexicon hits on crawled pages."
    const model = llm?.escalated ? "google/gemini-3.6-flash" : kind === "no_signal" ? null : "z-ai/glm-5.3-flash"
    const v: VerdictRecord = {
      id,
      org_id: org.id,
      condition_key: campaign.condition_key ?? "kids_family_events",
      prompt_version: "qualify@v3",
      model_id: model,
      verdict: kind,
      evidence_tier: kind === "yes" ? (evidence.some((e) => e.channel === "web" || e.channel === "event") ? "A" : "B") : null,
      confidence:
        kind === "yes" ? Math.round(rng.float(0.78, 0.98) * 100) / 100 : kind === "no" ? Math.round(rng.float(0.72, 0.95) * 100) / 100 : kind === "uncertain" ? Math.round(rng.float(0.4, 0.62) * 100) / 100 : null,
      audience: facts?.audience ?? [],
      event_types: facts?.event_types ?? [],
      last_event_date: lastEvent,
      coverage_months: kind === "no_signal" ? null : Math.round(rng.float(kind === "uncertain" ? 2 : 6, 30) * 10) / 10,
      rationale,
      escalated: llm?.escalated ?? false,
      tokens_in: llm?.tokensIn ?? null,
      tokens_out: llm?.tokensOut ?? null,
      cost_usd: round6(cost),
      created_at: this.iso(t),
      evidence,
    }
    this.db.verdicts.push(v)
    return v
  }

  /* ------------------------------------------------------------------------------------------ */
  private addSocials(org: Org, handle: string, socialFirst: boolean, fetchedAt: number | null) {
    const rng = this.rng
    const existing = this.db.socials.some((s) => s.org_id === org.id)
    if (existing) return
    const mk = (platform: SocialProfile["platform"], followersMax: number) => {
      const match_method = org.has_own_domain ? rng.weighted([["site_link", 0.7], ["bio_domain", 0.2], ["phone_match", 0.1]] as const) : rng.weighted([["phone_match", 0.5], ["serp_name_city", 0.5]] as const)
      this.db.socials.push({
        id: rng.uuid(),
        org_id: org.id,
        platform,
        handle,
        url: platform === "facebook" ? `https://www.facebook.com/${handle}` : `https://www.instagram.com/${handle.replace(/\./g, "_")}/`,
        match_method,
        match_score: Math.round(rng.float(match_method === "serp_name_city" ? 0.7 : 0.88, 1) * 100) / 100,
        followers: rng.int(180, followersMax),
        last_post_at: this.iso(this.now - rng.float(0.2, 60) * DAY),
        fetched_at: fetchedAt ? this.iso(fetchedAt) : null,
      })
    }
    if (rng.chance(socialFirst ? 0.92 : 0.65) || org.website_domain === "facebook.com") mk("facebook", socialFirst ? 48000 : 9000)
    if (rng.chance(socialFirst ? 0.85 : 0.4)) mk("instagram", socialFirst ? 36000 : 6000)
  }

  private socialCalls(campaign: Campaign, org: Org, t: number): number {
    const rng = this.rng
    let cost = 0
    const push = (adapter: string, capability: Capability, purpose: string, units: number, unit_type: string, est: number) => {
      const route = this.routeByAdapter.get(adapter)
      const c = this.call({
        ts: this.iso(t + rng.int(1, 300) * 1000),
        provider: route?.provider ?? "apify",
        adapter,
        capability,
        purpose,
        campaign_id: campaign.id,
        org_id: org.id,
        stage: "social",
        units,
        unit_type,
        est_usd: est,
      })
      cost += c.actual_usd ?? c.est_usd
    }
    const nSerp = rng.int(1, 2)
    push("apify_scraperlink_serp", "serp", "default", nSerp, "queries", nSerp * 0.0005)
    const socials = this.db.socials.filter((s) => s.org_id === org.id)
    if (socials.some((s) => s.platform === "instagram")) {
      if (rng.chance(0.3)) push("meta_business_discovery", "social_profile", "instagram", 1, "profiles", 0)
      else push("apify_instagram_profile", "social_profile", "instagram", 1, "profiles", 0.0023)
    }
    if (socials.some((s) => s.platform === "facebook")) push("scrapecreators_fb", "social_profile", "facebook", 1, "orgs", 0.0075)
    return round6(cost)
  }

  /* ------------------------------------------------------------------------------------------ */
  private personName(content: CountryContent, orgScript: Org["script"]): { full: string; latn: string | null; first: string; last: string; gender: "m" | "f" } {
    const rng = this.rng
    const gender: "m" | "f" = rng.chance(0.62) ? "f" : "m"
    let first = rng.pick(content.firstNames[gender])
    const lastEntry = rng.pick(content.lastNames)
    let last = typeof lastEntry === "string" ? lastEntry : lastEntry[gender]
    // Latin-script orgs in Cyrillic countries publish names in Latin.
    if (orgScript === "Latn") {
      first = latin(first, content)
      last = latin(last, content)
    }
    const full = `${first} ${last}`
    const script = detectScript(full)
    return { full, latn: script === "Latn" ? null : latin(full, content), first, last, gender }
  }

  private addPeople(campaign: Campaign, org: Org, icp: IcpKey, content: CountryContent, t: number, n: number): Person[] {
    const rng = this.rng
    const order = (ICP_PERSONAS[icp] ?? ["head", "marketing_pr"]).filter((p) => content.titles[p])
    const personas = order.length ? order : (["head"] as PersonaKey[])
    const out: Person[] = []
    for (let i = 0; i < n; i++) {
      const persona = personas[Math.min(i, personas.length - 1)]
      const name = this.personName(content, org.script)
      const titles = content.titles[persona] ?? content.titles.head ?? { m: "director", f: "director" }
      let role = titles[name.gender]
      if (org.script === "Latn") role = latin(role, content)
      const source_type = rng.weighted<Person["source_type"]>([
        ["org_site", 0.6],
        ["registry", org.country === "HR" ? 0.2 : 0.05],
        ["org_social", 0.1],
        [campaign.linkedin_mode === "apify" ? "linkedin_apify" : "linkedin_xray", campaign.linkedin_mode === "off" ? 0 : 0.2],
      ])
      const latnFull = name.latn ?? name.full
      const liSlug = `${slug(latnFull)}-${rng.hex(6)}`
      const person: Person = {
        id: rng.uuid(),
        org_id: org.id,
        campaign_id: campaign.id,
        full_name: name.full,
        name_latn: name.latn,
        role_raw: role,
        role_norm: getPersona(persona).label.toLowerCase(),
        persona_key: persona,
        role_tier: getPersona(persona).tier,
        source_type,
        source_url:
          source_type === "org_site" && org.has_own_domain
            ? `https://www.${org.website_domain}/${content.paths.team}/`
            : source_type.startsWith("linkedin")
              ? `https://www.linkedin.com/in/${liSlug}`
              : source_type === "org_social"
                ? `https://www.facebook.com/${this.orgHandle.get(org.id) ?? "org"}/about`
                : null,
        linkedin_url: source_type.startsWith("linkedin") || rng.chance(0.25) ? `https://www.linkedin.com/in/${liSlug}` : null,
        first_seen: this.iso(t),
        last_confirmed: this.iso(t),
        stale_flag: false,
      }
      this.personParts.set(person.id, { first: name.first, last: name.last })
      this.db.people.push(person)
      out.push(person)
    }
    return out
  }

  private peopleCalls(campaign: Campaign, org: Org, t: number, n: number): number {
    const rng = this.rng
    let cost = 0
    const push = (
      c: Omit<ProviderCall, "id" | "actual_usd" | "latency_ms" | "status" | "error_class" | "cache_hit" | "campaign_id" | "org_id" | "stage" | "ts" | "adapter_version">,
    ) => {
      const call = this.call({ ...c, ts: this.iso(t + rng.int(5, 600) * 1000), campaign_id: campaign.id, org_id: org.id, stage: "people" })
      cost += call.actual_usd ?? call.est_usd
    }
    if (org.has_own_domain) {
      const tin = rng.int(2500, 5200)
      const tout = rng.int(150, 600)
      push({ provider: "openrouter", adapter: "openrouter", capability: "llm", purpose: "extract_people", units: tin + tout, unit_type: "tokens", est_usd: (tin * 0.25 + tout * 1.5) / 1e6 })
    }
    if (campaign.linkedin_mode === "xray") {
      const q = rng.int(1, Math.max(1, n + 1))
      push({ provider: "apify", adapter: "linkedin_xray", capability: "linkedin", purpose: "xray", units: q, unit_type: "queries", est_usd: q * 0.0005 })
    } else if (campaign.linkedin_mode === "apify") {
      const items = rng.int(1, 5)
      push({ provider: "apify", adapter: "apify_actor", capability: "linkedin", purpose: "apify", units: items, unit_type: "profiles", est_usd: 0.004 + items * 0.002 })
    }
    return round6(cost)
  }

  /* ------------------------------------------------------------------------------------------ */
  private addOrgContacts(org: Org, content: CountryContent, t: number, verified: boolean): ContactPoint[] {
    const rng = this.rng
    const out: ContactPoint[] = []
    const base = {
      org_id: org.id,
      person_id: null,
      observed_at: this.iso(t),
      verifier: null,
      verified_at: null,
      tier: null,
    }
    if (org.phones_e164[0]) {
      out.push({
        ...base,
        id: rng.uuid(),
        channel: "phone",
        value: org.phones_e164[0],
        email_class: null,
        provenance: "org_published",
        source_url: org.has_own_domain ? `https://www.${org.website_domain}/${content.paths.contact}/` : org.website_url,
        excerpt: null,
        verify_status: "not_checked",
      })
    }
    if (org.has_own_domain) {
      const box = rng.pick(content.roleMailboxes)
      out.push({
        ...base,
        id: rng.uuid(),
        channel: "email",
        value: `${box}@${org.website_domain}`,
        email_class: "role",
        provenance: "org_published",
        source_url: `https://www.${org.website_domain}/${content.paths.contact}/`,
        excerpt: `E-mail: ${box}@${org.website_domain}`,
        verify_status: verified ? "valid" : rng.weighted([["valid", 0.6], ["catch_all", 0.3], ["unknown", 0.1]] as const),
        verifier: verified ? "reoon" : null,
        verified_at: verified ? this.iso(t) : null,
      })
    }
    this.db.contacts.push(...out)
    return out
  }

  private leadsFor(campaign: Campaign, plan: CampaignPlan, org: Org, people: Person[], content: CountryContent, t: number): number {
    const rng = this.rng
    let cost = 0
    const verify = () => {
      const c = this.call({
        ts: this.iso(t + rng.int(5, 900) * 1000),
        provider: "reoon",
        adapter: "reoon",
        capability: "email_verify",
        purpose: "default",
        campaign_id: campaign.id,
        org_id: org.id,
        stage: "email",
        units: 1,
        unit_type: "emails",
        est_usd: 0.001,
      })
      cost += c.actual_usd ?? c.est_usd
    }
    const orgContacts = this.addOrgContacts(org, content, t, true)
    if (orgContacts.some((c) => c.channel === "email")) verify()

    const drawTier = (minRank: number): ContactTier => {
      for (let i = 0; i < 10; i++) {
        let tier = rng.weighted(plan.tierWeights)
        if (!org.has_own_domain && (tier === "A1" || tier === "A2" || tier === "B1")) tier = rng.chance(0.6) ? "B2" : "C"
        if (compareTiers(tier, ["A1", "A2", "B1", "B2", "C", "D"][minRank] as ContactTier) >= 0) return tier
      }
      return "D"
    }

    const leadPeople: (Person | null)[] = []
    const first = drawTier(0)
    if (first === "D" || people.length === 0) leadPeople.push(null)
    else {
      leadPeople.push(people[0])
      if (people.length > 1 && rng.chance(0.65)) leadPeople.push(people[1])
    }

    const created: Lead[] = []
    leadPeople.forEach((person, idx) => {
      const tier: ContactTier = person === null ? "D" : idx === 0 ? first : drawTier(["A1", "A2", "B1", "B2", "C", "D"].indexOf(first))
      const finalTier: ContactTier = person === null ? "D" : tier === "D" ? "C" : tier
      let best: ContactPoint | null = null
      const parts = person ? this.personParts.get(person.id) : undefined
      const local = parts ? `${slug(latin(parts.first, content)).replace(/-/g, "")}.${slug(latin(parts.last, content)).replace(/-/g, "")}` : ""
      const mkContact = (c: Omit<ContactPoint, "id" | "org_id" | "observed_at">): ContactPoint => {
        const cp: ContactPoint = { ...c, id: rng.uuid(), org_id: org.id, observed_at: this.iso(t) }
        this.db.contacts.push(cp)
        return cp
      }
      switch (finalTier) {
        case "A1":
          best = mkContact({
            person_id: person!.id,
            channel: "email",
            value: `${local}@${org.website_domain}`,
            email_class: "personal_work",
            provenance: "org_published",
            source_url: `https://www.${org.website_domain}/${content.paths.contact}/`,
            excerpt: `${person!.role_raw}: ${person!.full_name}, ${local}@${org.website_domain}`,
            verify_status: "valid",
            verifier: "reoon",
            verified_at: this.iso(t),
            tier: "A1",
          })
          verify()
          break
        case "A2": {
          const pattern = rng.pick(["{first}.{last}", "{f}{last}", "{first}"] as const)
          const [f, l] = local.split(".")
          const value = pattern === "{first}.{last}" ? `${f}.${l}` : pattern === "{f}{last}" ? `${f[0]}${l}` : f
          best = mkContact({
            person_id: person!.id,
            channel: "email",
            value: `${value}@${org.website_domain}`,
            email_class: "personal_work",
            provenance: "pattern",
            source_url: null,
            excerpt: `Pattern ${pattern} learned from ${rng.int(2, 6)} published addresses`,
            verify_status: "valid",
            verifier: "reoon",
            verified_at: this.iso(t),
            tier: "A2",
          })
          verify()
          break
        }
        case "B1": {
          const role = orgContacts.find((c) => c.channel === "email")
          best = role ?? null
          if (role) role.tier = "B1"
          break
        }
        case "B2": {
          const fm = rng.pick(content.freemail)
          const handle = (this.orgHandle.get(org.id) ?? "org").replace(/-/g, ".")
          best = mkContact({
            person_id: null,
            channel: "email",
            value: `${handle}@${fm}`,
            email_class: "org_freemail",
            provenance: org.has_own_domain ? "org_published" : "org_social",
            source_url: org.has_own_domain ? `https://www.${org.website_domain}/${content.paths.contact}/` : `https://www.facebook.com/${handle}/about`,
            excerpt: `Kontakt: ${handle}@${fm}`,
            verify_status: "freemail_published",
            verifier: null,
            verified_at: null,
            tier: "B2",
          })
          break
        }
        case "C":
          if (person!.linkedin_url && rng.chance(0.5)) {
            best = mkContact({
              person_id: person!.id,
              channel: "linkedin",
              value: person!.linkedin_url,
              email_class: null,
              provenance: campaign.linkedin_mode === "apify" ? "vendor:apify" : "finder:linkedin_xray",
              source_url: person!.linkedin_url,
              excerpt: null,
              verify_status: "not_checked",
              verifier: null,
              verified_at: null,
              tier: "C",
            })
          } else {
            best = mkContact({
              person_id: person!.id,
              channel: "phone",
              value: `${content.phone.prefix}6${rng.int(0, 9)}${rng.digits(7)}`,
              email_class: null,
              provenance: "org_published",
              source_url: org.website_url,
              excerpt: `${person!.full_name}, tel.`,
              verify_status: "not_checked",
              verifier: null,
              verified_at: null,
              tier: "C",
            })
          }
          break
        case "D":
          best = orgContacts.find((c) => c.channel === "email") ?? orgContacts[0] ?? null
          if (best) best.tier = "D"
          break
      }
      const counted = idx === 0 && (!campaign.min_contact_tier || compareTiers(finalTier, campaign.min_contact_tier) <= 0)
      const status = rng.weighted(plan.leadStatusWeights)
      const createdAt = t + rng.int(1, 20) * MIN
      const sampled = rng.chance(0.08)
      const qa = sampled ? (campaign.status === "running" ? rng.weighted([["pending", 0.5], ["pass", 0.45], ["fail", 0.05]] as const) : rng.weighted([["pass", 0.9], ["fail", 0.1]] as const)) : "skipped"
      const lead: Lead = {
        id: rng.uuid(),
        campaign_id: campaign.id,
        org_id: org.id,
        person_id: person?.id ?? null,
        best_contact_id: best?.id ?? null,
        tier: finalTier,
        persona_key: person?.persona_key ?? null,
        score: Math.round(Math.min(0.99, TIER_SCORE[finalTier] * rng.float(0.92, 1.04)) * 100) / 100,
        counted,
        count_reason: counted ? "best_contact_for_org" : idx > 0 ? "org_already_counted" : "below_min_tier",
        qa_status: qa,
        qa_reason: qa === "fail" ? rng.pick(["Event is organised by a third party, not the org", "Quote is from 2023", "Contact left the org"]) : null,
        status,
        exported_at: ["exported", "in_outreach", "replied"].includes(status) ? this.iso(createdAt + rng.float(0.5, 5) * DAY) : null,
        created_at: this.iso(createdAt),
        updated_at: this.iso(createdAt),
      }
      this.db.leads.push(lead)
      created.push(lead)
    })
    return round6(cost)
  }
}

export function buildMockDb(nowMs: number): MockDb {
  const now = Math.floor(nowMs / MIN) * MIN
  return new SeedBuilder(now).build()
}

/** Exposed for mutations that attach universe orgs to a newly approved campaign. */
export const MOCK_TIME = { MIN, HOUR, DAY }
