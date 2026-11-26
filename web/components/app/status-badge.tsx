import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip"
import {
  CAMPAIGN_STATUS_META,
  LEAD_STATUS_META,
  ORG_STATUS_META,
  QA_STATUS_META,
  VERDICT_META,
  type StatusMeta,
  type StatusTone,
} from "@/lib/status"
import type { CampaignStatus, LeadStatus, OrgStatus, QaStatus, Verdict } from "@/lib/types"
import { cn } from "@/lib/utils"

export const TONE_CLASS: Record<StatusTone, string> = {
  neutral: "bg-secondary text-secondary-foreground",
  muted: "bg-muted text-muted-foreground",
  progress: "bg-brand-soft text-brand-soft-foreground",
  info: "bg-brand-soft text-brand-soft-foreground",
  success: "bg-success-soft text-success-soft-foreground",
  warning: "bg-warning-soft text-warning-soft-foreground",
  danger: "bg-danger-soft text-danger-soft-foreground",
}

/** Icon colour for the "plain" variant (text stays in the foreground ink). */
export const TONE_ICON_CLASS: Record<StatusTone, string> = {
  neutral: "text-muted-foreground",
  muted: "text-muted-foreground",
  progress: "text-brand",
  info: "text-brand",
  success: "text-success",
  warning: "text-warning",
  danger: "text-danger",
}

export type StatusBadgeProps = (
  | { kind: "org"; status: OrgStatus }
  | { kind: "campaign"; status: CampaignStatus }
  | { kind: "verdict"; status: Verdict }
  | { kind: "lead"; status: LeadStatus }
  | { kind: "qa"; status: QaStatus }
) & {
  /** soft = tinted pill (default) · plain = icon + text, for dense tables. */
  variant?: "soft" | "plain"
  size?: "sm" | "default"
  /** Show the status description in a tooltip. */
  tooltip?: boolean
  className?: string
}

export function statusMeta(props: Pick<StatusBadgeProps, "kind" | "status">): StatusMeta {
  switch (props.kind) {
    case "org":
      return ORG_STATUS_META[props.status as OrgStatus]
    case "campaign":
      return CAMPAIGN_STATUS_META[props.status as CampaignStatus]
    case "verdict":
      return VERDICT_META[props.status as Verdict]
    case "lead":
      return LEAD_STATUS_META[props.status as LeadStatus]
    case "qa":
      return QA_STATUS_META[props.status as QaStatus]
  }
}

/** Status with icon + label (never colour alone). Spinners respect prefers-reduced-motion. */
export function StatusBadge(props: StatusBadgeProps) {
  const { variant = "soft", size = "default", tooltip = false, className } = props
  const meta = statusMeta(props)
  const Icon = meta.icon
  const badge = (
    <span
      data-slot="status-badge"
      data-status={props.status}
      className={cn(
        "inline-flex shrink-0 items-center gap-1.5 font-medium whitespace-nowrap",
        size === "sm" ? "text-[11px]" : "text-xs",
        variant === "soft" && ["rounded-full", size === "sm" ? "h-5 px-1.5" : "h-6 px-2", TONE_CLASS[meta.tone]],
        className,
      )}
    >
      <Icon
        aria-hidden
        className={cn(
          "shrink-0",
          size === "sm" ? "size-3" : "size-3.5",
          variant === "plain" && TONE_ICON_CLASS[meta.tone],
          meta.spinning && "motion-safe:animate-spin",
        )}
      />
      {meta.label}
    </span>
  )
  if (!tooltip) return badge
  return (
    <Tooltip>
      <TooltipTrigger asChild>
        <span tabIndex={0} className="inline-flex rounded-full outline-none focus-visible:ring-[3px] focus-visible:ring-ring/50">
          {badge}
        </span>
      </TooltipTrigger>
      <TooltipContent>{meta.description}</TooltipContent>
    </Tooltip>
  )
}
