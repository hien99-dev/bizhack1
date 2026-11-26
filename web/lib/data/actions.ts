"use server"

import { unstable_rethrow } from "next/navigation"
import { refresh } from "next/cache"
import { z } from "zod"

import { DataSourceError, getDataSource, type RerunStage } from "@/lib/data"
import {
  appSettingsPatchSchema,
  campaignInputSchema,
  campaignLimitsSchema,
  campaignStatusSchema,
  countryCodeSchema,
  icpKeySchema,
  idSchema,
  leadFiltersSchema,
  leadSortSchema,
  leadStatusSchema,
  modelRoutePatchSchema,
  orgFiltersSchema,
  orgSortSchema,
  pageRequestSchema,
  providerRoutePatchSchema,
  qaStatusSchema,
} from "@/lib/schemas"
import type {
  AppSettings,
  Campaign,
  CampaignChange,
  CampaignInput,
  CampaignSpecPreview,
  CampaignStatus,
  CountryCode,
  IcpKey,
  LeadDetail,
  LeadFilters,
  LeadRow,
  LeadSort,
  LeadStatus,
  ModelRoute,
  ModelRoutePatch,
  OrgDetail,
  OrgFilters,
  OrgRow,
  OrgSort,
  PageRequest,
  Paginated,
  PipelineCommand,
  ProviderRoute,
  ProviderRoutePatch,
  QaStatus,
  SearchResult,
  UniverseEstimate,
} from "@/lib/types"

/**
 * Client-callable Server Actions over the DataSource. Every action validates its arguments and
 * returns an ActionResult instead of throwing, so Client Components can show inline errors and
 * toasts. Mutations refresh the current route so Server Components re-render with fresh data.
 */

export type ActionResult<T> = { ok: true; data: T } | { ok: false; error: string; code?: DataSourceError["code"] }

async function run<T>(fn: () => Promise<T>, opts: { mutation?: boolean } = {}): Promise<ActionResult<T>> {
  try {
    const data = await fn()
    if (opts.mutation) refresh()
    return { ok: true, data }
  } catch (err) {
    // Next.js control flow (prerender interrupts, notFound, redirects) must propagate.
    unstable_rethrow(err)
    if (err instanceof z.ZodError) {
      return { ok: false, error: err.issues[0]?.message ?? "Invalid input", code: "invalid" }
    }
    if (err instanceof DataSourceError) return { ok: false, error: err.message, code: err.code }
    console.error("[actions]", err)
    return { ok: false, error: "Something went wrong. Please try again.", code: "upstream" }
  }
}

/* Reads (for interactive client components) --------------------------------------------------- */

export async function searchAction(q: string, opts?: { limit?: number; types?: SearchResult["type"][] }): Promise<ActionResult<SearchResult[]>> {
  return run(() => {
    const query = z.string().max(200).parse(q)
    const o = z
      .object({ limit: z.number().int().min(1).max(50).optional(), types: z.array(z.enum(["campaign", "org", "lead"])).optional() })
      .optional()
      .parse(opts)
    return getDataSource().search(query, o)
  })
}

export async function listLeadsAction(filters?: LeadFilters, sort?: LeadSort, page?: PageRequest): Promise<ActionResult<Paginated<LeadRow>>> {
  return run(() =>
    getDataSource().listLeads(
      leadFiltersSchema.optional().parse(filters),
      leadSortSchema.optional().parse(sort),
      pageRequestSchema.optional().parse(page),
    ),
  )
}

export async function getLeadAction(id: string): Promise<ActionResult<LeadDetail | null>> {
  return run(() => getDataSource().getLead(idSchema.parse(id)))
}

export async function listOrgsAction(filters?: OrgFilters, sort?: OrgSort, page?: PageRequest): Promise<ActionResult<Paginated<OrgRow>>> {
  return run(() =>
    getDataSource().listOrgs(
      orgFiltersSchema.optional().parse(filters),
      orgSortSchema.optional().parse(sort),
      pageRequestSchema.optional().parse(page),
    ),
  )
}

export async function getOrgAction(id: string, opts?: { campaignId?: string }): Promise<ActionResult<OrgDetail | null>> {
  return run(() => getDataSource().getOrg(idSchema.parse(id), z.object({ campaignId: idSchema.optional() }).optional().parse(opts)))
}

export async function getUniverseEstimateAction(country: CountryCode, icps: IcpKey[]): Promise<ActionResult<UniverseEstimate>> {
  return run(() => getDataSource().getUniverseEstimate(countryCodeSchema.parse(country), z.array(icpKeySchema).min(1).parse(icps)))
}

export async function compileSpecPreviewAction(input: CampaignInput): Promise<ActionResult<CampaignSpecPreview>> {
  return run(() => getDataSource().compileSpecPreview(campaignInputSchema.parse(input)))
}

/* Mutations ----------------------------------------------------------------------------------- */

export async function createCampaignAction(input: CampaignInput): Promise<ActionResult<CampaignChange>> {
  return run(() => getDataSource().createCampaign(campaignInputSchema.parse(input)), { mutation: true })
}

export async function updateCampaignStatusAction(id: string, status: CampaignStatus): Promise<ActionResult<CampaignChange>> {
  return run(() => getDataSource().updateCampaignStatus(idSchema.parse(id), campaignStatusSchema.parse(status)), { mutation: true })
}

export async function updateCampaignLimitsAction(
  id: string,
  patch: { budget_usd?: number; lead_target?: number; max_cpl_usd?: number | null },
): Promise<ActionResult<Campaign>> {
  return run(() => getDataSource().updateCampaignLimits(idSchema.parse(id), campaignLimitsSchema.parse(patch)), { mutation: true })
}

export async function releaseBatchAction(campaignId: string, n: number): Promise<ActionResult<{ released: number; command: PipelineCommand | null }>> {
  return run(() => getDataSource().releaseBatch(idSchema.parse(campaignId), z.number().int().min(1).max(5000).parse(n)), { mutation: true })
}

export async function requeueOrgAction(
  campaignId: string,
  orgId: string,
  fromStage?: RerunStage,
): Promise<ActionResult<PipelineCommand | null>> {
  return run(
    () =>
      getDataSource().requeueOrg(
        idSchema.parse(campaignId),
        idSchema.parse(orgId),
        z.enum(["crawl", "prefilter", "qualify", "social", "people", "email"]).optional().parse(fromStage),
      ),
    { mutation: true },
  )
}

export async function updateLeadStatusAction(id: string, status: LeadStatus): Promise<ActionResult<LeadRow>> {
  return run(() => getDataSource().updateLeadStatus(idSchema.parse(id), leadStatusSchema.parse(status)), { mutation: true })
}

export async function updateLeadQaAction(id: string, qa_status: QaStatus, reason?: string): Promise<ActionResult<LeadRow>> {
  return run(
    () => getDataSource().updateLeadQa(idSchema.parse(id), qaStatusSchema.parse(qa_status), z.string().max(500).optional().parse(reason)),
    { mutation: true },
  )
}

export async function updateProviderRouteAction(id: string, patch: ProviderRoutePatch): Promise<ActionResult<ProviderRoute>> {
  return run(() => getDataSource().updateProviderRoute(idSchema.parse(id), providerRoutePatchSchema.parse(patch)), { mutation: true })
}

export async function updateModelRouteAction(id: string, patch: ModelRoutePatch): Promise<ActionResult<ModelRoute>> {
  return run(() => getDataSource().updateModelRoute(idSchema.parse(id), modelRoutePatchSchema.parse(patch)), { mutation: true })
}

export async function updateAppSettingsAction(patch: Partial<AppSettings>): Promise<ActionResult<AppSettings>> {
  return run(() => getDataSource().updateAppSettings(appSettingsPatchSchema.parse(patch)), { mutation: true })
}

/* Pipeline commands --------------------------------------------------------------------------- */

/** Poll a queued pipeline command (the UI shows "queued" until it is done or failed). */
export async function getCommandAction(id: string): Promise<ActionResult<PipelineCommand | null>> {
  return run(() => getDataSource().getCommand(idSchema.parse(id)))
}
