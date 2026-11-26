import { RelativeTime } from "@/components/app/format"
import { TONE_CLASS } from "@/components/app/status-badge"
import { Skeleton } from "@/components/ui/skeleton"
import type { ActivityEvent } from "@/lib/types"
import { cn } from "@/lib/utils"

import { ACTIVITY_KIND_META } from "../_lib/activity"

/** Vertical event list: kind icon, title + detail, actor, relative time (absolute in tooltip). */
export function ActivityFeed({ events, className, dense = false }: { events: ActivityEvent[]; className?: string; dense?: boolean }) {
  return (
    <ol className={cn("relative flex flex-col", className)} aria-label="Campaign activity">
      {events.map((e, i) => {
        const meta = ACTIVITY_KIND_META[e.kind]
        const Icon = meta.icon
        const last = i === events.length - 1
        return (
          <li key={e.id} className="relative flex gap-3 pb-4 last:pb-0">
            {!last && <span aria-hidden className="absolute top-8 bottom-0 left-[13px] w-px bg-border" />}
            <span aria-hidden className={cn("relative z-[1] mt-0.5 flex size-[27px] shrink-0 items-center justify-center rounded-full", TONE_CLASS[meta.tone])}>
              <Icon className="size-3.5" />
            </span>
            <div className="flex min-w-0 flex-1 flex-col gap-0.5">
              <div className="flex flex-wrap items-baseline justify-between gap-x-3">
                <p className="min-w-0 text-sm font-medium">
                  <span className="sr-only">{meta.label}: </span>
                  {e.title}
                </p>
                <RelativeTime date={e.at} className="text-xs text-muted-foreground" />
              </div>
              {(e.detail || e.actor) && (
                <p className={cn("text-sm text-muted-foreground text-pretty", dense && "line-clamp-2")}>
                  {e.detail}
                  {e.detail && e.actor ? " · " : ""}
                  {e.actor && <span>by {e.actor}</span>}
                </p>
              )}
            </div>
          </li>
        )
      })}
    </ol>
  )
}

export function ActivityFeedSkeleton({ rows = 6 }: { rows?: number }) {
  return (
    <div className="flex flex-col gap-4" aria-hidden>
      {Array.from({ length: rows }).map((_, i) => (
        <div key={i} className="flex gap-3">
          <Skeleton className="size-[27px] rounded-full" />
          <div className="flex flex-1 flex-col gap-1.5">
            <Skeleton className="h-4 w-2/3" />
            <Skeleton className="h-3.5 w-1/2" />
          </div>
        </div>
      ))}
    </div>
  )
}
