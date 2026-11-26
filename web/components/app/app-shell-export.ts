"use client"

import { listLeadsAction } from "@/lib/data/actions"
import { isoDateInDisplayTz } from "@/lib/format"
import type { LeadFilters, LeadRow } from "@/lib/types"

/**
 * Client-side CSV export of leads (command palette → "Export leads"). Pages through the data
 * layer, writes UTF-8 with a BOM so Excel shows Cyrillic and Greek correctly, and neutralises
 * spreadsheet formulas. Nothing is sent anywhere: the file is only downloaded.
 */

const COLUMNS: { header: string; value: (r: LeadRow) => string | number | boolean | null }[] = [
  { header: "lead_id", value: (r) => r.lead_id },
  { header: "campaign", value: (r) => r.campaign_name },
  { header: "tier", value: (r) => r.tier },
  { header: "freemail_flag", value: (r) => r.tier === "B2" },
  { header: "org_name", value: (r) => r.org_name },
  { header: "org_name_latin", value: (r) => r.org_name_latn },
  { header: "country", value: (r) => r.country },
  { header: "city", value: (r) => r.city },
  { header: "website", value: (r) => r.website_url },
  { header: "person_name", value: (r) => r.person_name },
  { header: "person_role", value: (r) => r.person_role_raw ?? r.person_role },
  { header: "contact_channel", value: (r) => r.contact_channel },
  { header: "contact_value", value: (r) => r.contact_value },
  { header: "email_class", value: (r) => r.email_class },
  { header: "verify_status", value: (r) => r.contact_verify_status },
  { header: "verdict", value: (r) => r.verdict },
  { header: "confidence", value: (r) => r.confidence },
  { header: "last_event_date", value: (r) => r.last_event_date },
  { header: "evidence_quote", value: (r) => r.evidence_quote },
  { header: "evidence_quote_en", value: (r) => r.evidence_quote_en },
  { header: "evidence_url", value: (r) => r.evidence_url },
  { header: "qa_status", value: (r) => r.qa_status },
  { header: "lead_status", value: (r) => r.lead_status },
  { header: "created_at", value: (r) => r.created_at },
]

function cell(v: string | number | boolean | null): string {
  if (v === null || v === undefined) return ""
  let s = String(v)
  // CSV/formula injection: a leading = + - @ (or tab/CR) would run as a formula in spreadsheets.
  if (/^[=+\-@\t\r]/.test(s)) s = `'${s}`
  return /[",\n\r]/.test(s) ? `"${s.replaceAll('"', '""')}"` : s
}

export function leadsToCsv(rows: LeadRow[]): string {
  const lines = [COLUMNS.map((c) => c.header).join(",")]
  for (const r of rows) lines.push(COLUMNS.map((c) => cell(c.value(r))).join(","))
  return `﻿${lines.join("\r\n")}\r\n`
}

/** Fetch every lead matching `filters` (500 per page) and download them as CSV. Returns the count. */
export async function exportLeadsCsv(filters: LeadFilters = {}, fileLabel = "all"): Promise<number> {
  const rows: LeadRow[] = []
  for (let page = 1; page <= 200; page++) {
    const res = await listLeadsAction(filters, { field: "created_at", dir: "desc" }, { page, page_size: 500 })
    if (!res.ok) throw new Error(res.error)
    rows.push(...res.data.items)
    if (page >= res.data.page_count) break
  }
  if (rows.length === 0) return 0
  const blob = new Blob([leadsToCsv(rows)], { type: "text/csv;charset=utf-8" })
  const url = URL.createObjectURL(blob)
  const a = document.createElement("a")
  a.href = url
  a.download = `bizhack-leads-${fileLabel}-${isoDateInDisplayTz(Date.now())}.csv`
  document.body.appendChild(a)
  a.click()
  a.remove()
  setTimeout(() => URL.revokeObjectURL(url), 1000)
  return rows.length
}
