import type { Metadata } from "next"
import { Suspense } from "react"

import { PageContainer, PageHeader } from "@/components/app/page-header"
import { getDataSource } from "@/lib/data"

import { getIcpBreakdownAction } from "./actions"
import { CampaignWizard } from "./_components/campaign-wizard"
import { WizardSkeleton } from "./_components/wizard-skeleton"
import { defaultValues, suggestName, valuesFromCampaign } from "./_components/wizard-model"

export const metadata: Metadata = { title: "New campaign" }

export default function NewCampaignPage({ searchParams }: { searchParams: Promise<{ from?: string | string[] }> }) {
  return (
    <PageContainer>
      <PageHeader
        breadcrumbs={[{ label: "Campaigns", href: "/campaigns" }, { label: "New campaign" }]}
        title="New campaign"
        description="Describe who you want to reach. BizHack compiles a spec you can review before anything is spent."
      />
      <Suspense fallback={<WizardSkeleton />}>
        <WizardLoader searchParams={searchParams} />
      </Suspense>
    </PageContainer>
  )
}

async function WizardLoader({ searchParams }: { searchParams: Promise<{ from?: string | string[] }> }) {
  const { from } = await searchParams
  const fromId = typeof from === "string" && from.length <= 64 ? from : null
  const ds = getDataSource()
  const [countries, icps, personas, settings, source] = await Promise.all([
    ds.listCountries(),
    ds.listIcps(),
    ds.listPersonas(),
    ds.getAppSettings().catch(() => null),
    fromId ? ds.getCampaign(fromId) : Promise.resolve(null),
  ])

  let initialValues = source ? valuesFromCampaign(source, settings) : defaultValues(settings)
  if (!source) initialValues = { ...initialValues, name: suggestName(initialValues.country, initialValues.icp_keys) }
  const breakdown = await getIcpBreakdownAction(initialValues.country)

  return (
    <CampaignWizard
      countries={countries}
      icps={icps}
      personas={personas}
      settings={settings}
      initialValues={initialValues}
      duplicateOf={source ? { id: source.id, name: source.name } : null}
      initialBreakdown={breakdown.ok ? { country: initialValues.country, data: breakdown.data } : null}
      missingSource={Boolean(fromId) && !source}
    />
  )
}
