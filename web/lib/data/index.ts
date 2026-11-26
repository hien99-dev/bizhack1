import "server-only"

import { cache } from "react"

import { MockDataSource } from "@/lib/data/mock"
import { PostgresDataSource } from "@/lib/data/postgres"
import type { DataSource } from "@/lib/data/source"

export { DataSourceError, type DataSource, type RerunStage } from "@/lib/data/source"

/**
 * The active data source, selected by DATA_SOURCE (server-only env, read at runtime):
 *   mock      (default) seeded in-memory demo data, resets on restart; no database needed
 *   postgres  any PostgreSQL with the BizHack schema, via DATABASE_URL (lib/data/pg.ts)
 * Use it in Server Components, Route Handlers and Server Actions. Client Components call the
 * wrappers in lib/data/actions.ts instead.
 */
export type DataSourceKind = "mock" | "postgres"

export function dataSourceKind(): DataSourceKind {
  const raw = (process.env.DATA_SOURCE ?? process.env.NEXT_PUBLIC_DATA_SOURCE ?? "").trim().toLowerCase()
  return raw === "postgres" || raw === "pg" ? "postgres" : "mock"
}

const globalDs = globalThis as typeof globalThis & { __bizhackDataSource?: DataSource }

export function getDataSource(): DataSource {
  const kind = dataSourceKind()
  let ds = globalDs.__bizhackDataSource
  if (!ds || ds.kind !== kind) {
    ds = kind === "postgres" ? new PostgresDataSource() : new MockDataSource()
    globalDs.__bizhackDataSource = ds
  }
  return ds
}

/**
 * Request-deduplicated loaders (React `cache`): a layout and its page can both call these and
 * hit the data source once per request.
 */
export const loadCampaign = cache((id: string) => getDataSource().getCampaign(id))
export const loadOrg = cache((id: string, campaignId?: string) => getDataSource().getOrg(id, campaignId ? { campaignId } : undefined))
