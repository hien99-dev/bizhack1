import { formatUsd } from "@/lib/format"

/**
 * Spend amounts: 2 decimals for normal costs, 4 for sub-cent amounts so per-day / per-stage
 * figures such as $0.0052 don't collapse to "$0.01".
 */
export function formatSpend(value: number | null | undefined): string {
  if (value === null || value === undefined || Number.isNaN(value)) return "—"
  if (value === 0) return "$0.00"
  return Math.abs(value) < 0.01 ? formatUsd(value, { precision: "unit" }) : formatUsd(value)
}

/** Axis ticks: whole dollars from $10, cents below. */
export function formatSpendTick(value: number, max: number): string {
  if (value === 0) return "$0"
  if (max >= 10) return formatUsd(value, { precision: "whole" })
  if (max < 0.1) return formatUsd(value, { precision: "unit" })
  return formatUsd(value)
}

const PROVIDER_META: Record<string, { label: string; role: string }> = {
  openrouter: { label: "OpenRouter", role: "LLM" },
  apify: { label: "Apify", role: "Scraping actors" },
  reoon: { label: "Reoon", role: "Email verification" },
  scrapecreators: { label: "ScrapeCreators", role: "Social profiles" },
  crawlee: { label: "Crawlee", role: "Website crawler" },
  cloudflare: { label: "Cloudflare", role: "Browser rendering" },
  playwright: { label: "Playwright", role: "Browser rendering" },
  jina: { label: "Jina Reader", role: "Page extraction" },
  dataforseo: { label: "DataForSEO", role: "Maps & SERP" },
  serper: { label: "Serper", role: "SERP" },
  apr: { label: "APR", role: "Registry" },
  registar_udruga: { label: "Registar udruga", role: "Registry" },
  meta: { label: "Meta", role: "Social" },
}

export function providerLabel(provider: string): string {
  return PROVIDER_META[provider]?.label ?? provider.charAt(0).toUpperCase() + provider.slice(1)
}

export function providerRole(provider: string): string | null {
  return PROVIDER_META[provider]?.role ?? null
}
