"use server"

import { unstable_rethrow } from "next/navigation"
import { refresh } from "next/cache"
import { z } from "zod"

import { leadsToCsv } from "@/components/leads/csv"
import { enqueueManualTasks, type EnqueueResult, type QueueableKind } from "@/components/leads/manual-queue"
import { parseLeadsQuery, type LeadsScope } from "@/components/leads/query"
import { MAX_LEADS, selectLeadRows, selectLeadRowsById } from "@/components/leads/server"
import { DataSourceError, getDataSource } from "@/lib/data"
import type { ActionResult } from "@/lib/data/actions"
import { isoDateInDisplayTz } from "@/lib/format"
import { idSchema, leadStatusSchema, qaStatusSchema } from "@/lib/schemas"
import type { LeadDetail, LeadStatus, OrgCost, OrgIdentifier, QaStatus } from "@/lib/types"

/**
 * Server Actions for the leads explorer and the lead detail sheet. Same conventions as
 * lib/data/actions.ts: validate input, never throw, return ActionResult; mutations refresh().
 */

async function run<T>(fn: () => Promise<T>, opts: { mutation?: boolean } = {}): Promise<ActionResult<T>> {
  try {
    const data = await fn()
    if (opts.mutation) refresh()
    return { ok: true, data }
  } catch (err) {
    // Next.js control flow (prerender interrupts, notFound, redirects) must propagate.
    unstable_rethrow(err)
    if (err instanceof z.ZodError) return { ok: false, error: err.issues[0]?.message ?? "Invalid input", code: "invalid" }
    if (err instanceof DataSourceError) return { ok: false, error: err.message, code: err.code }
    console.error("[leads/actions]", err)
    return { ok: false, error: "Something went wrong. Please try again.", code: "upstream" }
  }
}

const idsSchema = z.array(idSchema).min(1, "Select at least one lead").max(MAX_LEADS)
const paramsSchema = z.record(z.string().max(32), z.string().max(500))
const scopeSchema = z.object({ campaignId: idSchema.optional() }).optional()

/** Run per-lead reads in small batches. */
async function inBatches<T, R>(items: T[], fn: (item: T) => Promise<R>, size = 25): Promise<R[]> {
  const out: R[] = []
  for (let i = 0; i < items.length; i += size) out.push(...(await Promise.all(items.slice(i, i + size).map(fn))))
  return out
}

/* Reads ----------------------------------------------------------------------------------------- */

export interface LeadSheetData {
  detail: LeadDetail
  /** Provider spend for this org within the lead's campaign. */
  costs: OrgCost[]
  identifiers: OrgIdentifier[]
  /** Leads at this org in this campaign (the org's cost is shared between them). */
  leads_at_org: number
}

export async function getLeadSheetAction(id: string): Promise<ActionResult<LeadSheetData | null>> {
  return run(async () => {
    const ds = getDataSource()
    const detail = await ds.getLead(idSchema.parse(id))
    if (!detail) return null
    const org = await ds.getOrg(detail.lead.org_id, { campaignId: detail.lead.campaign_id })
    return {
      detail,
      costs: org?.costs ?? [],
      identifiers: org?.identifiers ?? [],
      leads_at_org: Math.max(1, detail.siblings.length + 1),
    }
  })
}

/** Lead ids matching the URL query (for "select all N matching"). */
export async function listLeadIdsAction(params: Record<string, string>, scope?: LeadsScope): Promise<ActionResult<string[]>> {
  return run(async () => {
    const rows = await selectLeadRows(parseLeadsQuery(paramsSchema.parse(params)), scopeSchema.parse(scope))
    return rows.map((r) => r.lead_id)
  })
}

/* Export ---------------------------------------------------------------------------------------- */

export interface LeadsCsvExport {
  csv: string
  filename: string
  count: number
  /** Exported leads still in status "ready" (candidates for "Mark as exported"). */
  ready_ids: string[]
}

/** CSV of the selected leads (ids) or of every lead matching the URL query (params). */
export async function exportLeadsCsvAction(input: { ids?: string[]; params?: Record<string, string>; scope?: LeadsScope }): Promise<ActionResult<LeadsCsvExport>> {
  return run(async () => {
    const scope = scopeSchema.parse(input.scope)
    const rows = input.ids
      ? await selectLeadRowsById(idsSchema.parse(input.ids), scope)
      : await selectLeadRows(parseLeadsQuery(paramsSchema.parse(input.params ?? {})), scope)
    if (rows.length === 0) throw new DataSourceError("invalid", "There are no leads to export")
    const date = isoDateInDisplayTz(Date.now())
    return {
      csv: leadsToCsv(rows),
      filename: `bizhack-leads-${date}-${rows.length}.csv`,
      count: rows.length,
      ready_ids: rows.filter((r) => r.lead_status === "ready").map((r) => r.lead_id),
    }
  })
}

/* Bulk mutations -------------------------------------------------------------------------------- */

export async function bulkUpdateLeadQaAction(ids: string[], qa_status: QaStatus, reason?: string): Promise<ActionResult<{ updated: number }>> {
  return run(
    async () => {
      const list = idsSchema.parse(ids)
      const status = qaStatusSchema.parse(qa_status)
      const why = z.string().trim().max(500).optional().parse(reason) || undefined
      const res = await getDataSource().bulkUpdateLeadQa(list, status, why)
      if (res.updated === 0) throw new DataSourceError("not_found", "None of the selected leads exist any more")
      return { updated: res.updated }
    },
    { mutation: true },
  )
}

export async function bulkUpdateLeadStatusAction(ids: string[], status: LeadStatus): Promise<ActionResult<{ updated: number }>> {
  return run(
    async () => {
      const list = idsSchema.parse(ids)
      const next = leadStatusSchema.parse(status)
      const res = await getDataSource().bulkUpdateLeadStatus(list, next)
      if (res.updated === 0) throw new DataSourceError("not_found", "None of the selected leads exist any more")
      return { updated: res.updated }
    },
    { mutation: true },
  )
}

export async function addLeadsToManualQueueAction(ids: string[], kind: QueueableKind): Promise<ActionResult<EnqueueResult>> {
  return run(
    async () => {
      const list = idsSchema.parse(ids)
      const k = z.enum(["call", "linkedin", "research"]).parse(kind)
      const ds = getDataSource()
      const details = (await inBatches(list, (id) => ds.getLead(id))).filter((d): d is LeadDetail => d !== null)
      if (details.length === 0) throw new DataSourceError("not_found", "None of the selected leads exist any more")
      return enqueueManualTasks(details, k)
    },
    { mutation: true },
  )
}
