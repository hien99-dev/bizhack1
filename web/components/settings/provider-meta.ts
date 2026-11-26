import { Globe, MailCheck, MapPinned, Search, Share2, Ban, CircleCheck, TriangleAlert, type LucideIcon } from "lucide-react"

import { LinkedInIcon } from "@/components/app/brand-icons"
import type { Capability, CircuitState, ProviderRoute, Residency, TosClass } from "@/lib/types"

/**
 * Display metadata for provider routes (settings → providers). Data comes from the data layer;
 * this file only adds labels, descriptions and price derivation for known adapters.
 */

type IconComponent = LucideIcon | ((p: React.SVGProps<SVGSVGElement>) => React.JSX.Element)

export interface CapabilityGroup {
  key: string
  title: string
  description: string
  icon: IconComponent
  capabilities: Capability[]
}

export const CAPABILITY_GROUPS: CapabilityGroup[] = [
  {
    key: "discovery",
    title: "Discovery & Maps",
    description: "Builds the org universe. Registries come first, then live Google Maps for private venues.",
    icon: MapPinned,
    capabilities: ["discovery", "registry"],
  },
  {
    key: "serp",
    title: "SERP",
    description: "Google results for social-profile lookups and LinkedIn X-ray. Cached per query.",
    icon: Search,
    capabilities: ["serp"],
  },
  {
    key: "social",
    title: "Social",
    description: "Facebook and Instagram profiles and events. Bought only when the website is thin or inconclusive.",
    icon: Share2,
    capabilities: ["social_profile", "social_events"],
  },
  {
    key: "linkedin",
    title: "LinkedIn",
    description: "People search. Each campaign picks a mode: X-ray (SERP plus a manual queue) or Apify.",
    icon: LinkedInIcon,
    capabilities: ["linkedin", "person_source"],
  },
  {
    key: "email",
    title: "Email verification",
    description: "Checks pattern-derived and published addresses. Free-mail is flagged, never verified.",
    icon: MailCheck,
    capabilities: ["email_verify", "email_find"],
  },
  {
    key: "crawl",
    title: "Crawling",
    description: "Fetches each website once (at most 6 pages per org). Renderers handle JavaScript-only sites.",
    icon: Globe,
    capabilities: ["fetch", "render"],
  },
]

/** Capabilities shown on the Providers tab (LLM routes live on the Models tab). */
export const PROVIDER_CAPABILITIES = new Set<Capability>(CAPABILITY_GROUPS.flatMap((g) => g.capabilities))

/* -------------------------------------------------------------------------------------------- */
/* Chains: routes sharing (capability, purpose, country) form one ranked fallback chain          */
/* -------------------------------------------------------------------------------------------- */

export function chainKey(r: Pick<ProviderRoute, "capability" | "purpose" | "country">): string {
  return `${r.capability}|${r.purpose}|${r.country ?? "*"}`
}

const CHAIN_TITLES: Record<string, { title: string; description?: string; optional?: boolean }> = {
  "discovery|maps": { title: "Google Maps places", description: "Primary live source for private venues; one job per municipality polygon." },
  "registry|*": { title: "Registry" },
  "serp|default": { title: "Web search" },
  "serp|linkedin_xray": { title: "LinkedIn X-ray search" },
  "social_profile|instagram": { title: "Instagram profiles", description: "Stops at the first confident verdict." },
  "social_profile|facebook": { title: "Facebook pages" },
  "social_events|reverse_fb_events": { title: "Reverse FB events", description: "Lever, off by default. Hard cap per campaign.", optional: true },
  "linkedin|xray": { title: "X-ray mode", description: "Used by campaigns with LinkedIn mode “X-ray”." },
  "linkedin|apify": { title: "Apify mode", description: "Used by campaigns with LinkedIn mode “Apify”." },
  "email_verify|default": { title: "Verification" },
  "email_find|default": { title: "Finders", description: "Pay-on-success, optional." },
  "fetch|*": { title: "HTTP fetch" },
  "render|*": { title: "JavaScript rendering", description: "Used when HTTP fetch returns an empty shell." },
}

const CAPABILITY_LABEL: Record<Capability, string> = {
  discovery: "Discovery",
  registry: "Registry",
  fetch: "Fetch",
  render: "Render",
  serp: "SERP",
  social_profile: "Social profile",
  social_events: "Social events",
  person_source: "Person source",
  linkedin: "LinkedIn",
  email_verify: "Email verify",
  email_find: "Email find",
  llm: "LLM",
}

/** Chain heading. `optional` chains (levers) may have every adapter off without breaking runs. */
export function chainTitle(r: Pick<ProviderRoute, "capability" | "purpose" | "country">): { title: string; description?: string; optional?: boolean } {
  const meta = CHAIN_TITLES[`${r.capability}|${r.purpose}`]
  const base = meta?.title ?? `${CAPABILITY_LABEL[r.capability]} · ${r.purpose === "*" ? "any purpose" : r.purpose.replaceAll("_", " ")}`
  return { title: r.country ? `${base} · ${r.country}` : base, description: meta?.description, optional: meta?.optional }
}

export function capabilityLabel(c: Capability): string {
  return CAPABILITY_LABEL[c]
}

/* -------------------------------------------------------------------------------------------- */
/* Adapters                                                                                      */
/* -------------------------------------------------------------------------------------------- */

interface AdapterMeta {
  label: string
  description?: string
  /** Noun for the billed unit, singular ("place", "search", "page"). */
  unit?: string
}

const ADAPTERS: Record<string, AdapterMeta> = {
  kaix_maps: { label: "kaix Google Maps actor", description: "Free category and website filters; filtered rows aren't billed.", unit: "place" },
  gosom: { label: "gosom google-maps-scraper", description: "Self-hosted fast mode. Dormant.", unit: "place" },
  apify_kaix_gmaps: { label: "kaix Google Maps actor", description: "Free category and website filters; filtered rows aren't billed.", unit: "place" },
  dataforseo_maps_serp: { label: "DataForSEO Maps SERP", description: "Live, non-Apify fallback on the Standard queue.", unit: "search" },
  dataforseo_listings: { label: "DataForSEO Business Listings", description: "Sizing and counts only. Balkan data is about 180 days old.", unit: "listing" },
  apify_alfalfa_gmaps: { label: "alfalfa Maps actor", description: "Hot standby.", unit: "place" },
  apify_scraperlink_gmaps: { label: "scraperlink Maps actor", description: "Tertiary fallback. No category filter.", unit: "place" },
  apify_compass_gmaps: { label: "compass Maps actor", description: "Break-glass only.", unit: "place" },
  hr_registar_udruga: { label: "Registar udruga", description: "Croatian association register with named representatives." },
  rs_apr_open_data: { label: "APR open data", description: "Serbian business and NGO register." },
  crawlee_http: { label: "Crawlee HTTP", description: "Self-hosted crawler. Text is cached for 90 days.", unit: "page" },
  playwright_local: { label: "Playwright (local)", description: "Headless browser on the worker VM." },
  cf_browser_run: { label: "Cloudflare Browser Run", description: "Hosted headless browser.", unit: "page" },
  jina_reader: { label: "Jina Reader", description: "Hosted reader API.", unit: "page" },
  apify_scraperlink_serp: { label: "scraperlink SERP actor", description: "Runs on Apify credit with limit=10.", unit: "results page" },
  serper: { label: "Serper", description: "Real-time fallback. 2.5k free queries.", unit: "query" },
  meta_business_discovery: { label: "Meta Business Discovery", description: "Official Instagram API." },
  apify_instagram_profile: { label: "Apify Instagram profile scraper", description: "Includes about 12 recent posts.", unit: "profile" },
  scrapecreators_fb: { label: "ScrapeCreators Facebook", description: "Credits never expire.", unit: "org" },
  apify_fb_events_alfalfa: { label: "alfalfa FB events actor", description: "Lexicon × cities matrix. An LLM classifies each organiser.", unit: "event" },
  reoon: { label: "Reoon", description: "Pay-as-you-go. Catch-all flagged per address.", unit: "check" },
  linkedin_xray: { label: "Google X-ray + manual queue", description: "site:linkedin.com/in over SERP. Unresolved people go to the manual queue.", unit: "search" },
  apify_actor: { label: "Apify actor", unit: "search" },
}

const ACTOR_LABELS: Record<string, string> = {
  "harvestapi~linkedin-profile-search-by-name": "Apify harvestapi by-name",
  "alfalfa~google-maps-scraper": "alfalfa Maps actor",
  "scraperlink~google-maps-scraper": "scraperlink Maps actor",
  "compass~crawler-google-places": "compass Maps actor",
}

const ACTOR_UNITS: Record<string, string> = {
  "alfalfa~google-maps-scraper": "place",
  "scraperlink~google-maps-scraper": "place",
  "compass~crawler-google-places": "place",
}

export function adapterMeta(r: Pick<ProviderRoute, "adapter" | "params">): AdapterMeta {
  const actor = typeof r.params.actor_id === "string" ? r.params.actor_id : null
  const base = ADAPTERS[r.adapter] ?? { label: r.adapter.replaceAll("_", " ") }
  if (actor && ACTOR_LABELS[actor]) {
    const unit = ACTOR_UNITS[actor] ?? base.unit
    const description = base.description ?? (unit === "place" ? "Google Maps places actor on Apify." : "Cookie-less profile search by name.")
    return { ...base, label: ACTOR_LABELS[actor], description, unit }
  }
  return base
}

/**
 * Adapters named in docs/PLAN.md for a chain but not (yet) present in the route table. Shown as
 * "not routed" so the planned waterfall is visible; they disappear once a route exists.
 */
// The whole S1 discovery chain is in routes.yaml now (fallbacks seeded disabled, with a note).
export const PLANNED_ADAPTERS: Record<string, { adapter: string; label: string; note: string; price?: string }[]> = {}

/* -------------------------------------------------------------------------------------------- */
/* Prices                                                                                        */
/* -------------------------------------------------------------------------------------------- */

export interface UnitPrice {
  /** USD per billed unit (null = free / self-hosted). */
  perUnit: number | null
  unit: string
  /** The vendor prices per 1,000 units; show it that way. */
  per1k?: boolean
  /** Not billed itself; its calls are billed by another capability (e.g. "SERP"). */
  via?: string
  /** Extra context, e.g. "≈3 profiles per search". */
  note?: string
  /** Max charge per run, when the actor is capped. */
  maxRunUsd?: number
}

function num(v: unknown): number | null {
  return typeof v === "number" && Number.isFinite(v) ? v : null
}

/** Derive a per-unit price from route params (price_per_1k, price_per_profile, …). */
export function unitPrice(r: Pick<ProviderRoute, "adapter" | "params">): UnitPrice {
  const p = r.params
  const meta = adapterMeta(r)
  const unit = meta.unit ?? "call"
  const maxRunUsd = num(p.max_total_charge_usd) ?? undefined
  if (typeof p.serp_purpose === "string") return { perUnit: null, unit, via: "SERP" }
  const per1k = num(p.price_per_1k)
  if (per1k !== null) return { perUnit: per1k / 1000, unit, maxRunUsd, per1k: true }
  const per1kEvents = num(p.price_per_1k_events)
  if (per1kEvents !== null) return { perUnit: per1kEvents / 1000, unit: "event", maxRunUsd, per1k: true }
  for (const [key, u] of [
    ["price_per_page", "page"],
    ["price_per_profile", "profile"],
    ["price_per_org", "org"],
    ["price_per_call", "call"],
  ] as const) {
    const v = num(p[key])
    if (v !== null) return { perUnit: v, unit: u, maxRunUsd }
  }
  const perRun = num(p.price_per_run)
  const perItem = num(p.price_per_item)
  if (perRun !== null || perItem !== null) {
    const items = num(p.est_items) ?? 1
    return {
      perUnit: (perRun ?? 0) + (perItem ?? 0) * items,
      unit: "search",
      note: perItem !== null ? `$${perRun ?? 0} per search + $${perItem} per profile, ≈${items} profiles` : undefined,
      maxRunUsd,
    }
  }
  return { perUnit: null, unit }
}

/* -------------------------------------------------------------------------------------------- */
/* Health, residency, ToS                                                                        */
/* -------------------------------------------------------------------------------------------- */

export type HealthTone = "success" | "warning" | "danger"

export const CIRCUIT_META: Record<CircuitState, { label: string; description: string; icon: LucideIcon; tone: HealthTone }> = {
  closed: { label: "Healthy", description: "Circuit closed. Calls go through normally.", icon: CircleCheck, tone: "success" },
  half_open: {
    label: "Degraded",
    description: "Circuit half-open after recent failures. Probe calls decide whether it closes again.",
    icon: TriangleAlert,
    tone: "warning",
  },
  open: { label: "Open", description: "Circuit open. Calls skip to the next adapter until the cool-down ends.", icon: Ban, tone: "danger" },
}

export const RESIDENCY_LABEL: Record<Residency, string> = { eu: "EU", us: "US", cn: "CN", mixed: "Mixed" }

export const TOS_META: Record<TosClass, { label: string; description: string }> = {
  official: { label: "Official", description: "Official API or open data." },
  licensed: { label: "Licensed", description: "Commercial data licence." },
  scraping_grey: { label: "Scraping", description: "Scrapes public pages. Grey-zone terms of service; keep a fallback." },
}
