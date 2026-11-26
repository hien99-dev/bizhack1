"use client"

import { CircleAlert } from "lucide-react"

import { cn } from "@/lib/utils"

/** Step title block. The heading receives focus on step change (screen readers announce it). */
export function StepHeader({
  index,
  total,
  title,
  description,
  aside,
}: {
  index: number
  total: number
  title: string
  description: React.ReactNode
  aside?: React.ReactNode
}) {
  return (
    <div className="flex flex-wrap items-start justify-between gap-x-6 gap-y-2">
      <div className="flex min-w-0 flex-1 flex-col gap-1">
        <p className="text-label tabular-nums">
          Step {index + 1} of {total}
        </p>
        <h2 data-step-heading tabIndex={-1} className="text-lg font-semibold tracking-tight outline-none">
          {title}
        </h2>
        <p className="max-w-2xl text-sm text-pretty text-muted-foreground">{description}</p>
      </div>
      {aside}
    </div>
  )
}

/** Small uppercase-free section label inside a step. */
export function FieldHeading({ id, children, hint, className }: { id?: string; children: React.ReactNode; hint?: React.ReactNode; className?: string }) {
  return (
    <div className={cn("flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1", className)}>
      <h3 id={id} className="text-sm font-medium">
        {children}
      </h3>
      {hint && <span className="text-xs text-muted-foreground">{hint}</span>}
    </div>
  )
}

/** Inline field error with an icon (role=alert so it is announced when it appears). */
export function InlineError({ id, message, className }: { id?: string; message?: string; className?: string }) {
  if (!message) return null
  return (
    <p id={id} role="alert" className={cn("flex items-center gap-1.5 text-sm text-destructive", className)}>
      <CircleAlert aria-hidden className="size-4 shrink-0" />
      {message}
    </p>
  )
}

/** Shared classes for selectable cards (radio / checkbox cards). */
export const selectableCard = cn(
  "group/card relative flex rounded-lg border bg-card text-left transition-[border-color,background-color,box-shadow] outline-none",
  "hover:border-foreground/20 hover:bg-accent/40",
  "focus-visible:border-ring focus-visible:ring-[3px] focus-visible:ring-ring/50",
  "data-[state=checked]:border-primary data-[state=checked]:bg-brand-soft/50 data-[state=checked]:ring-1 data-[state=checked]:ring-primary/40",
  "disabled:cursor-not-allowed disabled:opacity-50",
)

/** Term / value row used in summaries. */
export function SummaryRow({ label, children, className }: { label: string; children: React.ReactNode; className?: string }) {
  return (
    <div className={cn("grid grid-cols-[7.5rem_1fr] gap-3 py-2.5 text-sm", className)}>
      <dt className="text-muted-foreground">{label}</dt>
      <dd className="min-w-0">{children}</dd>
    </div>
  )
}

export function NotSet({ children = "Not set" }: { children?: React.ReactNode }) {
  return <span className="text-muted-foreground italic">{children}</span>
}
