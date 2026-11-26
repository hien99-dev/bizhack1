import { LeadsExplorer } from "@/components/leads/leads-explorer"
import { parseLeadsQuery, type SearchParamsRecord } from "@/components/leads/query"
import { listCampaignOptions, loadLeadsPage } from "@/components/leads/server"
import { ExplorerSkeleton } from "@/components/leads/skeletons"

/**
 * Server entry point for the leads explorer. Await inside a <Suspense> boundary:
 *
 *   <Suspense fallback={<LeadsViewSkeleton />}>
 *     <LeadsView searchParams={searchParams} basePath={`/campaigns/${id}/leads`} campaignId={id} />
 *   </Suspense>
 */
export async function LeadsView({
  searchParams,
  basePath,
  campaignId,
  toolbarExport = true,
}: {
  searchParams: Promise<SearchParamsRecord>
  basePath: string
  /** Scope the explorer to one campaign (hides the campaign filter and column). */
  campaignId?: string
  toolbarExport?: boolean
}) {
  const query = parseLeadsQuery(await searchParams)
  const scope = campaignId ? { campaignId } : {}
  const [data, campaigns] = await Promise.all([loadLeadsPage(query, scope), campaignId ? Promise.resolve([]) : listCampaignOptions()])
  return <LeadsExplorer data={data} query={query} basePath={basePath} scope={scope} campaigns={campaigns} toolbarExport={toolbarExport} />
}

/** Matches the explorer's toolbar + table so the swap causes no layout shift. */
export function LeadsViewSkeleton({ rows = 10 }: { rows?: number }) {
  return <ExplorerSkeleton rows={rows} columns={7} filters={8} />
}
