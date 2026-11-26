"use client"

import { Keyboard, Plus, Search } from "lucide-react"
import Link from "next/link"

import { useCommandPalette } from "@/components/app/command-palette"
import { KeyboardShortcut } from "@/components/app/keyboard-shortcut"
import { LogoMark } from "@/components/app/logo"
import { ThemeToggle } from "@/components/app/theme-toggle"
import { Button } from "@/components/ui/button"
import { Separator } from "@/components/ui/separator"
import { SidebarTrigger } from "@/components/ui/sidebar"
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip"

/**
 * Sticky top bar: sidebar toggle, global search (opens ⌘K), shortcuts and theme. `children` adds
 * extra right-side buttons. On phones the brand mark and a "New campaign" button stand in for the
 * hidden sidebar.
 */
export function AppTopbar({ children }: { children?: React.ReactNode }) {
  const { setOpen, openShortcuts } = useCommandPalette()
  return (
    <header className="sticky top-0 z-20 flex h-12 shrink-0 items-center gap-2 border-b bg-background/85 px-3 backdrop-blur supports-[backdrop-filter]:bg-background/70 md:px-4">
      <Tooltip>
        <TooltipTrigger asChild>
          <SidebarTrigger aria-label="Toggle sidebar" aria-keyshortcuts="Meta+B Control+B" className="-ml-1" />
        </TooltipTrigger>
        <TooltipContent className="flex items-center gap-2">
          Toggle sidebar <KeyboardShortcut keys="mod+b" />
        </TooltipContent>
      </Tooltip>
      <Link href="/campaigns" aria-label="BizHack home" className="rounded-lg outline-none focus-visible:ring-[3px] focus-visible:ring-ring/50 md:hidden">
        <LogoMark />
      </Link>
      <Separator orientation="vertical" className="mr-1 hidden data-[orientation=vertical]:h-4 md:block" />
      <button
        type="button"
        onClick={() => setOpen(true)}
        className="group flex h-8 w-full max-w-sm min-w-0 items-center gap-2 rounded-md border bg-muted/40 px-2.5 text-sm text-muted-foreground transition-colors outline-none hover:bg-muted hover:text-foreground focus-visible:ring-[3px] focus-visible:ring-ring/50"
        aria-label="Search or run a command"
        aria-keyshortcuts="Meta+K Control+K"
      >
        <Search aria-hidden className="size-4 shrink-0" />
        <span className="truncate">
          Search<span className="hidden sm:inline"> orgs, leads, campaigns</span>…
        </span>
        <KeyboardShortcut keys="mod+k" className="ml-auto hidden sm:inline-flex" />
      </button>
      <div className="ml-auto flex items-center gap-1">
        {children}
        <Button asChild size="icon-sm" className="md:hidden" aria-label="New campaign">
          <Link href="/campaigns/new">
            <Plus aria-hidden />
          </Link>
        </Button>
        <Tooltip>
          <TooltipTrigger asChild>
            <Button variant="ghost" size="icon-sm" onClick={openShortcuts} aria-label="Keyboard shortcuts" aria-keyshortcuts="Shift+?" className="hidden sm:inline-flex">
              <Keyboard aria-hidden />
            </Button>
          </TooltipTrigger>
          <TooltipContent className="flex items-center gap-2">
            Keyboard shortcuts <KeyboardShortcut keys="?" />
          </TooltipContent>
        </Tooltip>
        <ThemeToggle />
      </div>
    </header>
  )
}
