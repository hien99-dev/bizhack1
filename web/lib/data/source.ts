import type {
  ActivityEvent,
  AppSettings,
  BulkResult,
  Campaign,
  CampaignChange,
  CampaignFunnel,
  CampaignInput,
  CampaignSpec,
  CampaignSpecPreview,
  CampaignSpend,
  CampaignStatus,
  CampaignSummary,
  CountryCode,
  CountryPack,
  IcpDef,
  IcpKey,
  LeadDetail,
  LeadFilters,
  LeadRow,
  LeadSort,
  LeadStatus,
  ManualTaskInput,
  ModelRoute,
  ModelRoutePatch,
  OrgDetail,
  OrgFilters,
  OrgRow,
  OrgSort,
  PageRequest,
  Paginated,
  PersonaDef,
  PipelineCommand,
  CommandStatus,
  ProviderRoute,
  ProviderRoutePatch,
  QaStatus,
  SearchResult,
  SpendOverview,
  TierBreakdown,
  UniverseEstimate,
} from "@/lib/types"

/** Thrown by data sources for expected failures (404, invalid transition, API errors). */
export class DataSourceError extends Error {
  readonly code: "not_found" | "invalid" | "conflict" | "upstream" | "unauthorized"
  readonly status: number

  constructor(code: DataSourceError["code"], message: string, status?: number) {
    super(message)
    this.name = "DataSourceError"
    this.code = code
    this.status =
      status ??
      { not_found: 404, invalid: 400, conflict: 409, upstream: 502, unauthorized: 401 }[code]
  }
}

/** Re-run entry points of an org within a campaign (command org.rerun_stage payload.stage). */
export type RerunStage = "crawl" | "prefilter" | "qualify" | "social" | "people" | "email"

/**
 * The console's data contract. Server-only: call it from Server Components, Route Handlers or
 * Server Actions (see lib/data/actions.ts for client-callable wrappers).
 *
 * Reads never throw for "not found" — they return null. Mutations throw DataSourceError.
 *
 * Pipeline actions (start / pause / resume / cancel / release / compile / org re-run) are requests
 * to the workers: the Postgres source inserts a row into the `command` outbox and returns it with
 * status "pending"; the campaign changes once `bizhack worker commands` has run it (poll
 * getCommand). The mock applies them at once and returns the command as "done".
 */
export interface DataSource {
  readonly kind: "mock" | "postgres"

  /* Campaigns ------------------------------------------------------------------------------- */
  listCampaigns(filters?: { status?: CampaignStatus[]; country?: CountryCode[]; q?: string }): Promise<CampaignSummary[]>
  getCampaign(id: string): Promise<CampaignSummary | null>
  /** Creates a draft campaign with spec v1 and queues campaign.compile (the pipeline's S0 compile). */
  createCampaign(input: CampaignInput): Promise<CampaignChange>
  /**
   * Valid transitions: draft→approved, approved→draft (console-only), approved→running (start),
   * running→paused (pause), paused|budget_blocked→running (resume), *→done (cancel). The last four
   * are pipeline commands.
   */
  updateCampaignStatus(id: string, status: CampaignStatus): Promise<CampaignChange>
  /** Raise/lower budget or lead target (unblocks budget_blocked when budget > spend). */
  updateCampaignLimits(id: string, patch: { budget_usd?: number; lead_target?: number; max_cpl_usd?: number | null }): Promise<Campaign>
  /** S0 compile without persisting (wizard preview). */
  compileSpecPreview(input: CampaignInput): Promise<CampaignSpecPreview>
  /** Current (latest) spec of a campaign, or a specific version. */
  getCampaignSpec(campaignId: string, version?: number): Promise<CampaignSpec | null>
  listCampaignActivity(campaignId: string, opts?: { limit?: number }): Promise<ActivityEvent[]>
  /** Release the next N orgs by priority (manual "release N"). `released` is 0 while queued. */
  releaseBatch(campaignId: string, n: number): Promise<{ released: number; command: PipelineCommand | null }>

  /* Pipeline commands (outbox) -------------------------------------------------------------- */
  getCommand(id: string): Promise<PipelineCommand | null>
  /** Newest first. */
  listCommands(campaignId: string, opts?: { limit?: number; status?: CommandStatus[] }): Promise<PipelineCommand[]>

  /* Funnel, spend, tiers -------------------------------------------------------------------- */
  getCampaignFunnel(campaignId: string): Promise<CampaignFunnel | null>
  /** Spend by stage, provider and day. `days` limits by_day to the last N days (default: whole run). */
  getCampaignSpend(campaignId: string, opts?: { days?: number }): Promise<CampaignSpend | null>
  /** Tier mix + cost per lead per tier. Omit campaignId for the whole workspace. */
  getTierBreakdown(campaignId?: string): Promise<TierBreakdown>
  /** Workspace-wide spend (settings → budgets). */
  getSpendOverview(opts?: { days?: number }): Promise<SpendOverview>

  /* Leads ----------------------------------------------------------------------------------- */
  listLeads(filters?: LeadFilters, sort?: LeadSort, page?: PageRequest): Promise<Paginated<LeadRow>>
  getLead(id: string): Promise<LeadDetail | null>
  updateLeadStatus(id: string, status: LeadStatus): Promise<LeadRow>
  updateLeadQa(id: string, qa_status: QaStatus, reason?: string): Promise<LeadRow>
  /** One statement for many leads; ids that don't exist are reported in `missing`. */
  bulkUpdateLeadStatus(ids: string[], status: LeadStatus): Promise<BulkResult>
  bulkUpdateLeadQa(ids: string[], qa_status: QaStatus, reason?: string): Promise<BulkResult>

  /* Orgs ------------------------------------------------------------------------------------ */
  listOrgs(filters?: OrgFilters, sort?: OrgSort, page?: PageRequest): Promise<Paginated<OrgRow>>
  /** Full org view; `campaignId` selects which membership the timeline/verdict describe. */
  getOrg(id: string, opts?: { campaignId?: string }): Promise<OrgDetail | null>
  /** Re-run an org from a stage (default: qualify) — queues org.rerun_stage. */
  requeueOrg(campaignId: string, orgId: string, fromStage?: RerunStage): Promise<PipelineCommand | null>

  /* Manual queue ---------------------------------------------------------------------------- */
  /**
   * Adds manual_task rows. A task for a lead that already has an open / in-progress task of the
   * same kind is skipped (counted in skipped_duplicate).
   */
  createManualTasks(tasks: ManualTaskInput[]): Promise<{ created: number; skipped_duplicate: number }>

  /* Settings -------------------------------------------------------------------------------- */
  listProviderRoutes(): Promise<ProviderRoute[]>
  updateProviderRoute(id: string, patch: ProviderRoutePatch): Promise<ProviderRoute>
  listModelRoutes(): Promise<ModelRoute[]>
  updateModelRoute(id: string, patch: ModelRoutePatch): Promise<ModelRoute>
  getAppSettings(): Promise<AppSettings>
  updateAppSettings(patch: Partial<AppSettings>): Promise<AppSettings>

  /* Reference data (wizard) ----------------------------------------------------------------- */
  listCountries(): Promise<CountryPack[]>
  listIcps(): Promise<IcpDef[]>
  /** Persona definitions; titles filtered to `country` when given. */
  listPersonas(country?: CountryCode): Promise<PersonaDef[]>
  getUniverseEstimate(country: CountryCode, icps: IcpKey[]): Promise<UniverseEstimate>

  /* Search (command palette) ---------------------------------------------------------------- */
  /** Script-insensitive search over campaigns, orgs and leads. */
  search(q: string, opts?: { limit?: number; types?: SearchResult["type"][] }): Promise<SearchResult[]>
}
