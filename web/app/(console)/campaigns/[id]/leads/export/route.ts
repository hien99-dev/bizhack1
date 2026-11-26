import { getDataSource } from "@/lib/data"
import { TIER_META } from "@/lib/tiers"
import { CONTACT_TIERS, type LeadRow } from "@/lib/types"

/**
 * GET /campaigns/[id]/leads/export[?tier=A1,A2] — the campaign's leads as UTF-8 CSV (with BOM so
 * Excel keeps Cyrillic / Greek intact). Read-only: exporting does not change lead status.
 */

const COLUMNS: { header: string; value: (l: LeadRow) => string | number | boolean | null }[] = [
  { header: "lead_id", value: (l) => l.lead_id },
  { header: "tier", value: (l) => l.tier },
  { header: "tier_label", value: (l) => TIER_META[l.tier].short },
  { header: "freemail_flag", value: (l) => TIER_META[l.tier].flagged },
  { header: "counted", value: (l) => l.counted },
  { header: "org_name", value: (l) => l.org_name },
  { header: "org_name_latin", value: (l) => l.org_name_latn },
  { header: "country", value: (l) => l.country },
  { header: "city", value: (l) => l.city },
  { header: "website", value: (l) => l.website_url },
  { header: "person_name", value: (l) => l.person_name },
  { header: "person_role_original", value: (l) => l.person_role_raw },
  { header: "person_role", value: (l) => l.person_role },
  { header: "persona", value: (l) => l.persona_key },
  { header: "person_linkedin", value: (l) => l.person_linkedin_url },
  { header: "contact_channel", value: (l) => l.contact_channel },
  { header: "contact_value", value: (l) => l.contact_value },
  { header: "email_class", value: (l) => l.email_class },
  { header: "verify_status", value: (l) => l.contact_verify_status },
  { header: "contact_provenance", value: (l) => l.contact_provenance },
  { header: "contact_source_url", value: (l) => l.contact_source_url },
  { header: "verdict", value: (l) => l.verdict },
  { header: "confidence", value: (l) => l.confidence },
  { header: "last_event_date", value: (l) => l.last_event_date },
  { header: "evidence_quote_original", value: (l) => l.evidence_quote },
  { header: "evidence_quote_english", value: (l) => l.evidence_quote_en },
  { header: "evidence_url", value: (l) => l.evidence_url },
  { header: "evidence_verified", value: (l) => l.evidence_verified },
  { header: "qa_status", value: (l) => l.qa_status },
  { header: "lead_status", value: (l) => l.lead_status },
  { header: "found_at", value: (l) => l.created_at },
]

function cell(v: string | number | boolean | null): string {
  if (v === null || v === undefined) return ""
  let s = String(v)
  // Neutralise spreadsheet formula injection from scraped text.
  if (/^[=+\-@\t\r]/.test(s)) s = `'${s}`
  return /[",\r\n]/.test(s) ? `"${s.replaceAll('"', '""')}"` : s
}

function slug(s: string): string {
  return (
    s
      .normalize("NFKD")
      .replace(/[^\w\s-]/g, "")
      .trim()
      .replace(/\s+/g, "-")
      .toLowerCase()
      .slice(0, 60) || "campaign"
  )
}

export async function GET(request: Request, { params }: { params: Promise<{ id: string }> }) {
  const { id } = await params
  const ds = getDataSource()
  const campaign = await ds.getCampaign(id)
  if (!campaign) return new Response("Campaign not found", { status: 404 })

  const tierParam = new URL(request.url).searchParams.get("tier") ?? ""
  const tiers = tierParam
    .split(",")
    .map((t) => t.trim())
    .filter((t): t is (typeof CONTACT_TIERS)[number] => (CONTACT_TIERS as readonly string[]).includes(t))

  const rows: LeadRow[] = []
  for (let page = 1; page <= 200; page++) {
    const res = await ds.listLeads({ campaign_id: id, tier: tiers.length ? tiers : undefined }, { field: "tier", dir: "asc" }, { page, page_size: 500 })
    rows.push(...res.items)
    if (page >= res.page_count) break
  }

  const lines = [COLUMNS.map((c) => c.header).join(","), ...rows.map((l) => COLUMNS.map((c) => cell(c.value(l))).join(","))]
  const body = `﻿${lines.join("\r\n")}\r\n`
  const date = new Date().toISOString().slice(0, 10)
  return new Response(body, {
    headers: {
      "Content-Type": "text/csv; charset=utf-8",
      "Content-Disposition": `attachment; filename="${slug(campaign.name)}-leads-${date}.csv"`,
      "Cache-Control": "no-store",
    },
  })
}
