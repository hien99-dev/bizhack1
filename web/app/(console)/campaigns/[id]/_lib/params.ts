export type SearchParams = Promise<Record<string, string | string[] | undefined>>

type Raw = string | string[] | undefined

/** First value of a search param. */
export function one(v: Raw): string | undefined {
  return Array.isArray(v) ? v[0] : v
}

/** Comma-separated list param, filtered to allowed values. */
export function list<T extends string>(v: Raw, allowed: readonly T[]): T[] {
  const raw = (Array.isArray(v) ? v.join(",") : (v ?? "")).split(",").map((s) => s.trim())
  return raw.filter((s): s is T => (allowed as readonly string[]).includes(s))
}

export function pageNumber(v: Raw): number {
  const n = Number(one(v))
  return Number.isInteger(n) && n > 0 ? n : 1
}

export function oneOf<T extends string>(v: Raw, allowed: readonly T[], fallback: T): T {
  const s = one(v)
  return s && (allowed as readonly string[]).includes(s) ? (s as T) : fallback
}
