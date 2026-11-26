import { Compass } from "lucide-react"
import Link from "next/link"

import { EmptyState } from "@/components/app/empty-state"
import { Button } from "@/components/ui/button"

export default function NotFound() {
  return (
    <main className="mx-auto flex min-h-svh max-w-xl items-center px-6">
      <EmptyState
        icon={Compass}
        title="Page not found"
        description="The page you're looking for doesn't exist or was moved."
        action={
          <Button asChild>
            <Link href="/campaigns">Go to campaigns</Link>
          </Button>
        }
        className="w-full"
      />
    </main>
  )
}
