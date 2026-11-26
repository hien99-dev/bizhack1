import { CardSkeleton, LoadingStatus } from "@/components/app/skeletons"
import { StatGrid, StatTileSkeleton } from "@/components/app/stat-tile"
import { ChartCardSkeleton } from "@/components/charts/chart-card"

export default function Loading() {
  return (
    <div className="flex flex-col gap-4">
      <LoadingStatus label="Loading campaign overview" />
      <StatGrid columns={5}>
        {Array.from({ length: 5 }).map((_, i) => (
          <StatTileSkeleton key={i} className="min-h-[118px]" />
        ))}
      </StatGrid>
      <div className="grid gap-4 xl:grid-cols-5">
        <ChartCardSkeleton height={392} withFooter className="xl:col-span-3" />
        <ChartCardSkeleton height={340} withFooter className="xl:col-span-2" />
      </div>
      <div className="grid gap-4 xl:grid-cols-5">
        <ChartCardSkeleton height={336} className="xl:col-span-3" />
        <ChartCardSkeleton height={336} className="xl:col-span-2" />
      </div>
      <div className="grid gap-4 lg:grid-cols-5">
        <CardSkeleton lines={6} className="lg:col-span-3" />
        <CardSkeleton lines={6} className="lg:col-span-2" />
      </div>
    </div>
  )
}
