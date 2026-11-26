import { Suspense } from "react"

import { AppShell, AppShellSkeleton } from "@/components/app/app-shell"

export default function ConsoleLayout({ children }: { children: React.ReactNode }) {
  return (
    <Suspense fallback={<AppShellSkeleton />}>
      <AppShell>{children}</AppShell>
    </Suspense>
  )
}
