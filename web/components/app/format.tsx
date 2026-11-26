import {
  formatDate,
  formatDateTime,
  formatNumber,
  formatPercent,
  formatUsd,
  type MoneyPrecision,
  type NumberFormatOpts,
} from "@/lib/format"
import { cn } from "@/lib/utils"

/**
 * Display components for numbers, money and time. All render tabular figures so columns align.
 * Pure string formatters live in lib/format.ts (usable in Server Components too).
 */

export { RelativeTime } from "@/components/app/relative-time"

export function Money({
  value,
  precision = "cost",
  compact,
  signed,
  className,
}: {
  value: number | null | undefined
  /** cost = $1,234.56 · unit = $0.0023 · whole = $1,235 */
  precision?: MoneyPrecision
  compact?: boolean
  signed?: boolean
  className?: string
}) {
  return <span className={cn("tabular-nums", className)}>{formatUsd(value, { precision, compact, signed })}</span>
}

export function Num({ value, className, ...opts }: { value: number | null | undefined; className?: string } & NumberFormatOpts) {
  return <span className={cn("tabular-nums", className)}>{formatNumber(value, opts)}</span>
}

export function Percent({
  value,
  digits,
  signed,
  className,
}: {
  /** Ratio 0..1 */
  value: number | null | undefined
  digits?: number
  signed?: boolean
  className?: string
}) {
  return <span className={cn("tabular-nums", className)}>{formatPercent(value, { digits, signed })}</span>
}

/** Absolute date ("Nov 25, 2026") or date-time. */
export function DateText({
  date,
  withTime,
  className,
}: {
  date: string | number | Date | null | undefined
  withTime?: boolean
  className?: string
}) {
  if (date === null || date === undefined) return <span className={cn("text-muted-foreground", className)}>—</span>
  const iso = typeof date === "string" ? date : new Date(date).toISOString()
  return (
    <time dateTime={iso} className={cn("tabular-nums whitespace-nowrap", className)}>
      {withTime ? formatDateTime(date) : formatDate(date)}
    </time>
  )
}
