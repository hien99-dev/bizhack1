import "server-only"

import postgres from "postgres"

/**
 * One small connection pool per server process (survives dev HMR via globalThis), for the
 * Postgres data source. Plain Postgres wire protocol: the same DATABASE_URL works for the local
 * docker-compose database, a managed Postgres or Supabase (use the session pooler, or set
 * DATABASE_PREPARE=false behind a transaction pooler such as PgBouncer / Supavisor :6543).
 *
 * Env:
 *   DATABASE_URL       postgresql://user:pass@host:port/db (required in postgres mode)
 *   DATABASE_SSL       disable | require | prefer | verify-full (default: disable for localhost,
 *                      prefer otherwise; an explicit ?sslmode= in the URL wins over the default)
 *   DATABASE_POOL_MAX  max connections (default 5)
 *   DATABASE_PREPARE   false to disable prepared statements (transaction poolers)
 *
 * Type parsing: numeric → number (USD amounts are numeric(12,x)), int8 → number, timestamptz →
 * ISO-8601 string, date → "YYYY-MM-DD" string, so rows match lib/types.ts without a mapping pass.
 */

export type Sql = postgres.Sql<Record<string, never>>

const globalPg = globalThis as typeof globalThis & { __bizhackSql?: Sql }

type SslOption = boolean | "require" | "prefer" | "allow" | "verify-full"

function sslOption(url: string): SslOption | undefined {
  const raw = (process.env.DATABASE_SSL ?? "").trim().toLowerCase()
  if (raw === "disable" || raw === "false" || raw === "off") return false
  if (raw === "require" || raw === "prefer" || raw === "allow" || raw === "verify-full") return raw
  if (raw === "true" || raw === "on") return "require"
  // No explicit setting: let ?sslmode= decide, else plain TCP to localhost and opportunistic TLS elsewhere.
  if (/[?&]sslmode=/.test(url)) return undefined
  let host = ""
  try {
    host = new URL(url).hostname
  } catch {
    return undefined
  }
  return ["localhost", "127.0.0.1", "::1", "[::1]", "db"].includes(host) ? false : "prefer"
}

export function databaseUrl(): string {
  const url = process.env.DATABASE_URL?.trim()
  if (!url) throw new Error("DATA_SOURCE=postgres needs DATABASE_URL (e.g. postgresql://bizhack:bizhack@localhost:54330/bizhack)")
  return url
}

function createSql(): Sql {
  const url = databaseUrl()
  const ssl = sslOption(url)
  const max = Math.max(1, Math.min(50, Number(process.env.DATABASE_POOL_MAX ?? 5) || 5))
  return postgres(url, {
    max,
    idle_timeout: 30,
    connect_timeout: 10,
    max_lifetime: 60 * 30,
    prepare: process.env.DATABASE_PREPARE !== "false",
    ...(ssl === undefined ? {} : { ssl }),
    connection: { application_name: "bizhack-web" },
    onnotice: () => {},
    types: {
      numeric: { to: 0, from: [1700], serialize: (x: unknown) => String(x), parse: (x: string) => Number(x) },
      int8: { to: 0, from: [20], serialize: (x: unknown) => String(x), parse: (x: string) => Number(x) },
      timestamptz: {
        to: 1184,
        from: [1184, 1114],
        serialize: (x: unknown) => (x instanceof Date ? x : new Date(String(x))).toISOString(),
        parse: (x: string) => new Date(x.includes("T") || /[+-]\d\d(:?\d\d)?$/.test(x) ? x : `${x}Z`).toISOString(),
      },
      date: { to: 1082, from: [1082], serialize: (x: unknown) => String(x), parse: (x: string) => x },
    },
  }) as unknown as Sql
}

/** The shared pool (created on first use). */
export function getSql(): Sql {
  if (!globalPg.__bizhackSql) globalPg.__bizhackSql = createSql()
  return globalPg.__bizhackSql
}

/** Postgres error class (SQLSTATE) of a driver error, if any. */
export function pgErrorCode(err: unknown): string | null {
  return typeof err === "object" && err !== null && "code" in err && typeof (err as { code: unknown }).code === "string"
    ? (err as { code: string }).code
    : null
}
