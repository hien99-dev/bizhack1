import { LoadingStatus, TableSkeleton } from "@/components/app/skeletons"
import { Skeleton } from "@/components/ui/skeleton"

export default function Loading() {
  return (
    <div className="flex flex-col gap-3">
      <LoadingStatus label="Loading leads" />
      <div className="flex flex-wrap items-center gap-2" aria-hidden>
        <Skeleton className="h-8 w-64" />
        {Array.from({ length: 6 }).map((_, i) => (
          <Skeleton key={i} className="h-8 w-14" />
        ))}
        <Skeleton className="ml-auto h-8 w-28" />
      </div>
      <TableSkeleton rows={10} columns={8} />
    </div>
  )
}
