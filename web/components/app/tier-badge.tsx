import { Flag } from "lucide-react"

import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip"
import { TIER_META } from "@/lib/tiers"
import type { ContactTier } from "@/lib/types"
import { cn } from "@/lib/utils"

/**
 * Contact tier badge. Restrained, distinct styling per tier; the tier code is always visible
 * text. B2 (org-published free-mail) carries a flag icon and a warning tint.
 */
const TIER_CLASS: Record<ContactTier, string> = {
  A1: "border-transparent bg-primary text-primary-foreground",
  A2: "border-brand/30 bg-brand-soft text-brand-soft-foreground",
  B1: "border-border bg-secondary text-secondary-foreground",
  B2: "border-warning/40 bg-warning-soft text-warning-soft-foreground",
  C: "border-dashed border-border bg-transparent text-foreground",
  D: "border-transparent bg-muted text-muted-foreground",
}

export interface TierBadgeProps {
  tier: ContactTier
  /** Append the short label, e.g. "A1 · Own work email". */
  showLabel?: boolean
  size?: "sm" | "default"
  /** Disable the explanatory tooltip (e.g. inside another tooltip). */
  tooltip?: boolean
  className?: string
}

export function TierBadge({ tier, showLabel = false, size = "default", tooltip = true, className }: TierBadgeProps) {
  const meta = TIER_META[tier]
  const badge = (
    <span
      data-slot="tier-badge"
      data-tier={tier}
      className={cn(
        "inline-flex shrink-0 items-center gap-1 rounded-md border font-semibold whitespace-nowrap tabular-nums",
        size === "sm" ? "h-5 px-1.5 text-[11px]" : "h-6 px-2 text-xs",
        TIER_CLASS[tier],
        className,
      )}
    >
      {meta.flagged && <Flag className={cn("shrink-0", size === "sm" ? "size-3" : "size-3.5")} aria-hidden />}
      <span>{tier}</span>
      {meta.flagged && <span className="sr-only">, free-mail address (flagged)</span>}
      {showLabel && <span className="font-medium opacity-90">· {meta.short}</span>}
    </span>
  )
  if (!tooltip) return badge
  return (
    <Tooltip>
      <TooltipTrigger asChild>
        <span tabIndex={0} className="inline-flex rounded-md outline-none focus-visible:ring-[3px] focus-visible:ring-ring/50">
          {badge}
        </span>
      </TooltipTrigger>
      <TooltipContent className="max-w-64">
        <span className="font-semibold">{tier}</span> — {meta.description}
      </TooltipContent>
    </Tooltip>
  )
}
