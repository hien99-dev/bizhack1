import { LoadingStatus } from "@/components/app/skeletons"
import { StatGrid, StatTileSkeleton } from "@/components/app/stat-tile"
import { Skeleton } from "@/components/ui/skeleton"
import { cn } from "@/lib/utils"

/** Card with a header and N table-like rows (route tables). */
function RouteCardSkeleton({ rows = 3, className }: { rows?: number; className?: string }) {
  return (
    <div className={cn("overflow-hidden rounded-xl border bg-card", className)} aria-hidden>
      <div className="flex items-start gap-3 border-b px-5 py-4">
        <Skeleton className="size-8 rounded-lg" />
        <div className="flex flex-1 flex-col gap-2">
          <Skeleton className="h-4 w-40" />
          <Skeleton className="h-3 w-96 max-w-full" />
        </div>
      </div>
      <div className="h-10 border-b bg-muted/40" />
      {Array.from({ length: rows }).map((_, i) => (
        <div key={i} className="flex h-[76px] items-center gap-6 border-b px-5 last:border-b-0">
          <Skeleton className="h-6 w-16" />
          <div className="flex flex-1 flex-col gap-2">
            <Skeleton className="h-4 w-48" />
            <Skeleton className="h-3 w-64 max-w-full" />
          </div>
          <Skeleton className="hidden h-4 w-24 md:block" />
          <Skeleton className="hidden h-6 w-20 md:block" />
          <Skeleton className="hidden h-4 w-16 lg:block" />
          <Skeleton className="h-8 w-24" />
          <Skeleton className="h-5 w-8 rounded-full" />
        </div>
      ))}
    </div>
  )
}

/** Card of label/control rows (settings forms). */
function FormCardSkeleton({ rows = 3 }: { rows?: number }) {
  return (
    <div className="flex flex-col gap-4 rounded-xl border bg-card p-5" aria-hidden>
      <div className="flex flex-col gap-2">
        <Skeleton className="h-4 w-40" />
        <Skeleton className="h-3 w-72 max-w-full" />
      </div>
      {Array.from({ length: rows }).map((_, i) => (
        <div key={i} className="grid gap-3 border-t pt-4 md:grid-cols-[1fr_22rem] md:gap-8">
          <div className="flex flex-col gap-2">
            <Skeleton className="h-4 w-32" />
            <Skeleton className="h-3 w-64 max-w-full" />
          </div>
          <Skeleton className="h-9 w-full" />
        </div>
      ))}
    </div>
  )
}

export function ProvidersSkeleton() {
  return (
    <div className="flex flex-col gap-6">
      <LoadingStatus label="Loading provider routes" />
      <StatGrid columns={4}>
        {Array.from({ length: 4 }).map((_, i) => (
          <StatTileSkeleton key={i} />
        ))}
      </StatGrid>
      <div className="-mt-2 flex flex-wrap gap-1.5" aria-hidden>
        {Array.from({ length: 6 }).map((_, i) => (
          <Skeleton key={i} className="h-7 w-28 rounded-full" />
        ))}
      </div>
      <RouteCardSkeleton rows={4} />
      <RouteCardSkeleton rows={2} />
    </div>
  )
}

export function ModelsSkeleton() {
  return (
    <div className="flex flex-col gap-6">
      <LoadingStatus label="Loading model routes" />
      <StatGrid columns={4}>
        {Array.from({ length: 4 }).map((_, i) => (
          <StatTileSkeleton key={i} />
        ))}
      </StatGrid>
      <Skeleton className="h-[92px] w-full rounded-xl" />
      <RouteCardSkeleton rows={2} />
      <RouteCardSkeleton rows={2} />
    </div>
  )
}

export function BudgetsSkeleton() {
  return (
    <div className="flex flex-col gap-6">
      <LoadingStatus label="Loading budgets" />
      <StatGrid columns={4}>
        {Array.from({ length: 4 }).map((_, i) => (
          <StatTileSkeleton key={i} />
        ))}
      </StatGrid>
      <div className="flex flex-col gap-4 rounded-xl border bg-card p-5" aria-hidden>
        <Skeleton className="h-4 w-48" />
        <Skeleton className="h-10 w-56" />
        <Skeleton className="h-3 w-full rounded-full" />
      </div>
      <FormCardSkeleton rows={3} />
      <RouteCardSkeleton rows={4} />
    </div>
  )
}

export function GeneralSkeleton() {
  return (
    <div className="flex flex-col gap-6">
      <LoadingStatus label="Loading settings" />
      <FormCardSkeleton rows={1} />
      <FormCardSkeleton rows={3} />
      <FormCardSkeleton rows={2} />
    </div>
  )
}
