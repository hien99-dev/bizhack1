import "server-only"

import { cache } from "react"

import { getDataSource } from "@/lib/data"

/**
 * Request-deduplicated loaders for the campaign tabs (several sections of one page read the same
 * aggregate; React `cache` makes that one data-source call per request).
 */
export const loadFunnel = cache((id: string) => getDataSource().getCampaignFunnel(id))
export const loadSpend = cache((id: string) => getDataSource().getCampaignSpend(id))
export const loadTiers = cache((id: string) => getDataSource().getTierBreakdown(id))
export const loadActivity = cache((id: string, limit: number) => getDataSource().listCampaignActivity(id, { limit }))
