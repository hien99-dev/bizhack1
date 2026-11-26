import { Skeleton } from "@/components/ui/skeleton"
import { cn } from "@/lib/utils"

/** Table-shaped skeleton (header + rows) that matches DataTable's row height. */
export function TableSkeleton({ rows = 8, columns = 5, className }: { rows?: number; columns?: number; className?: string }) {
  return (
    <div className={cn("overflow-hidden rounded-xl border bg-card", className)} aria-hidden>
      <div className="flex h-10 items-center gap-4 border-b bg-muted/40 px-4">
        {Array.from({ length: columns }).map((_, i) => (
          <Skeleton key={i} className={cn("h-3", i === 0 ? "w-40" : "w-20")} />
        ))}
      </div>
      {Array.from({ length: rows }).map((_, r) => (
        <div key={r} className="flex h-12 items-center gap-4 border-b px-4 last:border-b-0">
          {Array.from({ length: columns }).map((_, i) => (
            <Skeleton key={i} className={cn("h-4", i === 0 ? "w-48" : i % 2 ? "w-16" : "w-24")} />
          ))}
        </div>
      ))}
    </div>
  )
}

/** Card-shaped skeleton for panels and charts. */
export function CardSkeleton({ className, lines = 3, chart = false }: { className?: string; lines?: number; chart?: boolean }) {
  return (
    <div className={cn("flex flex-col gap-4 rounded-xl border bg-card p-5", className)} aria-hidden>
      <Skeleton className="h-5 w-40" />
      {chart ? (
        <Skeleton className="h-48 w-full" />
      ) : (
        Array.from({ length: lines }).map((_, i) => <Skeleton key={i} className={cn("h-4", i === lines - 1 ? "w-2/3" : "w-full")} />)
      )}
    </div>
  )
}

/** Screen-reader-only live status for loading regions. */
export function LoadingStatus({ label = "Loading" }: { label?: string }) {
  return (
    <span role="status" className="sr-only">
      {label}…
    </span>
  )
}
