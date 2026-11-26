import { TIER_META } from "@/lib/tiers"
import { CONTACT_TIERS, type ContactTier, type UniverseEstimate } from "@/lib/types"

import type { WizardValues } from "./wizard-model"

/**
 * Client-side feasibility + cost forecast for the wizard. Deliberately simple and explainable:
 * it starts from the universe estimate (size, qualify rate, website share, scan cost per 1k orgs)
 * and applies a few documented multipliers. The compiled spec carries the server's own estimate.
 */

export interface Range {
  low: number
  high: number
}

export interface Forecast {
  universe: number
  /** Orgs expected to meet the condition across the whole universe. */
  qualified: Range
  /** Max counted leads the universe can yield (before the target caps it). */
  maxLeads: Range
  /** Leads expected for this campaign: min(target, maxLeads). */
  expectedLeads: Range
  /** Expected leads per tier (high case), for the tier mix bar. */
  byTier: { tier: ContactTier; count: number; counted: boolean }[]
  /** Share of found leads at or above the minimum tier. */
  countedShare: number
  /** Orgs that must be scanned to hit the target (capped by the universe). */
  orgsToScan: Range
  cost: Range
  costPerLead: Range
  /** Leads the budget can pay for at the forecast cost per lead. */
  affordableLeads: Range
  feasibility: "on_track" | "tight" | "short"
  budgetFit: "ok" | "tight" | "over"
  assumptions: string[]
}

/** Baseline tier mix of found leads (from pilot runs). */
const BASE_MIX: Record<ContactTier, number> = { A1: 0.1, A2: 0.1, B1: 0.3, B2: 0.21, C: 0.23, D: 0.06 }

const RECENCY_FACTOR = (months: number) => (months <= 6 ? 0.8 : months <= 12 ? 1 : months <= 24 ? 1.15 : 1.2)

const CONTACT_RATE: Record<WizardValues["linkedin_mode"], number> = { xray: 0.78, apify: 0.82, off: 0.7 }

/** People-stage cost per qualified org and person searched (S9 waterfall + LinkedIn mode). */
const PEOPLE_COST: Record<WizardValues["linkedin_mode"], number> = { xray: 0.0075 + 0.0005 * 2, apify: 0.0075 + 0.004 + 0.002 * 3, off: 0.006 }
const EMAIL_COST_PER_PERSON = 0.006
const SOCIAL_RESCUE_PER_ORG = 0.0023 + 0.0075
const ESCALATION_COST = 0.004
const COMPILE_COST = 0.38
const REVERSE_FB_EVENTS: Range = { low: 3, high: 5 }

function tierMix(v: WizardValues, withWebsite: number): Record<ContactTier, number> {
  const mix = { ...BASE_MIX }
  // Social-first universes (few websites) publish more free-mail addresses.
  const shift = Math.max(0, 1 - withWebsite) * 0.15
  mix.B1 -= shift
  mix.B2 += shift
  if (v.linkedin_mode === "off") {
    mix.C -= 0.08
    mix.D += 0.08
  } else if (v.linkedin_mode === "apify") {
    mix.C += 0.02
    mix.D -= 0.02
  }
  const total = CONTACT_TIERS.reduce((s, t) => s + Math.max(0, mix[t]), 0)
  return Object.fromEntries(CONTACT_TIERS.map((t) => [t, Math.max(0, mix[t]) / total])) as Record<ContactTier, number>
}

const r = (n: number) => Math.round(n)
const r2 = (n: number) => Math.round(n * 100) / 100

export function computeForecast(v: WizardValues, u: UniverseEstimate): Forecast {
  const levers = v.levers
  const target = Number.isFinite(v.lead_target) && v.lead_target > 0 ? v.lead_target : 0
  const budget = Number.isFinite(v.budget_usd) ? v.budget_usd : 0
  const recency = RECENCY_FACTOR(v.recency_months)
  const noSite = Math.max(0, 1 - u.with_website_share)

  // Coverage: orgs we can actually judge. Without a website, social rescue recovers most of them.
  const coverage = u.with_website_share + noSite * (levers.social_rescue ? 0.7 : 0.25)
  const leverBoost = 1 + (levers.reverse_fb_events ? 0.08 : 0) + (levers.llm_escalation ? 0.04 : 0) + (levers.ticket_portals ? 0.03 : 0) + (levers.registry_text ? 0.03 : 0)
  const q = (rate: number) => Math.min(0.95, rate * recency * coverage * leverBoost)
  const qLow = q(u.est_qualified_rate.low)
  const qHigh = q(u.est_qualified_rate.high)

  const mix = tierMix(v, u.with_website_share)
  const minRank = v.min_contact_tier ? TIER_META[v.min_contact_tier].rank : Infinity
  const countedShare = CONTACT_TIERS.reduce((s, t) => s + (TIER_META[t].rank <= minRank ? mix[t] : 0), 0)
  const contact = CONTACT_RATE[v.linkedin_mode]
  // Leads per qualified org: 1 when counting orgs; with "every person", ~60% of extra slots fill.
  const perOrg = v.lead_unit === "person" ? 1 + (Math.min(v.max_people_per_org, v.personas.length) - 1) * 0.6 : 1

  const yieldLow = qLow * contact * countedShare * perOrg
  const yieldHigh = qHigh * contact * countedShare * perOrg
  const maxLeads = { low: r(u.total * yieldLow * 0.92), high: r(u.total * yieldHigh) }
  const expectedLeads = { low: Math.min(target, maxLeads.low), high: Math.min(target, maxLeads.high) }

  // Orgs to scan to reach the target: optimistic uses the high yield.
  const orgsToScan = {
    low: Math.min(u.total, yieldHigh > 0 ? Math.ceil(target / yieldHigh) : u.total),
    high: Math.min(u.total, yieldLow > 0 ? Math.ceil(target / (yieldLow * 0.92)) : u.total),
  }

  const scanPerOrg = { low: u.est_cost_per_1k_orgs_usd.low / 1000, high: u.est_cost_per_1k_orgs_usd.high / 1000 }
  const rescuePerOrg = levers.social_rescue ? noSite * SOCIAL_RESCUE_PER_ORG : 0
  const people = Math.min(v.max_people_per_org, Math.max(1, v.personas.length))
  const perQualified = PEOPLE_COST[v.linkedin_mode] * (1 + (people - 1) * 0.5) + EMAIL_COST_PER_PERSON * people + (levers.llm_escalation ? 0.15 * ESCALATION_COST : 0)
  const fixed = { low: COMPILE_COST + (levers.reverse_fb_events ? REVERSE_FB_EVENTS.low : 0), high: COMPILE_COST + (levers.reverse_fb_events ? REVERSE_FB_EVENTS.high : 0) }
  const cost = {
    low: r2(orgsToScan.low * (scanPerOrg.low + rescuePerOrg) + orgsToScan.low * qHigh * perQualified + fixed.low),
    high: r2(orgsToScan.high * (scanPerOrg.high + rescuePerOrg) + orgsToScan.high * qLow * perQualified * 1.15 + fixed.high),
  }
  const costPerLead = {
    low: expectedLeads.high > 0 ? cost.low / expectedLeads.high : 0,
    high: expectedLeads.low > 0 ? cost.high / expectedLeads.low : cost.high,
  }
  const affordableLeads = {
    low: costPerLead.high > 0 ? Math.floor(budget / costPerLead.high) : 0,
    high: costPerLead.low > 0 ? Math.floor(budget / costPerLead.low) : 0,
  }

  const byTier = CONTACT_TIERS.map((t) => ({
    tier: t,
    count: r((expectedLeads.high / Math.max(countedShare, 0.0001)) * mix[t]),
    counted: TIER_META[t].rank <= minRank,
  }))

  const feasibility = maxLeads.low >= target ? "on_track" : maxLeads.high >= target ? "tight" : "short"
  const budgetFit = cost.high <= budget ? "ok" : cost.low <= budget ? "tight" : "over"

  const assumptions = [
    `Qualify rate ${pct(u.est_qualified_rate.low)}–${pct(u.est_qualified_rate.high)} for these organisation types, ×${recency.toFixed(2)} for a ${v.recency_months}-month window.`,
    `${pct(u.with_website_share)} have a website${levers.social_rescue ? "; social rescue recovers ~70% of the rest" : "; without social rescue ~25% of the rest can be judged"}.`,
    `${pct(contact)} of qualified orgs yield a named contact with ${v.linkedin_mode === "off" ? "LinkedIn off" : v.linkedin_mode === "apify" ? "Apify actors" : "Google X-ray"}.`,
    `Scanning costs $${u.est_cost_per_1k_orgs_usd.low.toFixed(2)}–$${u.est_cost_per_1k_orgs_usd.high.toFixed(2)} per 1k orgs; people + email ≈ $${perQualified.toFixed(3)} per qualified org.`,
    `Includes the one-off spec compile ($${COMPILE_COST.toFixed(2)})${levers.reverse_fb_events ? " and the reverse FB-events cap ($3–$5)" : ""}.`,
  ]

  return {
    universe: u.total,
    qualified: { low: r(u.total * qLow), high: r(u.total * qHigh) },
    maxLeads,
    expectedLeads,
    byTier,
    countedShare,
    orgsToScan,
    cost,
    costPerLead,
    affordableLeads,
    feasibility,
    budgetFit,
    assumptions,
  }
}

/** "12–40", or a single value when both ends round to the same display. */
export function formatRange(r: Range, fmt: (n: number) => string): string {
  const a = fmt(r.low)
  const b = fmt(r.high)
  return a === b ? a : `${a}–${b}`
}

function pct(n: number): string {
  return `${Math.round(n * 100)}%`
}
