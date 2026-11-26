import type { Metadata } from "next"

import { getDataSource } from "@/lib/data"

import { ActivityLog } from "../_components/activity-log"
import { ProviderLedger } from "../_components/provider-ledger"

export const metadata: Metadata = { title: "Campaign activity" }

export default async function CampaignActivityPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params
  const ds = getDataSource()
  const [events, spend] = await Promise.all([ds.listCampaignActivity(id, { limit: 200 }), ds.getCampaignSpend(id)])
  return (
    <div className="flex flex-col gap-4">
      <h2 className="sr-only">Activity</h2>
      <ProviderLedger rows={spend?.rows ?? []} totalUsd={spend?.total_usd ?? 0} />
      <ActivityLog events={events} />
    </div>
  )
}
