/**
 * Number, money and date formatting. Pure functions — safe in Server and Client Components.
 *
 * Dates render in one fixed display time zone (NEXT_PUBLIC_DISPLAY_TZ, default Europe/Belgrade) so
 * server and client output match (no hydration mismatch) and every user sees the same wall clock.
 */

const LOCALE = "en-US"
export const DISPLAY_TIME_ZONE = process.env.NEXT_PUBLIC_DISPLAY_TZ || "Europe/Belgrade"

type DateInput = string | number | Date

function toDate(value: DateInput): Date {
  return value instanceof Date ? value : new Date(value)
}

const cache = new Map<string, Intl.NumberFormat | Intl.DateTimeFormat>()

function numberFormat(key: string, opts: Intl.NumberFormatOptions): Intl.NumberFormat {
  let f = cache.get(key) as Intl.NumberFormat | undefined
  if (!f) {
    f = new Intl.NumberFormat(LOCALE, opts)
    cache.set(key, f)
  }
  return f
}

function dateFormat(key: string, opts: Intl.DateTimeFormatOptions): Intl.DateTimeFormat {
  let f = cache.get(key) as Intl.DateTimeFormat | undefined
  if (!f) {
    f = new Intl.DateTimeFormat(LOCALE, { timeZone: DISPLAY_TIME_ZONE, ...opts })
    cache.set(key, f)
  }
  return f
}

/* ------------------------------------------------------------------------------------------ */
/* Numbers                                                                                      */
/* ------------------------------------------------------------------------------------------ */

export interface NumberFormatOpts {
  /** 1.2K / 3.4M. */
  compact?: boolean
  maximumFractionDigits?: number
  minimumFractionDigits?: number
  /** Prefix + for positive values (deltas). */
  signed?: boolean
}

export function formatNumber(value: number | null | undefined, opts: NumberFormatOpts = {}): string {
  if (value === null || value === undefined || Number.isNaN(value)) return "—"
  const { compact = false, maximumFractionDigits = compact ? 1 : 0, minimumFractionDigits = 0, signed = false } = opts
  const key = `n|${compact}|${maximumFractionDigits}|${minimumFractionDigits}|${signed}`
  return numberFormat(key, {
    notation: compact ? "compact" : "standard",
    maximumFractionDigits,
    minimumFractionDigits,
    signDisplay: signed ? "exceptZero" : "auto",
  }).format(value)
}

/** Ratio (0..1) -> "42%". */
export function formatPercent(
  ratio: number | null | undefined,
  opts: { digits?: number; signed?: boolean } = {},
): string {
  if (ratio === null || ratio === undefined || Number.isNaN(ratio)) return "—"
  const { digits = 0, signed = false } = opts
  return numberFormat(`p|${digits}|${signed}`, {
    style: "percent",
    maximumFractionDigits: digits,
    minimumFractionDigits: digits,
    signDisplay: signed ? "exceptZero" : "auto",
  }).format(ratio)
}

/* ------------------------------------------------------------------------------------------ */
/* Money (USD)                                                                                  */
/* ------------------------------------------------------------------------------------------ */

export type MoneyPrecision =
  /** Totals, budgets, spend: $1,234.56 */
  | "cost"
  /** Per-call / per-unit costs: $0.0023 (4 decimals below $0.01, else 3). */
  | "unit"
  /** Whole dollars: $1,235 */
  | "whole"

export function formatUsd(
  value: number | null | undefined,
  opts: { precision?: MoneyPrecision; compact?: boolean; signed?: boolean } = {},
): string {
  if (value === null || value === undefined || Number.isNaN(value)) return "—"
  const { precision = "cost", compact = false, signed = false } = opts
  let digits: number
  if (precision === "whole") digits = 0
  else if (precision === "unit") digits = Math.abs(value) > 0 && Math.abs(value) < 0.01 ? 4 : 3
  else digits = 2
  const key = `usd|${digits}|${compact}|${signed}`
  return numberFormat(key, {
    style: "currency",
    currency: "USD",
    notation: compact ? "compact" : "standard",
    minimumFractionDigits: compact ? 0 : digits,
    maximumFractionDigits: compact ? 1 : digits,
    signDisplay: signed ? "exceptZero" : "auto",
  }).format(value)
}

/** Unit cost helper: formatUnitCost(0.0005) -> "$0.0005". */
export function formatUnitCost(value: number | null | undefined): string {
  return formatUsd(value, { precision: "unit" })
}

/* ------------------------------------------------------------------------------------------ */
/* Dates                                                                                        */
/* ------------------------------------------------------------------------------------------ */

/** "Nov 25, 2026" */
export function formatDate(value: DateInput | null | undefined): string {
  if (value === null || value === undefined) return "—"
  // Plain YYYY-MM-DD dates are calendar dates: format them in UTC so they never shift a day.
  if (typeof value === "string" && /^\d{4}-\d{2}-\d{2}$/.test(value)) {
    return new Intl.DateTimeFormat(LOCALE, { timeZone: "UTC", year: "numeric", month: "short", day: "numeric" }).format(
      new Date(`${value}T00:00:00Z`),
    )
  }
  return dateFormat("d", { year: "numeric", month: "short", day: "numeric" }).format(toDate(value))
}

/** "Nov 25, 2026, 14:05 CET" */
export function formatDateTime(value: DateInput | null | undefined): string {
  if (value === null || value === undefined) return "—"
  return dateFormat("dt", {
    year: "numeric",
    month: "short",
    day: "numeric",
    hour: "2-digit",
    minute: "2-digit",
    hourCycle: "h23",
    timeZoneName: "short",
  }).format(toDate(value))
}

/** "Nov 25" (chart axes, compact lists). */
export function formatShortDate(value: DateInput | null | undefined): string {
  if (value === null || value === undefined) return "—"
  if (typeof value === "string" && /^\d{4}-\d{2}-\d{2}$/.test(value)) {
    return new Intl.DateTimeFormat(LOCALE, { timeZone: "UTC", month: "short", day: "numeric" }).format(
      new Date(`${value}T00:00:00Z`),
    )
  }
  return dateFormat("sd", { month: "short", day: "numeric" }).format(toDate(value))
}

/**
 * Relative time: "just now", "5m ago", "2h ago", "3d ago", "in 2d"; beyond 30 days falls back to
 * the short absolute date ("Oct 12" / "Oct 12, 2025"). Pass `now` for deterministic output.
 */
export function formatRelative(value: DateInput | null | undefined, now: number = Date.now()): string {
  if (value === null || value === undefined) return "—"
  const t = toDate(value).getTime()
  const diff = now - t
  const abs = Math.abs(diff)
  const future = diff < 0
  const MIN = 60_000
  const HOUR = 60 * MIN
  const DAY = 24 * HOUR
  const wrap = (s: string) => (future ? `in ${s}` : `${s} ago`)
  if (abs < 45_000) return "just now"
  if (abs < HOUR) return wrap(`${Math.max(1, Math.round(abs / MIN))}m`)
  if (abs < DAY) return wrap(`${Math.round(abs / HOUR)}h`)
  if (abs < 30 * DAY) return wrap(`${Math.round(abs / DAY)}d`)
  const sameYear = new Date(t).getUTCFullYear() === new Date(now).getUTCFullYear()
  return sameYear
    ? dateFormat("rel-md", { month: "short", day: "numeric" }).format(new Date(t))
    : formatDate(new Date(t))
}

/** 1500 -> "1.5s", 320 -> "320ms". */
export function formatDuration(ms: number | null | undefined): string {
  if (ms === null || ms === undefined) return "—"
  if (ms < 1000) return `${Math.round(ms)}ms`
  if (ms < 60_000) return `${(ms / 1000).toFixed(1)}s`
  const m = Math.floor(ms / 60_000)
  const s = Math.round((ms % 60_000) / 1000)
  return `${m}m ${s}s`
}

/** "3 leads" / "1 lead". */
export function pluralize(count: number, singular: string, plural = `${singular}s`): string {
  return `${formatNumber(count)} ${count === 1 ? singular : plural}`
}

/** Today's date (YYYY-MM-DD) in the display time zone. */
export function isoDateInDisplayTz(value: DateInput): string {
  const parts = dateFormat("iso", { year: "numeric", month: "2-digit", day: "2-digit" }).formatToParts(toDate(value))
  const get = (t: string) => parts.find((p) => p.type === t)?.value ?? ""
  return `${get("year")}-${get("month")}-${get("day")}`
}
