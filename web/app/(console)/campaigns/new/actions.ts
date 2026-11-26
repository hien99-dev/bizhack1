"use server"

import { unstable_rethrow } from "next/navigation"
import { z } from "zod"

import { DataSourceError, getDataSource } from "@/lib/data"
import type { ActionResult } from "@/lib/data/actions"
import { countryCodeSchema } from "@/lib/schemas"
import type { CountryCode, IcpKey, UniverseEstimate } from "@/lib/types"

/** Per-ICP universe size for one country (wizard option cards and "add neighbouring ICP" hints). */
export interface IcpUniverse {
  icp_key: IcpKey
  count: number
  est_max_leads: UniverseEstimate["est_max_leads"]
  with_website_share: number
}

/**
 * One request for all ICP option counts of a country: fans out getUniverseEstimate per ICP on the
 * server (in parallel), instead of 15 sequential Server Action calls from the client.
 */
export async function getIcpBreakdownAction(country: CountryCode): Promise<ActionResult<IcpUniverse[]>> {
  try {
    return { ok: true, data: await loadIcpBreakdown(countryCodeSchema.parse(country)) }
  } catch (err) {
    // Next.js control flow (prerender interrupts, notFound, redirects) must propagate.
    unstable_rethrow(err)
    if (err instanceof z.ZodError) return { ok: false, error: err.issues[0]?.message ?? "Invalid country", code: "invalid" }
    if (err instanceof DataSourceError) return { ok: false, error: err.message, code: err.code }
    console.error("[getIcpBreakdownAction]", err)
    return { ok: false, error: "Couldn't load organisation counts. Please try again.", code: "upstream" }
  }
}

async function loadIcpBreakdown(country: CountryCode): Promise<IcpUniverse[]> {
  const ds = getDataSource()
  const icps = await ds.listIcps()
  const estimates = await Promise.all(icps.map((i) => ds.getUniverseEstimate(country, [i.key])))
  return estimates.map((e, i) => ({
    icp_key: icps[i].key,
    count: e.total,
    est_max_leads: e.est_max_leads,
    with_website_share: e.with_website_share,
  }))
}
