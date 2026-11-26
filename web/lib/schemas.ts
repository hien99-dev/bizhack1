import { z } from "zod"

import {
  CAMPAIGN_STATUSES,
  CONTACT_TIERS,
  COUNTRY_CODES,
  ICP_KEYS,
  LEAD_STATUSES,
  LINKEDIN_MODES,
  ORG_STATUSES,
  PERSONA_KEYS,
  QA_STATUSES,
  VERDICTS,
} from "@/lib/types"

/**
 * Zod schemas for user input. Used by forms (react-hook-form + zodResolver) and to validate
 * Server Action arguments — Server Actions are public endpoints, so never trust their input.
 */

export const countryCodeSchema = z.enum(COUNTRY_CODES)
export const icpKeySchema = z.enum(ICP_KEYS)
export const personaKeySchema = z.enum(PERSONA_KEYS)
export const campaignStatusSchema = z.enum(CAMPAIGN_STATUSES)
export const contactTierSchema = z.enum(CONTACT_TIERS)
export const leadStatusSchema = z.enum(LEAD_STATUSES)
export const qaStatusSchema = z.enum(QA_STATUSES)
export const orgStatusSchema = z.enum(ORG_STATUSES)
export const verdictSchema = z.enum(VERDICTS)

export const leversSchema = z.object({
  social_rescue: z.boolean().optional(),
  reverse_fb_events: z.boolean().optional(),
  ticket_portals: z.boolean().optional(),
  registry_text: z.boolean().optional(),
  llm_escalation: z.boolean().optional(),
})

export const campaignInputSchema = z.object({
  name: z.string().trim().min(3, "Use at least 3 characters").max(120, "Keep it under 120 characters"),
  country: countryCodeSchema,
  icp_keys: z.array(icpKeySchema).min(1, "Pick at least one organisation type").max(8),
  condition_text: z.string().trim().min(10, "Describe the condition in a sentence").max(600),
  personas: z.array(personaKeySchema).min(1, "Pick at least one persona").max(8),
  lead_target: z.number().int("Whole numbers only").min(1, "At least 1 lead").max(10_000),
  lead_unit: z.enum(["org", "person"]).optional(),
  min_contact_tier: contactTierSchema.nullable().optional(),
  budget_usd: z.number().min(0, "Budget can't be negative").max(100_000),
  max_cpl_usd: z.number().positive().max(1_000).nullable().optional(),
  recency_months: z.number().int().min(1).max(60),
  linkedin_mode: z.enum(LINKEDIN_MODES),
  levers: leversSchema,
  max_people_per_org: z.number().int().min(1).max(3).optional(),
  /** S1 discovery areas: pack city names (any script) or typed town names; empty = whole country. */
  areas: z.array(z.string().trim().min(1).max(80)).max(50, "Pick at most 50 areas").optional(),
  max_places: z.number().int("Whole numbers only").min(1, "At least 1 place").max(100_000, "Up to 100,000 places").nullable().optional(),
  duplicated_from: z.string().uuid().nullable().optional(),
  deadline: z.iso.date().nullable().optional(),
})
export type CampaignInputValues = z.infer<typeof campaignInputSchema>

export const campaignLimitsSchema = z.object({
  budget_usd: z.number().min(0).max(100_000).optional(),
  lead_target: z.number().int().min(1).max(10_000).optional(),
  max_cpl_usd: z.number().positive().max(1_000).nullable().optional(),
})

export const pageRequestSchema = z.object({
  page: z.number().int().min(1),
  page_size: z.number().int().min(1).max(500),
})

export const leadFiltersSchema = z.object({
  campaign_id: z.string().max(64).optional(),
  country: z.array(countryCodeSchema).optional(),
  tier: z.array(contactTierSchema).optional(),
  lead_status: z.array(leadStatusSchema).optional(),
  qa_status: z.array(qaStatusSchema).optional(),
  persona_key: z.array(personaKeySchema).optional(),
  counted: z.boolean().optional(),
  icp_type: z.array(icpKeySchema).optional(),
  has_linkedin: z.boolean().optional(),
  freemail_only: z.boolean().optional(),
  q: z.string().max(200).optional(),
})

export const leadSortSchema = z.object({
  field: z.enum(["created_at", "tier", "score", "org_name", "country", "confidence", "last_event_date"]),
  dir: z.enum(["asc", "desc"]),
})

export const orgFiltersSchema = z.object({
  campaign_id: z.string().max(64).optional(),
  country: z.array(countryCodeSchema).optional(),
  icp_type: z.array(icpKeySchema).optional(),
  status: z.array(orgStatusSchema).optional(),
  verdict: z.array(verdictSchema).optional(),
  prefilter_band: z.array(z.enum(["strong", "weak", "none"])).optional(),
  has_website: z.boolean().optional(),
  has_leads: z.boolean().optional(),
  q: z.string().max(200).optional(),
})

export const orgSortSchema = z.object({
  field: z.enum(["name", "country", "updated_at", "status", "confidence", "cost_usd", "p_qual"]),
  dir: z.enum(["asc", "desc"]),
})

export const providerRoutePatchSchema = z.object({
  enabled: z.boolean().optional(),
  rank: z.number().int().min(0).max(100).optional(),
  daily_cap_usd: z.number().min(0).max(10_000).nullable().optional(),
  params: z.record(z.string(), z.unknown()).optional(),
  circuit_state: z.enum(["closed", "open", "half_open"]).optional(),
  pii_allowed: z.boolean().optional(),
})

export const modelRoutePatchSchema = z.object({
  enabled: z.boolean().optional(),
  rank: z.number().int().min(0).max(100).optional(),
  reasoning: z.enum(["off", "low", "medium", "high"]).optional(),
  max_tokens: z.number().int().min(1).max(200_000).nullable().optional(),
})

export const appSettingsPatchSchema = z.object({
  workspace_name: z.string().trim().min(1).max(80).optional(),
  default_country: countryCodeSchema.optional(),
  default_recency_months: z.number().int().min(1).max(60).optional(),
  default_linkedin_mode: z.enum(LINKEDIN_MODES).optional(),
  monthly_budget_usd: z.number().min(0).max(1_000_000).optional(),
  default_campaign_budget_usd: z.number().min(0).max(100_000).optional(),
  budget_alert_threshold: z.number().min(0.1).max(1).optional(),
  qa_sample_rate: z.number().min(0).max(1).optional(),
  qa_min_precision: z.number().min(0).max(1).optional(),
})

export const idSchema = z.string().min(1).max(64)
