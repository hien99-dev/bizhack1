import { formatPercent, formatUsd } from "@/lib/format"
import { cn } from "@/lib/utils"

export type MeterTone = "ok" | "alert" | "over"

export function meterTone(ratio: number, threshold: number): MeterTone {
  if (ratio >= 1) return "over"
  if (ratio >= threshold) return "alert"
  return "ok"
}

const FILL: Record<MeterTone, string> = { ok: "bg-primary", alert: "bg-warning", over: "bg-danger" }
const TRACK: Record<MeterTone, string> = { ok: "bg-brand-soft", alert: "bg-warning-soft", over: "bg-danger-soft" }

/**
 * Spend-vs-budget meter. The fill carries severity (accent → warning → danger) on a lighter track
 * of the same hue; an optional tick marks the alert threshold. Severity is also stated in text by
 * the caller, never by colour alone.
 */
export function BudgetMeter({
  spent,
  budget,
  threshold,
  size = "default",
  label,
  className,
}: {
  spent: number
  budget: number
  /** 0..1, draws a tick at the alert threshold. */
  threshold?: number
  size?: "sm" | "default"
  /** Accessible name, e.g. "Month-to-date spend". */
  label: string
  className?: string
}) {
  const ratio = budget > 0 ? spent / budget : spent > 0 ? 1 : 0
  const tone = meterTone(ratio, threshold ?? 1)
  return (
    <div
      role="meter"
      aria-label={label}
      aria-valuemin={0}
      aria-valuemax={Math.max(budget, 0)}
      aria-valuenow={Math.min(spent, Math.max(budget, 0))}
      aria-valuetext={`${formatUsd(spent)} of ${formatUsd(budget)} (${formatPercent(ratio)})`}
      className={cn("relative w-full", className)}
    >
      <div className={cn("w-full overflow-hidden rounded-full", size === "sm" ? "h-1.5" : "h-2.5", TRACK[tone])}>
        <div
          className={cn("h-full rounded-full transition-[width] duration-300", FILL[tone])}
          style={{ width: `${Math.min(1, Math.max(0, ratio)) * 100}%` }}
        />
      </div>
      {threshold !== undefined && threshold < 1 && (
        <span
          aria-hidden
          className={cn("absolute top-1/2 w-0.5 -translate-x-1/2 -translate-y-1/2 rounded-full bg-foreground/60", size === "sm" ? "h-3" : "h-4")}
          style={{ left: `${threshold * 100}%` }}
        />
      )}
    </div>
  )
}
