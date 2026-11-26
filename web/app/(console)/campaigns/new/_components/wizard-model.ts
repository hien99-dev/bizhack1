import { z } from "zod"

import { getCountry } from "@/lib/countries"
import { campaignInputSchema, contactTierSchema } from "@/lib/schemas"
import { icpLabel } from "@/lib/seed/icps"
import type {
  AppSettings,
  Campaign,
  CampaignInput,
  CountryCode,
  IcpClass,
  IcpDef,
  IcpKey,
  LinkedInMode,
  PersonaDef,
  PersonaKey,
} from "@/lib/types"

/* -------------------------------------------------------------------------------------------- */
/* Form schema                                                                                   */
/* -------------------------------------------------------------------------------------------- */

/**
 * Wizard form schema: the server's campaignInputSchema with friendlier messages for numeric
 * fields and every wizard choice required (areas may be empty = the whole country; max_places
 * null = no cap).
 */
/** Discovery areas per campaign (one Maps run per area × organisation type). */
export const MAX_AREAS = 12

export const wizardSchema = campaignInputSchema.extend({
  lead_target: z
    .number({ error: "Enter a whole number of leads" })
    .int("Whole numbers only")
    .min(1, "Aim for at least 1 lead")
    .max(10_000, "Up to 10,000 leads per campaign"),
  budget_usd: z
    .number({ error: "Enter a budget in USD" })
    .min(1, "Set a budget of at least $1")
    .max(100_000, "Budgets are capped at $100,000"),
  max_cpl_usd: z
    .number({ error: "Enter an amount in USD" })
    .positive("Must be more than $0")
    .max(1_000, "Up to $1,000 per lead")
    .nullable(),
  lead_unit: z.enum(["org", "person"]),
  min_contact_tier: contactTierSchema.nullable(),
  max_people_per_org: z.number().int().min(1).max(3),
  areas: z.array(z.string().trim().min(1).max(80)).max(MAX_AREAS, `Pick at most ${MAX_AREAS} areas`),
  max_places: z
    .number({ error: "Enter a whole number of places" })
    .int("Whole numbers only")
    .min(1, "At least 1 place")
    .max(100_000, "Up to 100,000 places")
    .nullable(),
})

export type WizardValues = z.infer<typeof wizardSchema>

/* -------------------------------------------------------------------------------------------- */
/* Steps                                                                                         */
/* -------------------------------------------------------------------------------------------- */

export const STEPS = [
  { slug: "country", title: "Country", short: "Country" },
  { slug: "organizations", title: "Organizations", short: "Organizations" },
  { slug: "condition", title: "Qualification condition", short: "Condition" },
  { slug: "people", title: "People", short: "People" },
  { slug: "target", title: "Target & budget", short: "Target" },
  { slug: "review", title: "Review & compile", short: "Review" },
] as const

export type StepSlug = (typeof STEPS)[number]["slug"]
export const LAST_STEP = STEPS.length - 1

export const STEP_FIELDS: Record<StepSlug, (keyof WizardValues)[]> = {
  country: ["country"],
  organizations: ["icp_keys", "areas", "max_places"],
  condition: ["condition_text", "recency_months"],
  people: ["personas", "max_people_per_org", "linkedin_mode"],
  target: ["lead_target", "lead_unit", "budget_usd", "max_cpl_usd", "min_contact_tier", "levers"],
  review: ["name"],
}

export function stepIndex(slug: string | null | undefined): number {
  const i = STEPS.findIndex((s) => s.slug === slug)
  return i < 0 ? 0 : i
}

/** Synchronous per-step validity (for the stepper and URL clamping; the form shows the errors). */
export function isStepValid(slug: StepSlug, values: WizardValues): boolean {
  const mask = Object.fromEntries(STEP_FIELDS[slug].map((k) => [k, true])) as { [K in keyof WizardValues]?: true }
  return wizardSchema.pick(mask).safeParse(values).success
}

/** Index of the first step that is not valid yet (LAST_STEP + 1 when everything is valid). */
export function firstInvalidStep(values: WizardValues): number {
  for (let i = 0; i < STEPS.length; i++) if (!isStepValid(STEPS[i].slug, values)) return i
  return STEPS.length
}

/* -------------------------------------------------------------------------------------------- */
/* Defaults, prefill, output                                                                     */
/* -------------------------------------------------------------------------------------------- */

export const DEFAULT_PERSONA_KEYS: PersonaKey[] = ["head", "marketing_pr", "program_events"]

export function defaultValues(settings: AppSettings | null): WizardValues {
  return {
    name: "",
    country: settings?.default_country ?? "RS",
    icp_keys: [],
    condition_text: "",
    personas: DEFAULT_PERSONA_KEYS,
    lead_target: 50,
    lead_unit: "org",
    min_contact_tier: null,
    budget_usd: 15,
    max_cpl_usd: null,
    recency_months: settings?.default_recency_months ?? 12,
    linkedin_mode: settings?.default_linkedin_mode ?? "xray",
    levers: { social_rescue: true, ticket_portals: true, reverse_fb_events: false, llm_escalation: false, registry_text: false },
    deadline: null,
    max_people_per_org: 2,
    areas: [],
    max_places: null,
  }
}

/** Prefill from an existing campaign ("Duplicate as new…"). */
export function valuesFromCampaign(c: Campaign, settings: AppSettings | null): WizardValues {
  const base = defaultValues(settings)
  return {
    ...base,
    name: `${c.name} (copy)`.slice(0, 120),
    country: c.country,
    icp_keys: c.icp_keys,
    condition_text: c.condition_text,
    personas: c.personas.length ? c.personas : base.personas,
    lead_target: c.lead_target,
    lead_unit: c.lead_unit,
    min_contact_tier: c.min_contact_tier,
    budget_usd: c.budget_usd,
    max_cpl_usd: c.max_cpl_usd,
    recency_months: c.recency_months,
    linkedin_mode: c.linkedin_mode,
    levers: { ...base.levers, ...c.levers },
    max_people_per_org: c.max_people_per_org ?? base.max_people_per_org,
    areas: (c.areas ?? []).slice(0, MAX_AREAS),
    max_places: c.max_places ?? null,
  }
}

/**
 * Merge a stored local draft over `base`, keeping only fields that still validate (plus partially
 * typed free text, so nothing the user wrote is lost). Guards against stale or tampered storage.
 */
export function sanitizeDraft(raw: Partial<Record<keyof WizardValues, unknown>>, base: WizardValues): WizardValues {
  const out: Record<string, unknown> = { ...base }
  for (const key of Object.keys(base) as (keyof WizardValues)[]) {
    const v = raw[key]
    if (v === undefined) continue
    if (wizardSchema.shape[key].safeParse(v).success) out[key] = v
    else if ((key === "condition_text" || key === "name") && typeof v === "string") out[key] = v.slice(0, key === "name" ? 120 : 600)
  }
  return out as WizardValues
}

/** Wizard values → the server's CampaignInput. */
export function toCampaignInput(v: WizardValues, opts: { duplicatedFrom?: string | null } = {}): CampaignInput {
  return {
    name: v.name.trim(),
    country: v.country,
    icp_keys: v.icp_keys,
    condition_text: v.condition_text.trim(),
    personas: v.personas,
    lead_target: v.lead_target,
    lead_unit: v.lead_unit,
    min_contact_tier: v.min_contact_tier,
    budget_usd: v.budget_usd,
    max_cpl_usd: v.max_cpl_usd,
    recency_months: v.recency_months,
    linkedin_mode: v.linkedin_mode,
    levers: v.levers,
    max_people_per_org: v.max_people_per_org,
    areas: [...new Set(v.areas.map((a) => a.trim()).filter(Boolean))],
    max_places: v.max_places,
    duplicated_from: opts.duplicatedFrom ?? null,
    deadline: v.deadline ?? null,
  }
}

/** Stable key of everything the compiled spec depends on (to detect a stale compile). */
export function compileKey(v: WizardValues): string {
  const i = toCampaignInput(v)
  return JSON.stringify([i.country, [...i.icp_keys].sort(), i.condition_text, [...i.personas].sort(), i.lead_target, i.budget_usd, i.recency_months, i.min_contact_tier])
}

export function suggestName(country: CountryCode, icps: IcpKey[]): string {
  const c = getCountry(country)
  if (icps.length === 0) return `${c.name} campaign`
  const labels = icps.slice(0, 2).map(icpLabel)
  const more = icps.length > 2 ? ` +${icps.length - 2}` : ""
  return `${c.name} · ${labels.join(" & ")}${more}`
}

/* -------------------------------------------------------------------------------------------- */
/* Reference data helpers                                                                        */
/* -------------------------------------------------------------------------------------------- */

export const SCRIPT_NAME = { Cyrl: "Cyrillic", Latn: "Latin", Grek: "Greek" } as const

/** "Serbian · Cyrillic + Latin" / "Bosnian, Croatian, Serbian · Latin + Cyrillic". */
export function languageLine(pack: { languages: { name: string; scripts: (keyof typeof SCRIPT_NAME)[] }[] }): string {
  const names = pack.languages.map((l) => l.name)
  const scripts: (keyof typeof SCRIPT_NAME)[] = []
  for (const l of pack.languages) for (const s of l.scripts) if (!scripts.includes(s)) scripts.push(s)
  const scriptText = scripts.map((s) => SCRIPT_NAME[s]).join(" + ")
  return `${names.join(", ")} · ${scripts.length === 1 ? `${scriptText} script` : scriptText}`
}

export const ICP_GROUPS: { key: IcpClass; title: string; description: string }[] = [
  { key: "public", title: "Public institutions", description: "Registries list them reliably; most have a website." },
  { key: "ngo_club", title: "NGOs & clubs", description: "Registry text plus Facebook / Instagram; few websites." },
  { key: "private", title: "Private venues", description: "Maps and social-first; more free-mail contacts." },
]

/** Mixed ICPs (public + private members) are listed with public institutions. */
export function icpGroup(icp: IcpDef): IcpClass {
  return icp.icp_class === "mixed" ? "public" : icp.icp_class
}

/** Curated "neighbouring" ICPs, best first, used for feasibility suggestions. */
export const ADJACENT_ICPS: Partial<Record<IcpKey, IcpKey[]>> = {
  kindergarten: ["play_centre", "primary_school", "library"],
  primary_school: ["library", "cultural_centre", "secondary_school"],
  secondary_school: ["primary_school", "cultural_centre"],
  library: ["cultural_centre", "museum"],
  museum: ["cultural_centre", "library"],
  cultural_centre: ["library", "museum", "municipality"],
  sports_facility: ["sports_club", "play_centre"],
  sports_club: ["sports_facility", "ngo_association"],
  amusement_park: ["play_centre", "shopping_mall"],
  play_centre: ["amusement_park", "shopping_mall", "sports_club"],
  hotel: ["amusement_park", "restaurant"],
  restaurant: ["hotel", "play_centre"],
  shopping_mall: ["play_centre", "amusement_park"],
  municipality: ["cultural_centre", "library"],
  ngo_association: ["cultural_centre", "sports_club"],
  childrens_centre: ["cultural_centre", "library", "play_centre"],
}

export const NEIGHBOUR_COUNTRIES: Record<CountryCode, CountryCode[]> = {
  RS: ["BA", "ME", "MK", "HR"],
  HR: ["SI", "BA", "RS"],
  BA: ["HR", "RS", "ME"],
  ME: ["RS", "BA", "AL"],
  MK: ["AL", "XK", "BG"],
  SI: ["HR"],
  AL: ["XK", "ME", "MK"],
  XK: ["AL", "MK"],
  BG: ["RO", "MK", "GR"],
  GR: ["BG", "AL", "MK"],
  RO: ["BG", "RS"],
}

/** Persona display groups. */
export const PERSONA_GROUPS: { title: string; description: string; keys: PersonaKey[] }[] = [
  { title: "Decision-makers", description: "Heads, owners and chairs. Every lead needs one.", keys: ["head", "owner", "manager", "association_head", "secretary"] },
  {
    title: "Programme & communications",
    description: "People who run events or talk to partners.",
    keys: ["program_events", "marketing_pr", "sales", "deputy_head", "department_head", "mall_manager", "playroom_manager"],
  },
  { title: "Education", description: "Educators who run children's programmes.", keys: ["museum_educator", "children_librarian", "school_pedagogue"] },
  { title: "Other staff", description: "Fallback contacts when nobody senior is listed.", keys: ["staff"] },
]

/** Personas that fit particular organisation types (shown as "Suggested"). */
export const PERSONA_FIT: Partial<Record<PersonaKey, IcpKey[]>> = {
  owner: ["play_centre", "amusement_park", "hotel", "restaurant"],
  manager: ["hotel", "play_centre", "amusement_park"],
  sales: ["hotel"],
  association_head: ["ngo_association", "sports_club"],
  secretary: ["ngo_association", "sports_club"],
  mall_manager: ["shopping_mall"],
  playroom_manager: ["play_centre"],
  museum_educator: ["museum"],
  children_librarian: ["library"],
  school_pedagogue: ["primary_school", "secondary_school", "kindergarten"],
  program_events: ["cultural_centre", "museum", "library", "shopping_mall", "hotel", "municipality"],
}

export function suggestedPersonas(icps: IcpKey[]): PersonaKey[] {
  return (Object.keys(PERSONA_FIT) as PersonaKey[]).filter((p) => PERSONA_FIT[p]!.some((k) => icps.includes(k)))
}

/**
 * Pairs masculine/feminine title forms: ["ravnatelj", "ravnateljica", "direktor", "direktorica"]
 * → ["ravnatelj/ravnateljica", "direktor/direktorica"].
 */
export function pairTitles(titles: string[]): string[] {
  const out: string[] = []
  for (let i = 0; i < titles.length; i++) {
    const a = titles[i]
    const b = titles[i + 1]
    if (b && sharesStem(a, b)) {
      out.push(`${a}/${b}`)
      i++
    } else out.push(a)
  }
  return out
}

function sharesStem(a: string, b: string): boolean {
  const x = a.toLocaleLowerCase()
  const y = b.toLocaleLowerCase()
  let n = 0
  while (n < x.length && n < y.length && x[n] === y[n]) n++
  return n >= 5 && n >= Math.min(x.length, y.length) * 0.6
}

export function personaTitlesFor(p: PersonaDef, country: CountryCode): string[] {
  return p.titles[country] ?? []
}

/* -------------------------------------------------------------------------------------------- */
/* Copy                                                                                          */
/* -------------------------------------------------------------------------------------------- */

export const CONDITION_TEMPLATES = [
  "Runs events or activities for kids or families",
  "Offers summer camps for children",
  "Hosts children's birthday parties",
  "Has an education programme for schools",
] as const

export const RECENCY_OPTIONS = [
  { months: 6, label: "6 months", hint: "Freshest signal, fewer matches" },
  { months: 12, label: "12 months", hint: "Recommended" },
  { months: 24, label: "24 months", hint: "More matches, some may be stale" },
] as const

export const LINKEDIN_OPTIONS: { value: LinkedInMode; label: string; description: string; cost: string }[] = [
  {
    value: "xray",
    label: "Google X-ray + manual queue",
    description: "Searches public LinkedIn profiles via Google; you confirm uncertain matches in a queue.",
    cost: "≈ $0.0005 per search",
  },
  {
    value: "apify",
    label: "Apify actors",
    description: "Automated profile search by name and role, no manual review.",
    cost: "≈ $0.004 per search + $0.002 per profile",
  },
  {
    value: "off",
    label: "Off",
    description: "Only websites, registries and social pages. Fewer named people.",
    cost: "$0",
  },
]

export const LEVER_OPTIONS: { key: keyof WizardValues["levers"]; label: string; description: string; cost: string }[] = [
  {
    key: "social_rescue",
    label: "Social rescue",
    description: "Check Facebook and Instagram for orgs with no website or an inconclusive verdict.",
    cost: "≈ $0.01 per rescued org",
  },
  {
    key: "reverse_fb_events",
    label: "Reverse Facebook-events discovery",
    description: "Find organisers from public Facebook events that match the lexicon in the largest cities.",
    cost: "$2.80 per 1k events · capped at $5",
  },
  {
    key: "llm_escalation",
    label: "Precision mode (second opinion)",
    description: "Send uncertain verdicts (up to 15%) to a stronger model before deciding.",
    cost: "≈ $0.004 per escalation",
  },
  {
    key: "ticket_portals",
    label: "Ticket & venue portals",
    description: "Use event listings and JSON-LD events as free signals to prioritise orgs.",
    cost: "Free",
  },
  {
    key: "registry_text",
    label: "Registry text",
    description: "Qualify NGOs and clubs on their registered goals and target groups.",
    cost: "Free",
  },
]

/** A fictional qualifying quote per country, in the local language and script. */
export const EXAMPLE_EVIDENCE: Record<CountryCode, { lang: string; orig: string; en: string }> = {
  RS: { lang: "sr-Cyrl", orig: "Креативне радионице за децу сваке суботе у 11 часова.", en: "Creative workshops for children every Saturday at 11 am." },
  HR: { lang: "hr", orig: "Subotnje radionice za djecu i obiteljski dan u knjižnici.", en: "Saturday workshops for children and a family day at the library." },
  BA: { lang: "bs", orig: "Ljetni kamp za djecu od 6 do 12 godina, prijave su otvorene.", en: "Summer camp for children aged 6 to 12, registration is open." },
  ME: { lang: "cnr", orig: "Mini klub i animacija za djecu svakog dana od 10 do 18 časova.", en: "Mini club and kids' animation every day from 10 am to 6 pm." },
  MK: { lang: "mk", orig: "Работилници за деца секоја сабота во 11 часот.", en: "Workshops for children every Saturday at 11." },
  SI: { lang: "sl", orig: "Pravljična ura in ustvarjalne delavnice za otroke vsako sredo.", en: "Story hour and creative workshops for children every Wednesday." },
  AL: { lang: "sq", orig: "Punëtori për fëmijë çdo të shtunë në orën 11.", en: "Workshops for children every Saturday at 11." },
  XK: { lang: "sq", orig: "Aktivitete për fëmijë dhe familje gjatë pushimeve verore.", en: "Activities for children and families during the summer holidays." },
  BG: { lang: "bg", orig: "Работилници за деца всяка събота от 11 часа в читалището.", en: "Workshops for children every Saturday from 11 am at the community centre." },
  GR: { lang: "el", orig: "Εργαστήρια για παιδιά κάθε Σάββατο στις 11:00.", en: "Workshops for children every Saturday at 11:00." },
  RO: { lang: "ro", orig: "Ateliere pentru copii în fiecare sâmbătă de la ora 11.", en: "Workshops for children every Saturday from 11 am." },
}
