"use client"

import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip"
import { icpLabel } from "@/lib/seed/icps"
import type { IcpKey } from "@/lib/types"
import { cn } from "@/lib/utils"

/** ICP chips that show the first `max` types and fold the rest into a "+N" chip with a tooltip. */
export function IcpChips({ icps, max = 2, className }: { icps: IcpKey[]; max?: number; className?: string }) {
  const shown = icps.slice(0, max)
  const rest = icps.slice(max)
  return (
    <div className={cn("flex min-w-0 items-center gap-1", className)}>
      {shown.map((k) => (
        <span
          key={k}
          className="inline-flex h-5 max-w-36 min-w-0 shrink items-center truncate rounded-sm border bg-muted/50 px-1.5 text-[11px] font-medium text-foreground/90"
          title={icpLabel(k)}
        >
          <span className="truncate">{icpLabel(k)}</span>
        </span>
      ))}
      {rest.length > 0 && (
        <Tooltip>
          <TooltipTrigger asChild>
            <button
              type="button"
              className="inline-flex h-5 shrink-0 items-center rounded-sm border border-dashed px-1.5 text-[11px] font-medium text-muted-foreground tabular-nums outline-none hover:text-foreground focus-visible:ring-[3px] focus-visible:ring-ring/50"
              aria-label={`${rest.length} more: ${rest.map(icpLabel).join(", ")}`}
            >
              +{rest.length}
            </button>
          </TooltipTrigger>
          <TooltipContent className="max-w-64">{rest.map(icpLabel).join(" · ")}</TooltipContent>
        </Tooltip>
      )}
    </div>
  )
}
