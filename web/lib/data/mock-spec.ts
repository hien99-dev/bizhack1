import { getCountry } from "@/lib/countries"
import { getIcp } from "@/lib/seed/icps"
import { KIDS_FAMILY_LEXICON, lexiconPreview } from "@/lib/seed/lexicon"
import { getPersona, personaTitles } from "@/lib/seed/personas"
import type {
  CampaignInput,
  CampaignSpecPreview,
  CountryCode,
  IcpKey,
  IcpMappingEntry,
  PersonaMapEntry,
  PersonaKey,
  UniverseEstimate,
} from "@/lib/types"

/**
 * Deterministic S0 stand-ins: universe size from per-ICP base counts scaled by country size, and a
 * compiled spec assembled from the seed lexicons. Used by the mock data source and the seed.
 */

/** Orgs per ICP for a ~6.5M-population country (RS / BG baseline). */
// Partial so an ICP added to the YAML still estimates (with the defaults below).
const BASE_COUNTS: Partial<Record<IcpKey, number>> = {
  kindergarten: 1800,
  primary_school: 1100,
  secondary_school: 520,
  library: 190,
  museum: 160,
  cultural_centre: 170,
  sports_facility: 650,
  sports_club: 4200,
  amusement_park: 25,
  play_centre: 420,
  hotel: 900,
  restaurant: 9000,
  shopping_mall: 220,
  municipality: 170,
  ngo_association: 9000,
  childrens_centre: 140,
}

const COUNTRY_SCALE: Record<CountryCode, number> = {
  RS: 1.0,
  HR: 0.6,
  BA: 0.5,
  ME: 0.1,
  MK: 0.28,
  SI: 0.32,
  AL: 0.43,
  XK: 0.27,
  BG: 0.98,
  GR: 1.6,
  RO: 2.9,
}

/** ICP-specific country multipliers (coastal hotels, Bulgarian chitalishta, ...). */
const ICP_COUNTRY_FACTOR: Partial<Record<IcpKey, Partial<Record<CountryCode, number>>>> = {
  hotel: { ME: 4.5, HR: 3, GR: 3, AL: 1.6, BG: 1.4 },
  cultural_centre: { BG: 9, MK: 1.3 },
  shopping_mall: { RO: 0.8, GR: 0.7 },
  play_centre: { ME: 1.3, MK: 1.2 },
}

/** Share of orgs expected to meet the kids/family-events condition. */
const QUALIFY_RATE: Partial<Record<IcpKey, [number, number]>> = {
  kindergarten: [0.3, 0.5],
  primary_school: [0.35, 0.5],
  secondary_school: [0.15, 0.3],
  library: [0.6, 0.8],
  museum: [0.55, 0.7],
  cultural_centre: [0.6, 0.75],
  sports_facility: [0.2, 0.35],
  sports_club: [0.25, 0.4],
  amusement_park: [0.6, 0.8],
  play_centre: [0.75, 0.9],
  hotel: [0.15, 0.25],
  restaurant: [0.03, 0.06],
  shopping_mall: [0.45, 0.6],
  municipality: [0.4, 0.6],
  ngo_association: [0.08, 0.15],
  childrens_centre: [0.7, 0.85],
}

const DEFAULT_RATE: [number, number] = [0.2, 0.4]

const WEBSITE_SHARE: Partial<Record<IcpKey, number>> = {
  kindergarten: 0.7,
  primary_school: 0.85,
  secondary_school: 0.9,
  library: 0.85,
  museum: 0.9,
  cultural_centre: 0.8,
  sports_facility: 0.6,
  sports_club: 0.25,
  amusement_park: 0.9,
  play_centre: 0.5,
  hotel: 0.97,
  restaurant: 0.45,
  shopping_mall: 0.95,
  municipality: 0.98,
  ngo_association: 0.03,
  childrens_centre: 0.6,
}

const SOCIAL_FIRST: IcpKey[] = ["play_centre", "shopping_mall", "hotel", "sports_club", "ngo_association", "restaurant"]

function icpCount(country: CountryCode, icp: IcpKey): number {
  const factor = ICP_COUNTRY_FACTOR[icp]?.[country] ?? 1
  return Math.max(3, Math.round((BASE_COUNTS[icp] ?? 200) * COUNTRY_SCALE[country] * factor))
}

function round2(n: number): number {
  return Math.round(n * 100) / 100
}

export function estimateUniverse(country: CountryCode, icps: IcpKey[]): UniverseEstimate {
  const by_icp = icps.map((icp_key) => {
    const count = icpCount(country, icp_key)
    const def = getIcp(icp_key)
    const registry = def.icp_class === "public" ? 0.6 : def.icp_class === "ngo_club" ? 0.7 : def.icp_class === "mixed" ? 0.4 : 0.1
    const osm = 0.1
    return { icp_key, count, sources: { registry, maps: round2(1 - registry - osm), osm } }
  })
  const total = by_icp.reduce((s, r) => s + r.count, 0)
  const weighted = (f: (k: IcpKey) => number) =>
    total === 0 ? 0 : by_icp.reduce((s, r) => s + f(r.icp_key) * r.count, 0) / total
  const qLow = weighted((k) => (QUALIFY_RATE[k] ?? DEFAULT_RATE)[0])
  const qHigh = weighted((k) => (QUALIFY_RATE[k] ?? DEFAULT_RATE)[1])
  const withSite = weighted((k) => WEBSITE_SHARE[k] ?? 0.6)
  const socialShare = weighted((k) => (SOCIAL_FIRST.includes(k) ? 1 : 0))
  const contactRate = 0.78
  const notes: string[] = []
  const pack = getCountry(country)
  if (pack.pack_status === "draft") {
    notes.push(`${pack.name} uses a draft language pack — review the compiled lexicon and persona titles before approving.`)
  }
  if (total < 400) notes.push("Small universe: it will be scanned in full; consider adding ICPs to reach the target.")
  if (socialShare > 0.5) notes.push("Mostly social-first venues: expect higher Facebook/Instagram spend and more B2 (free-mail) contacts.")
  if (withSite < 0.5) notes.push("Fewer than half have a website; qualification relies on registry text and social posts.")
  return {
    country,
    icp_keys: icps,
    total,
    by_icp,
    with_website_share: round2(withSite),
    est_qualified_rate: { low: round2(qLow), high: round2(qHigh) },
    est_max_leads: { low: Math.round(total * qLow * (contactRate - 0.08)), high: Math.round(total * qHigh * contactRate) },
    est_cost_per_1k_orgs_usd: { low: round2(3 + socialShare * 2.5), high: round2(6 + socialShare * 4) },
    notes,
  }
}

function personaMap(country: CountryCode, keys: PersonaKey[]): Partial<Record<PersonaKey, PersonaMapEntry>> {
  const out: Partial<Record<PersonaKey, PersonaMapEntry>> = {}
  for (const key of keys) {
    const p = getPersona(key)
    const titles = personaTitles(key, country)
    out[key] = { label: p.label, tier: p.tier, titles: titles.length ? titles : personaTitles("head", country) }
  }
  return out
}

function icpMapping(country: CountryCode, icps: IcpKey[]): Partial<Record<IcpKey, IcpMappingEntry>> {
  const pack = getCountry(country)
  const out: Partial<Record<IcpKey, IcpMappingEntry>> = {}
  for (const key of icps) {
    const def = getIcp(key)
    out[key] = {
      label: def.short_label,
      nace: def.nace,
      osm_tags: def.osm_tags,
      dataforseo_categories: def.dataforseo_categories,
      overture_categories: def.overture_categories,
      name_terms: def.name_terms,
      registry_selectors: pack.registries.slice(0, 2).map((r) => `${r} · NACE ${def.nace.join(", ")}`),
    }
  }
  return out
}

export function compileSpec(input: CampaignInput): CampaignSpecPreview {
  const universe = estimateUniverse(input.country, input.icp_keys)
  const lex = lexiconPreview(input.country)
  const perOrgLow = universe.est_cost_per_1k_orgs_usd.low / 1000
  const perOrgHigh = universe.est_cost_per_1k_orgs_usd.high / 1000
  const leadsLow = Math.min(input.lead_target, universe.est_max_leads.low)
  const leadsHigh = Math.min(input.lead_target, universe.est_max_leads.high)
  // Orgs needed to reach the target at the expected qualify x contact rate (capped by the universe).
  const yieldHigh = Math.max(0.01, universe.est_qualified_rate.high * 0.78)
  const yieldLow = Math.max(0.01, universe.est_qualified_rate.low * 0.7)
  const orgsLow = Math.min(universe.total, Math.ceil(input.lead_target / yieldHigh))
  const orgsHigh = Math.min(universe.total, Math.ceil(input.lead_target / yieldLow))
  const costLow = round2(orgsLow * perOrgLow + 0.3)
  const costHigh = round2(orgsHigh * perOrgHigh + 0.45)
  const feasible = universe.est_max_leads.low >= input.lead_target
  const warnings: string[] = [...universe.notes]
  if (!feasible) {
    warnings.push(
      `The universe may yield only ${universe.est_max_leads.low}–${universe.est_max_leads.high} leads against a target of ${input.lead_target}.`,
    )
  }
  if (costHigh > input.budget_usd) {
    warnings.push(`Estimated spend (up to $${costHigh.toFixed(2)}) may exceed the $${input.budget_usd.toFixed(2)} budget.`)
  }
  const expansions: string[] = []
  if (!feasible) {
    expansions.push("Add adjacent ICPs (e.g. libraries or cultural centres) in the same country.")
    expansions.push("Lower the minimum contact tier to include B2 (free-mail) and C (phone/LinkedIn) leads.")
    expansions.push(`Extend the recency window beyond ${input.recency_months} months.`)
  }
  const pack = getCountry(input.country)
  const cityHint = pack.code === "RS" ? "Beograd" : pack.code === "GR" ? "Αθήνα" : pack.name
  return {
    icp_mapping: icpMapping(input.country, input.icp_keys),
    lexicon: {
      key: KIDS_FAMILY_LEXICON.key,
      version: KIDS_FAMILY_LEXICON.version,
      description: KIDS_FAMILY_LEXICON.description,
      window_tokens: KIDS_FAMILY_LEXICON.window_tokens,
      groups: lex.groups,
      terms: lex.terms,
      term_count: lex.term_count,
    },
    rubric: {
      condition_text: input.condition_text,
      recency_months: input.recency_months,
      yes_requires: [
        "At least one verbatim quote showing an event or activity for children or families",
        `Evidence dated within the last ${input.recency_months} months (or an upcoming date)`,
        "The org itself organises or hosts the activity (not just a listing or a sponsor)",
      ],
      no_requires: [
        "At least 6 months of dated coverage with no qualifying activity",
        "Only collision terms (kids' menu, family rooms, child benefit, kindergarten as a word) were found",
      ],
      uncertain_when: [
        "Qualifying activity is older than the recency window",
        "Coverage is shorter than 6 months",
        "Only undated photos or generic mentions",
      ],
      examples: [
        { label: "yes", text: "Креативне радионице за децу сваке суботе у 11 часова.", text_en: "Creative workshops for children every Saturday at 11 am." },
        { label: "no", text: "Dječji jelovnik i obiteljske sobe s pogledom na more.", text_en: "Kids' menu and family rooms with sea view." },
        { label: "uncertain", text: "Fotografije s božićne priredbe za djecu (2023).", text_en: "Photos from the children's Christmas show (2023)." },
      ],
    },
    persona_map: personaMap(input.country, input.personas),
    prior_weights: Object.fromEntries(input.icp_keys.map((k) => [k, round2((QUALIFY_RATE[k] ?? DEFAULT_RATE)[0] + 0.1)])),
    signal_queries: input.icp_keys.flatMap((k) => {
      const term = getIcp(k).name_terms[0] ?? getIcp(k).short_label
      return [`site:instagram.com "${term}" ${cityHint}`, `site:facebook.com "${term}" "${lex.terms.strong[0] ?? "kids"}"`]
    }),
    feasibility: {
      universe_size: universe.total,
      by_icp: universe.by_icp.map((r) => ({ icp_key: r.icp_key, count: r.count })),
      with_website_share: universe.with_website_share,
      est_qualified_rate: universe.est_qualified_rate,
      est_max_leads: universe.est_max_leads,
      est_cost_usd: { low: costLow, high: costHigh },
      est_cost_per_lead_usd: {
        low: round2(costLow / Math.max(1, leadsHigh)),
        high: round2(costHigh / Math.max(1, leadsLow)),
      },
      lead_target_feasible: feasible,
      warnings,
      expansions,
    },
    compiled_by: "openrouter:anthropic/claude-opus-5.5",
    est_compile_cost_usd: 0.38,
  }
}
