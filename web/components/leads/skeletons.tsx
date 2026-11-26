import { Skeleton } from "@/components/ui/skeleton"
import { cn } from "@/lib/utils"

/** Skeleton matching ExplorerTable (40px header, 56px comfortable rows) — no layout shift on swap. */
export function ExplorerTableSkeleton({ rows = 10, columns = 7, className }: { rows?: number; columns?: number; className?: string }) {
  return (
    <div className={cn("overflow-hidden rounded-xl border bg-card", className)} aria-hidden>
      <div className="flex h-10 items-center gap-6 border-b bg-muted px-4">
        {Array.from({ length: columns }).map((_, i) => (
          <Skeleton key={i} className={cn("h-3 bg-foreground/10", i === 0 ? "w-40" : "w-16")} />
        ))}
      </div>
      {Array.from({ length: rows }).map((_, r) => (
        <div key={r} className="flex h-14 items-center gap-6 border-b px-4 last:border-b-0">
          {Array.from({ length: columns }).map((_, i) => (
            <div key={i} className={cn("flex flex-col gap-1.5", i === 0 ? "w-48" : i % 3 === 0 ? "w-16" : "w-28")}>
              <Skeleton className="h-3.5 w-full" />
              {i < 3 && <Skeleton className="h-3 w-2/3" />}
            </div>
          ))}
        </div>
      ))}
    </div>
  )
}

/** Toolbar (views row + filters row) + table + pagination. */
export function ExplorerSkeleton({ rows = 10, columns = 7, filters = 7, views = true }: { rows?: number; columns?: number; filters?: number; views?: boolean }) {
  return (
    <div className="flex flex-col gap-3" aria-hidden>
      {views && (
        <div className="flex flex-wrap items-center justify-between gap-2">
          <Skeleton className="h-8 w-80 rounded-lg" />
          <div className="flex gap-2">
            <Skeleton className="size-8" />
            <Skeleton className="h-8 w-[4.5rem]" />
            <Skeleton className="h-8 w-24" />
          </div>
        </div>
      )}
      <div className="flex flex-wrap items-center gap-2">
        <Skeleton className="h-8 w-72" />
        {[96, 88, 64, 92, 56, 120, 116, 96].slice(0, filters).map((w, i) => (
          <Skeleton key={i} className="h-8" style={{ width: w }} />
        ))}
      </div>
      <ExplorerTableSkeleton rows={rows} columns={columns} />
      <div className="flex items-center justify-between">
        <Skeleton className="h-4 w-28" />
        <Skeleton className="h-8 w-56" />
      </div>
    </div>
  )
}
