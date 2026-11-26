import "server-only"

import { getDataSource } from "@/lib/data"
import type { LeadDetail, ManualTaskInput, ManualTaskKind } from "@/lib/types"

/**
 * Manual work queue (table manual_task): leads a human should call, message on LinkedIn or
 * research. Builds one task per lead (with the inputs the human needs) and hands them to the data
 * source, which skips leads that already have an open task of the same kind.
 */

export type QueueableKind = Extract<ManualTaskKind, "call" | "linkedin" | "research">

export interface EnqueueResult {
  created: number
  /** Leads skipped because they lack the channel (no phone / no LinkedIn) or are already queued. */
  skipped_missing: number
  skipped_duplicate: number
}

function payloadFor(kind: QueueableKind, d: LeadDetail): Record<string, unknown> | null {
  const phone =
    d.contacts.find((c) => c.channel === "phone" && c.person_id === d.lead.person_id)?.value ??
    d.contacts.find((c) => c.channel === "phone")?.value ??
    d.org.phones_e164[0] ??
    d.lead.phone ??
    null
  const linkedin = d.person?.linkedin_url ?? null
  if (kind === "call" && !phone) return null
  if (kind === "linkedin" && !linkedin) return null
  return {
    org_name: d.org.name_orig,
    person_name: d.person?.full_name ?? null,
    role: d.person?.role_raw ?? null,
    tier: d.lead.tier,
    contact: d.lead.contact_value,
    phone,
    linkedin_url: linkedin,
    website_url: d.org.website_url,
    source: "console:leads",
  }
}

export async function enqueueManualTasks(details: LeadDetail[], kind: QueueableKind): Promise<EnqueueResult> {
  const tasks: ManualTaskInput[] = []
  let skipped_missing = 0
  for (const d of details) {
    const payload = payloadFor(kind, d)
    if (!payload) {
      skipped_missing++
      continue
    }
    tasks.push({ kind, campaign_id: d.lead.campaign_id, org_id: d.lead.org_id, lead_id: d.lead.lead_id, person_id: d.lead.person_id, payload })
  }
  if (!tasks.length) return { created: 0, skipped_missing, skipped_duplicate: 0 }
  const res = await getDataSource().createManualTasks(tasks)
  return { created: res.created, skipped_missing, skipped_duplicate: res.skipped_duplicate }
}
