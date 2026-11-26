import data from "@/lib/seed/generated/routes.json"
import type { Capability, ModelEndpoint, ModelRoute, ProviderRoute, ReasoningLevel, Residency, TosClass } from "@/lib/types"

/**
 * Seed provider/model routes, generated from pipeline/src/bizhack/gateway/routes.yaml
 * (scripts/gen-seeds.mjs) — the same rows `bizhack db seed-routes` writes to provider_route /
 * model_route. Used by the mock data source; the Postgres data source reads the tables.
 *
 * routes.yaml has no residency / ToS / PII / cap columns, so the mock fills them from the small
 * per-adapter table below (UI-only extras; the database leaves them null until an operator sets
 * them).
 */
export type ProviderRouteSeed = Omit<ProviderRoute, "id" | "created_at" | "updated_at" | "circuit_until">
export type ModelRouteSeed = Omit<ModelRoute, "id" | "created_at" | "updated_at">

interface AdapterExtras {
  residency: Residency | null
  tos_class: TosClass | null
  pii_allowed: boolean
  daily_cap_usd: number | null
}

const EXTRAS: Record<string, AdapterExtras> = {
  kaix_maps: { residency: "us", tos_class: "scraping_grey", pii_allowed: false, daily_cap_usd: 10 },
  dataforseo_maps_serp: { residency: "eu", tos_class: "licensed", pii_allowed: false, daily_cap_usd: 10 },
  dataforseo_listings: { residency: "eu", tos_class: "licensed", pii_allowed: false, daily_cap_usd: 5 },
  apify_actor: { residency: "us", tos_class: "scraping_grey", pii_allowed: false, daily_cap_usd: 5 },
  gosom: { residency: "eu", tos_class: "scraping_grey", pii_allowed: false, daily_cap_usd: null },
  apify_scraperlink_serp: { residency: "us", tos_class: "scraping_grey", pii_allowed: false, daily_cap_usd: 5 },
  serper: { residency: "us", tos_class: "licensed", pii_allowed: false, daily_cap_usd: 2 },
  reoon: { residency: "us", tos_class: "licensed", pii_allowed: true, daily_cap_usd: 3 },
  linkedin_xray: { residency: "us", tos_class: "scraping_grey", pii_allowed: true, daily_cap_usd: 2 },
  apify_instagram_profile: { residency: "us", tos_class: "scraping_grey", pii_allowed: false, daily_cap_usd: 5 },
}

const NO_EXTRAS: AdapterExtras = { residency: null, tos_class: null, pii_allowed: false, daily_cap_usd: null }

export const PROVIDER_ROUTE_SEEDS: ProviderRouteSeed[] = data.provider.map((r) => {
  const extras = EXTRAS[r.adapter] ?? NO_EXTRAS
  return {
    capability: r.capability as Capability,
    purpose: r.purpose,
    country: null,
    rank: r.rank,
    provider: r.provider,
    adapter: r.adapter,
    params: r.params as Record<string, unknown>,
    enabled: r.enabled,
    circuit_state: "closed",
    ...extras,
    // LinkedIn people searches carry names: they may process PII even through Apify.
    pii_allowed: extras.pii_allowed || r.capability === "linkedin",
    note: r.note,
  }
})

const PROMPT_VERSIONS: Record<string, string> = {
  qualify: "qualify@v3",
  qualify_escalate: "qualify@v3",
  extract_people: "people@v2",
  compile: "compile@v1",
  vision: "vision@v1",
  draft_email: "draft@v1",
}

export const MODEL_ROUTE_SEEDS: ModelRouteSeed[] = data.model.map((r) => ({
  purpose: r.purpose,
  rank: r.rank,
  endpoint: r.endpoint as ModelEndpoint,
  model_id: r.model_id,
  provider_params: r.provider_params as Record<string, unknown>,
  reasoning: r.reasoning as ReasoningLevel,
  max_tokens: r.max_tokens,
  price_in_per_mtok: r.price_in_per_mtok,
  price_out_per_mtok: r.price_out_per_mtok,
  prompt_version: PROMPT_VERSIONS[r.purpose] ?? null,
  eval_run_id: null,
  last_eval: null,
  enabled: r.enabled,
  note: r.note,
}))
