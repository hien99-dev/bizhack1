import { personaLabel } from "@/lib/seed/personas"
import { TIER_META } from "@/lib/tiers"
import type { LeadRow } from "@/lib/types"

/**
 * CSV export of leads. UTF-8 with a BOM so Excel opens Cyrillic and Greek correctly; cells that
 * start with = + - @ (or a tab / CR) are prefixed with an apostrophe to block formula injection.
 */

const COLUMNS: { header: string; value: (r: LeadRow) => string | number | boolean | null | undefined }[] = [
  { header: "lead_id", value: (r) => r.lead_id },
  { header: "tier", value: (r) => r.tier },
  { header: "tier_label", value: (r) => TIER_META[r.tier].short },
  { header: "org_name", value: (r) => r.org_name },
  { header: "org_name_latin", value: (r) => r.org_name_latn },
  { header: "country", value: (r) => r.country },
  { header: "city", value: (r) => r.city },
  { header: "website", value: (r) => r.website_url },
  { header: "person_name", value: (r) => r.person_name },
  { header: "role_local", value: (r) => r.person_role_raw },
  { header: "role", value: (r) => r.person_role },
  { header: "persona", value: (r) => (r.persona_key ? personaLabel(r.persona_key) : null) },
  { header: "contact_channel", value: (r) => r.contact_channel },
  { header: "contact", value: (r) => r.contact_value },
  { header: "email_class", value: (r) => r.email_class },
  { header: "verify_status", value: (r) => r.contact_verify_status },
  { header: "contact_provenance", value: (r) => r.contact_provenance },
  { header: "contact_source_url", value: (r) => r.contact_source_url },
  { header: "linkedin_url", value: (r) => r.person_linkedin_url },
  { header: "verdict", value: (r) => r.verdict },
  { header: "confidence", value: (r) => r.confidence },
  { header: "last_event_date", value: (r) => r.last_event_date },
  { header: "evidence_quote", value: (r) => r.evidence_quote },
  { header: "evidence_quote_en", value: (r) => r.evidence_quote_en },
  { header: "evidence_url", value: (r) => r.evidence_url },
  { header: "campaign", value: (r) => r.campaign_name },
  { header: "qa_status", value: (r) => r.qa_status },
  { header: "lead_status", value: (r) => r.lead_status },
  { header: "created_at", value: (r) => r.created_at },
]

function cell(v: string | number | boolean | null | undefined): string {
  if (v === null || v === undefined) return ""
  let s = String(v)
  if (/^[=+\-@\t\r]/.test(s)) s = `'${s}`
  return /[",\r\n]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s
}

export function leadsToCsv(rows: LeadRow[]): string {
  const lines = [COLUMNS.map((c) => c.header).join(",")]
  for (const r of rows) lines.push(COLUMNS.map((c) => cell(c.value(r))).join(","))
  return `﻿${lines.join("\r\n")}\r\n`
}
