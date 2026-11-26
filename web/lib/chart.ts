import type { ChartConfig } from "@/components/ui/chart"
import { TIER_META } from "@/lib/tiers"
import { CONTACT_TIERS, PIPELINE_STAGES, type ContactTier, type PipelineStage } from "@/lib/types"

/**
 * Fixed entity → colour assignments for charts. Colour follows the entity, never its rank, so a
 * stage or provider looks the same on every screen and under every filter. Slots are CSS vars from
 * globals.css (validated categorical order; light slots 3–5 need direct labels or a table view).
 */

export const STAGE_LABEL: Record<PipelineStage, string> = {
  compile: "Compile",
  discovery: "Discovery",
  crawl: "Crawl",
  prefilter: "Prefilter",
  qualify: "Qualify (LLM)",
  social: "Social",
  people: "People",
  email: "Email",
}

const STAGE_SLOT: Record<PipelineStage, number> = {
  discovery: 1,
  crawl: 2,
  qualify: 3,
  social: 4,
  people: 5,
  email: 6,
  compile: 7,
  prefilter: 8,
}

export const stageColor = (stage: PipelineStage) => `var(--chart-${STAGE_SLOT[stage]})`

/** shadcn ChartConfig for per-stage series (keys = PipelineStage). */
export const STAGE_CHART_CONFIG: ChartConfig = Object.fromEntries(
  PIPELINE_STAGES.map((s) => [s, { label: STAGE_LABEL[s], color: stageColor(s) }]),
)

const PROVIDER_SLOT: Record<string, number> = {
  openrouter: 1,
  apify: 2,
  crawlee: 3,
  reoon: 4,
  scrapecreators: 5,
  dataforseo: 6,
  serper: 7,
  cloudflare: 8,
}

/** Known providers get a fixed slot; anything else is neutral grey (fold into "Other"). */
export const providerColor = (provider: string) =>
  PROVIDER_SLOT[provider] ? `var(--chart-${PROVIDER_SLOT[provider]})` : "var(--muted-foreground)"

export function providerChartConfig(providers: string[]): ChartConfig {
  return Object.fromEntries(providers.map((p) => [p, { label: p, color: providerColor(p) }]))
}

/** Tiers are ordinal: one hue (brand indigo), darkest = best. Text labels always accompany it. */
const TIER_SHADE: Record<ContactTier, string> = {
  A1: "color-mix(in oklch, var(--primary) 100%, transparent)",
  A2: "color-mix(in oklch, var(--primary) 82%, var(--background))",
  B1: "color-mix(in oklch, var(--primary) 64%, var(--background))",
  B2: "color-mix(in oklch, var(--warning) 85%, var(--background))",
  C: "color-mix(in oklch, var(--primary) 42%, var(--background))",
  D: "color-mix(in oklch, var(--muted-foreground) 45%, var(--background))",
}

export const tierColor = (tier: ContactTier) => TIER_SHADE[tier]

export const TIER_CHART_CONFIG: ChartConfig = Object.fromEntries(
  CONTACT_TIERS.map((t) => [t, { label: `${t} · ${TIER_META[t].short}`, color: tierColor(t) }]),
)
