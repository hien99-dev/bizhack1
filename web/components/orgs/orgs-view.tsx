import type { SearchParamsRecord } from "@/components/leads/query"
import { listCampaignOptions } from "@/components/leads/server"
import { ExplorerSkeleton } from "@/components/leads/skeletons"
import { OrgsExplorer } from "@/components/orgs/orgs-explorer"
import { parseOrgsQuery } from "@/components/orgs/query"
import { loadOrgsPage } from "@/components/orgs/server"

/**
 * Server entry point for the organizations explorer (await inside <Suspense>):
 *
 *   <Suspense fallback={<OrgsViewSkeleton />}>
 *     <OrgsView searchParams={searchParams} basePath={`/campaigns/${id}/organizations`} campaignId={id} />
 *   </Suspense>
 */
export async function OrgsView({
  searchParams,
  basePath,
  campaignId,
}: {
  searchParams: Promise<SearchParamsRecord>
  basePath: string
  campaignId?: string
}) {
  const query = parseOrgsQuery(await searchParams)
  const scope = campaignId ? { campaignId } : {}
  const [data, campaigns] = await Promise.all([loadOrgsPage(query, scope), campaignId ? Promise.resolve([]) : listCampaignOptions()])
  return <OrgsExplorer data={data} query={query} basePath={basePath} scope={scope} campaigns={campaigns} />
}

export function OrgsViewSkeleton({ rows = 10 }: { rows?: number }) {
  return <ExplorerSkeleton rows={rows} columns={8} filters={8} views={false} />
}
