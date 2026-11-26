import { SearchX } from "lucide-react"
import Link from "next/link"

import { EmptyState } from "@/components/app/empty-state"
import { PageContainer } from "@/components/app/page-header"
import { Button } from "@/components/ui/button"

export default function OrganizationNotFound() {
  return (
    <PageContainer>
      <EmptyState
        icon={SearchX}
        title="Organization not found"
        description="It may have been merged into another record, or the link is wrong."
        action={
          <Button asChild>
            <Link href="/organizations">Back to organizations</Link>
          </Button>
        }
      />
    </PageContainer>
  )
}
