import { cookies } from "next/headers"

import { AppSidebar } from "@/components/app/app-sidebar"
import { AppTopbar } from "@/components/app/app-topbar"
import { CommandPaletteProvider } from "@/components/app/command-palette"
import { Skeleton } from "@/components/ui/skeleton"
import { SidebarInset, SidebarProvider } from "@/components/ui/sidebar"
import { TooltipProvider } from "@/components/ui/tooltip"
import { dataSourceKind, getDataSource } from "@/lib/data"

/**
 * Console chrome: collapsible sidebar (state persisted in the `sidebar_state` cookie), sticky top
 * bar with ⌘K search, skip link, the command palette, the "?" shortcuts dialog and global
 * shortcuts. Reads a cookie, so render it inside <Suspense fallback={<AppShellSkeleton />}>.
 */
export async function AppShell({ children }: { children: React.ReactNode }) {
  const cookieStore = await cookies()
  const defaultOpen = cookieStore.get("sidebar_state")?.value !== "false"
  // Streamed to the workspace switcher; the brand shows until it resolves (or if settings fail).
  const workspaceName = getDataSource()
    .getAppSettings()
    .then((s) => s.workspace_name || "BizHack")
    .catch(() => "BizHack")
  return (
    <SidebarProvider defaultOpen={defaultOpen}>
      <CommandPaletteProvider>
        <a
          href="#main"
          className="sr-only z-50 rounded-md bg-primary px-3 py-2 text-sm font-medium text-primary-foreground focus:not-sr-only focus:fixed focus:top-2 focus:left-2"
        >
          Skip to content
        </a>
        <AppSidebar dataSource={dataSourceKind()} workspaceName={workspaceName} />
        <SidebarInset className="min-w-0">
          {/* The sidebar's provider shows tooltips instantly (icon rail); content keeps a short delay. */}
          <TooltipProvider delayDuration={300} skipDelayDuration={150}>
            <AppTopbar />
            <main id="main" tabIndex={-1} className="min-w-0 flex-1 outline-none">
              {children}
            </main>
          </TooltipProvider>
        </SidebarInset>
      </CommandPaletteProvider>
    </SidebarProvider>
  )
}

/** Static-shell placeholder with the same geometry as AppShell (no layout shift). */
export function AppShellSkeleton() {
  return (
    <div className="flex min-h-svh w-full" aria-hidden>
      <div className="hidden w-64 shrink-0 flex-col border-r bg-sidebar md:flex">
        <div className="flex flex-col gap-3 p-2 pt-3">
          <div className="flex h-11 items-center gap-2 px-2">
            <Skeleton className="size-7 rounded-lg" />
            <div className="flex flex-1 flex-col gap-1.5">
              <Skeleton className="h-3.5 w-20" />
              <Skeleton className="h-2.5 w-28" />
            </div>
          </div>
          <Skeleton className="h-8 w-full" />
        </div>
        <div className="flex flex-1 flex-col gap-2 p-4">
          <Skeleton className="h-3 w-16" />
          {Array.from({ length: 3 }).map((_, i) => (
            <Skeleton key={i} className="h-8 w-full" />
          ))}
        </div>
        <div className="flex h-16 items-center gap-2 border-t px-4">
          <Skeleton className="size-8 rounded-lg" />
          <div className="flex flex-1 flex-col gap-1.5">
            <Skeleton className="h-3.5 w-24" />
            <Skeleton className="h-2.5 w-32" />
          </div>
        </div>
      </div>
      <div className="flex flex-1 flex-col">
        <div className="flex h-12 items-center gap-2 border-b px-4">
          <Skeleton className="size-7" />
          <Skeleton className="h-8 w-80 max-w-full" />
        </div>
      </div>
    </div>
  )
}
