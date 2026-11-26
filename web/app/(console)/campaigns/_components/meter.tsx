import { cn } from "@/lib/utils"

export type MeterTone = "brand" | "success" | "warning" | "danger"

/** The unfilled track is a lighter step of the fill's own hue, so state reads across the bar. */
const TRACK: Record<MeterTone, string> = {
  brand: "bg-primary/15",
  success: "bg-success/20",
  warning: "bg-warning/25",
  danger: "bg-danger/20",
}

const FILL: Record<MeterTone, string> = {
  brand: "bg-primary",
  success: "bg-success",
  warning: "bg-warning",
  danger: "bg-danger",
}

/**
 * Thin inline meter (progress to target, budget used). Values above 1 render as a full bar.
 * Always pair it with a visible text value: the bar is a glance aid, never the only signal.
 */
export function Meter({
  value,
  tone = "brand",
  label,
  valueText,
  size = "sm",
  className,
}: {
  /** Ratio 0..1 (may exceed 1). */
  value: number
  tone?: MeterTone
  /** Accessible name, e.g. "Progress to lead target". */
  label: string
  /** Accessible value, e.g. "312 of 500 leads". */
  valueText?: string
  size?: "xs" | "sm" | "md"
  className?: string
}) {
  const ratio = Number.isFinite(value) ? Math.max(0, value) : 0
  const pct = Math.min(1, ratio) * 100
  return (
    <div
      role="meter"
      aria-label={label}
      aria-valuemin={0}
      aria-valuemax={100}
      aria-valuenow={Math.round(ratio * 100)}
      aria-valuetext={valueText}
      className={cn(
        "relative w-full overflow-hidden rounded-full",
        size === "xs" ? "h-1" : size === "sm" ? "h-1.5" : "h-2",
        TRACK[tone],
        className,
      )}
    >
      <div
        className={cn("h-full rounded-full transition-[width] duration-500 ease-out motion-reduce:transition-none", FILL[tone])}
        style={{ width: `${pct}%` }}
      />
    </div>
  )
}

/** Budget meter tone: brand below 80%, warning from 80%, danger at or above 100%. */
export function budgetTone(used: number): MeterTone {
  if (used >= 1) return "danger"
  if (used >= 0.8) return "warning"
  return "brand"
}
