"use client"

import { RelativeTime } from "@/components/app/relative-time"
import { TONE_CLASS } from "@/components/app/status-badge"
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip"
import { CIRCUIT_META } from "@/components/settings/provider-meta"
import type { CircuitState } from "@/lib/types"
import { cn } from "@/lib/utils"

/** Circuit-breaker health: icon + label (never colour alone), details in a tooltip. */
export function HealthBadge({ state, until, className }: { state: CircuitState; until: string | null; className?: string }) {
  const meta = CIRCUIT_META[state]
  const Icon = meta.icon
  return (
    <Tooltip>
      <TooltipTrigger asChild>
        <span
          tabIndex={0}
          className={cn(
            "inline-flex h-6 shrink-0 items-center gap-1.5 rounded-full px-2 text-xs font-medium whitespace-nowrap outline-none focus-visible:ring-[3px] focus-visible:ring-ring/50",
            TONE_CLASS[meta.tone],
            className,
          )}
        >
          <Icon aria-hidden className="size-3.5" />
          {meta.label}
        </span>
      </TooltipTrigger>
      <TooltipContent className="max-w-64">
        <p>{meta.description}</p>
        {until && state !== "closed" && (
          <p className="mt-1 opacity-80">
            Cool-down ends <RelativeTime date={until} tooltip={false} />
          </p>
        )}
      </TooltipContent>
    </Tooltip>
  )
}
