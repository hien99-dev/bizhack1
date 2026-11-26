import { PageContainer, PageHeaderSkeleton } from "@/components/app/page-header"
import { CardSkeleton, LoadingStatus } from "@/components/app/skeletons"
import { StatGrid, StatTileSkeleton } from "@/components/app/stat-tile"
import { Skeleton } from "@/components/ui/skeleton"

export default function Loading() {
  return (
    <PageContainer>
      <LoadingStatus label="Loading organization" />
      <PageHeaderSkeleton withBreadcrumbs />
      <div className="-mt-2 flex gap-2" aria-hidden>
        <Skeleton className="h-7 w-40" />
        <Skeleton className="h-7 w-48" />
      </div>
      <StatGrid columns={4}>
        {Array.from({ length: 4 }).map((_, i) => (
          <StatTileSkeleton key={i} />
        ))}
      </StatGrid>
      <div className="flex h-10 items-center gap-4 border-b" aria-hidden>
        {[72, 76, 108, 60, 64].map((w, i) => (
          <Skeleton key={i} className="h-4" style={{ width: w }} />
        ))}
      </div>
      <div className="grid gap-4 lg:grid-cols-3">
        <CardSkeleton lines={6} className="lg:col-span-2" />
        <CardSkeleton lines={6} />
      </div>
    </PageContainer>
  )
}
