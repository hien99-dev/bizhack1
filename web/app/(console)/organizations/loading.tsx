import { PageContainer, PageHeaderSkeleton } from "@/components/app/page-header"
import { LoadingStatus } from "@/components/app/skeletons"
import { StatGrid, StatTileSkeleton } from "@/components/app/stat-tile"
import { OrgsViewSkeleton } from "@/components/orgs/orgs-view"

export default function Loading() {
  return (
    <PageContainer>
      <LoadingStatus label="Loading organizations" />
      <PageHeaderSkeleton withActions={false} />
      <StatGrid columns={4}>
        {Array.from({ length: 4 }).map((_, i) => (
          <StatTileSkeleton key={i} />
        ))}
      </StatGrid>
      <OrgsViewSkeleton />
    </PageContainer>
  )
}
