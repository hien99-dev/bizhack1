import { LoadingStatus, TableSkeleton } from "@/components/app/skeletons"
import { Skeleton } from "@/components/ui/skeleton"

export default function Loading() {
  return (
    <div className="flex flex-col gap-3">
      <LoadingStatus label="Loading organizations" />
      <div className="flex flex-wrap items-center gap-2" aria-hidden>
        <Skeleton className="h-8 w-64" />
        <Skeleton className="h-8 w-24" />
        <Skeleton className="h-8 w-24" />
        <Skeleton className="ml-auto h-4 w-16" />
      </div>
      <TableSkeleton rows={10} columns={7} />
    </div>
  )
}
