import { PageContainer, PageHeaderSkeleton } from "@/components/app/page-header"
import { LoadingStatus } from "@/components/app/skeletons"

import { CampaignsOverviewSkeleton } from "./_components/campaigns-skeleton"

export default function Loading() {
  return (
    <PageContainer>
      <LoadingStatus label="Loading campaigns" />
      <PageHeaderSkeleton />
      <CampaignsOverviewSkeleton />
    </PageContainer>
  )
}
