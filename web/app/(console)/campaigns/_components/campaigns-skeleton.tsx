import { TableSkeleton } from "@/components/app/skeletons"
import { StatGrid, StatTileSkeleton } from "@/components/app/stat-tile"
import { Skeleton } from "@/components/ui/skeleton"

/** Same geometry as the loaded campaigns overview: stat tiles, filter toolbar, table. */
export function CampaignsOverviewSkeleton() {
  return (
    <>
      <StatGrid>
        {Array.from({ length: 4 }).map((_, i) => (
          <StatTileSkeleton key={i} />
        ))}
      </StatGrid>
      <div className="flex flex-col gap-3" aria-hidden>
        <div className="flex flex-wrap items-center gap-2">
          <Skeleton className="h-8 w-full sm:w-72" />
          <Skeleton className="h-8 w-24" />
          <Skeleton className="h-8 w-26" />
          <Skeleton className="ml-auto h-4 w-24" />
        </div>
        <TableSkeleton rows={8} columns={8} />
      </div>
    </>
  )
}
