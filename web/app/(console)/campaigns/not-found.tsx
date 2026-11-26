import { SearchX } from "lucide-react"
import Link from "next/link"

import { EmptyState } from "@/components/app/empty-state"
import { PageContainer } from "@/components/app/page-header"
import { Button } from "@/components/ui/button"

export default function CampaignNotFound() {
  return (
    <PageContainer>
      <EmptyState
        icon={SearchX}
        title="Campaign not found"
        description="It may have been deleted, or the link is wrong."
        action={
          <Button asChild>
            <Link href="/campaigns">Back to campaigns</Link>
          </Button>
        }
      />
    </PageContainer>
  )
}
