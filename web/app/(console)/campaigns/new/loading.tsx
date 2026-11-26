import { PageContainer, PageHeaderSkeleton } from "@/components/app/page-header"
import { LoadingStatus } from "@/components/app/skeletons"

import { WizardSkeleton } from "./_components/wizard-skeleton"

export default function Loading() {
  return (
    <PageContainer>
      <LoadingStatus label="Loading campaign wizard" />
      <PageHeaderSkeleton withBreadcrumbs withActions={false} />
      <WizardSkeleton />
    </PageContainer>
  )
}
