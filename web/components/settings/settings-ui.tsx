"use client"

import { Info } from "lucide-react"
import { io } from "next/cache"
import { use, useState } from "react"

import { Badge } from "@/components/ui/badge"
import { FormDescription, FormItem, FormLabel, FormMessage } from "@/components/ui/form"
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip"
import { formatDate } from "@/lib/format"
import { cn } from "@/lib/utils"

/** Small outline chip with an explanatory tooltip (residency, ToS class, provider pins…). */
export function MetaChip({
  children,
  tooltip,
  className,
  tone = "outline",
}: {
  children: React.ReactNode
  tooltip?: React.ReactNode
  className?: string
  tone?: "outline" | "warning" | "info"
}) {
  const chip = (
    <Badge
      variant="outline"
      className={cn(
        "h-5 rounded-md px-1.5 text-[11px] font-medium",
        tone === "outline" && "text-muted-foreground",
        tone === "warning" && "border-warning/40 bg-warning-soft text-warning-soft-foreground",
        tone === "info" && "border-brand/30 bg-brand-soft text-brand-soft-foreground",
        className,
      )}
    >
      {children}
    </Badge>
  )
  if (!tooltip) return chip
  return (
    <Tooltip>
      <TooltipTrigger asChild>
        <span tabIndex={0} className="inline-flex rounded-md outline-none focus-visible:ring-[3px] focus-visible:ring-ring/50">
          {chip}
        </span>
      </TooltipTrigger>
      <TooltipContent className="max-w-64">{tooltip}</TooltipContent>
    </Tooltip>
  )
}

/** Inline "(i)" with a tooltip, for column headers and labels. */
export function InfoTip({ children, label = "More info" }: { children: React.ReactNode; label?: string }) {
  return (
    <Tooltip>
      <TooltipTrigger asChild>
        <button
          type="button"
          aria-label={label}
          className="inline-flex size-4 items-center justify-center rounded-sm text-muted-foreground outline-none hover:text-foreground focus-visible:ring-[3px] focus-visible:ring-ring/50"
        >
          <Info aria-hidden className="size-3.5" />
        </button>
      </TooltipTrigger>
      <TooltipContent className="max-w-64">{children}</TooltipContent>
    </Tooltip>
  )
}

/** Two-column settings row: label + description on the left, control on the right. */
export function SettingsRow({
  title,
  description,
  htmlFor,
  children,
  className,
}: {
  title: React.ReactNode
  description?: React.ReactNode
  htmlFor?: string
  children: React.ReactNode
  className?: string
}) {
  return (
    <div className={cn(ROW_CLASS, className)}>
      <div className="flex min-w-0 flex-col gap-1">
        {htmlFor ? (
          <label htmlFor={htmlFor} className="text-sm font-medium">
            {title}
          </label>
        ) : (
          <span className="text-sm font-medium">{title}</span>
        )}
        {description && <div className="text-sm text-pretty text-muted-foreground">{description}</div>}
      </div>
      <div className="flex min-w-0 flex-col gap-1.5">{children}</div>
    </div>
  )
}

const ROW_CLASS = "grid gap-3 border-b py-4 first:pt-0 last:border-b-0 last:pb-0 md:grid-cols-[minmax(0,1fr)_minmax(0,22rem)] md:gap-8"

/**
 * SettingsRow for react-hook-form fields: use inside <FormField render>. Wire the control with
 * <FormControl> so label, description and error are linked (aria-describedby / aria-invalid).
 */
export function FormRow({
  label,
  description,
  children,
  aside,
  className,
}: {
  label: React.ReactNode
  description?: React.ReactNode
  children: React.ReactNode
  /** Extra line under the control (e.g. a computed preview). */
  aside?: React.ReactNode
  className?: string
}) {
  return (
    <FormItem className={cn(ROW_CLASS, className)}>
      <div className="flex min-w-0 flex-col gap-1">
        <FormLabel className="text-sm font-medium">{label}</FormLabel>
        {description && <FormDescription className="text-pretty">{description}</FormDescription>}
      </div>
      <div className="flex min-w-0 flex-col gap-1.5">
        {children}
        <FormMessage className="text-xs" />
        {aside && <div className="text-xs text-muted-foreground">{aside}</div>}
      </div>
    </FormItem>
  )
}

/** Static informational callout (not role=alert: it shouldn't interrupt screen readers on load). */
export function Callout({
  icon: Icon,
  title,
  children,
  aside,
  tone = "info",
  className,
}: {
  icon: React.ComponentType<{ className?: string; "aria-hidden"?: boolean }>
  title: React.ReactNode
  children?: React.ReactNode
  aside?: React.ReactNode
  tone?: "info" | "warning" | "muted"
  className?: string
}) {
  return (
    <div
      role="note"
      className={cn(
        "flex gap-3 rounded-lg border px-4 py-3 text-sm",
        tone === "info" && "border-brand/25 bg-brand-soft/60",
        tone === "warning" && "border-warning/40 bg-warning-soft/70",
        tone === "muted" && "bg-muted/40",
        className,
      )}
    >
      <Icon
        aria-hidden
        className={cn(
          "mt-0.5 size-4 shrink-0",
          tone === "info" && "text-brand",
          tone === "warning" && "text-warning",
          tone === "muted" && "text-muted-foreground",
        )}
      />
      <div className="flex min-w-0 flex-1 flex-col gap-0.5">
        <div className="flex flex-wrap items-baseline justify-between gap-x-3 gap-y-0.5">
          <p className="font-medium">{title}</p>
          {aside && <div className="text-xs text-muted-foreground">{aside}</div>}
        </div>
        {children && <div className="text-pretty text-foreground/80">{children}</div>}
      </div>
    </div>
  )
}

/** "in 16 days" / "today" / "3 days ago" for a calendar date (YYYY-MM-DD), absolute date as title. */
export function DaysUntil({ date, className }: { date: string; className?: string }) {
  // io() keeps Date.now() out of the prerendered shell (resolves immediately in the browser).
  use(io())
  const target = Date.parse(`${date}T00:00:00Z`)
  const [now] = useState(() => Date.now())
  const days = Math.round((target - now) / 86_400_000)
  const label = days === 0 ? "today" : days > 0 ? `in ${days} ${days === 1 ? "day" : "days"}` : `${-days} ${days === -1 ? "day" : "days"} ago`
  return (
    <time dateTime={date} title={formatDate(target)} suppressHydrationWarning className={cn("tabular-nums whitespace-nowrap", className)}>
      {label}
    </time>
  )
}
