"use client"

import { Check, ChevronsUpDown, Database, Keyboard, LogOut, Monitor, Moon, Settings, Sun, SunMoon } from "lucide-react"
import { useTheme } from "next-themes"
import Link from "next/link"
import { Suspense, use } from "react"

import { useCommandPalette } from "@/components/app/command-palette"
import { KeyboardShortcut } from "@/components/app/keyboard-shortcut"
import { LogoMark, Wordmark } from "@/components/app/logo"
import { Avatar, AvatarFallback } from "@/components/ui/avatar"
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuGroup,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuRadioGroup,
  DropdownMenuRadioItem,
  DropdownMenuSeparator,
  DropdownMenuShortcut,
  DropdownMenuSub,
  DropdownMenuSubContent,
  DropdownMenuSubTrigger,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu"
import { SidebarMenuButton, useSidebar } from "@/components/ui/sidebar"

const DATA_SOURCE_LABEL = { mock: "Mock data (in-memory)", postgres: "Postgres" } as const

/* -------------------------------------------------------------------------------------------- */
/* Workspace switcher (sidebar header)                                                           */
/* -------------------------------------------------------------------------------------------- */

function WorkspaceName({ name }: { name: Promise<string> | string }) {
  const value = typeof name === "string" ? name : use(name)
  return <>{value}</>
}

/**
 * Sidebar header in the "workspace switcher" pattern: brand mark, workspace name and data source,
 * with a menu for workspace settings. A single workspace for now.
 */
export function WorkspaceSwitcher({ name, dataSource }: { name: Promise<string> | string; dataSource: "mock" | "postgres" }) {
  const { isMobile, setOpenMobile } = useSidebar()
  const { openShortcuts } = useCommandPalette()
  const close = () => isMobile && setOpenMobile(false)
  return (
    <DropdownMenu>
      <DropdownMenuTrigger asChild>
        <SidebarMenuButton
          size="lg"
          className="h-11 data-[state=open]:bg-sidebar-accent data-[state=open]:text-sidebar-accent-foreground"
          tooltip="Workspace"
          aria-label="Workspace menu"
        >
          <LogoMark />
          <span className="flex min-w-0 flex-1 flex-col leading-tight">
            <span className="truncate text-sm font-semibold tracking-tight">
              <Suspense fallback={<Wordmark className="text-sm" />}>
                <WorkspaceName name={name} />
              </Suspense>
            </span>
            <span className="truncate text-[11px] text-sidebar-foreground/70">Balkan lead console</span>
          </span>
          <ChevronsUpDown aria-hidden className="ml-auto size-4 text-sidebar-foreground/60" />
        </SidebarMenuButton>
      </DropdownMenuTrigger>
      <DropdownMenuContent className="w-64" side={isMobile ? "bottom" : "right"} align="start" sideOffset={6}>
        <DropdownMenuLabel className="text-xs text-muted-foreground">Workspace</DropdownMenuLabel>
        <DropdownMenuItem className="gap-2" asChild>
          <Link href="/campaigns" onClick={close}>
            <LogoMark className="size-6 rounded-md" />
            <span className="flex min-w-0 flex-1 flex-col leading-tight">
              <span className="truncate font-medium">
                <Suspense fallback="BizHack">
                  <WorkspaceName name={name} />
                </Suspense>
              </span>
              <span className="truncate text-xs text-muted-foreground">11 country packs</span>
            </span>
            <Check aria-label="Current workspace" className="ml-auto" />
          </Link>
        </DropdownMenuItem>
        <DropdownMenuSeparator />
        <DropdownMenuGroup>
          <DropdownMenuItem asChild>
            <Link href="/settings/general" onClick={close}>
              <Settings aria-hidden />
              Workspace settings
            </Link>
          </DropdownMenuItem>
          <DropdownMenuItem onSelect={openShortcuts}>
            <Keyboard aria-hidden />
            Keyboard shortcuts
            <DropdownMenuShortcut>
              <KeyboardShortcut keys="?" />
            </DropdownMenuShortcut>
          </DropdownMenuItem>
        </DropdownMenuGroup>
        <DropdownMenuSeparator />
        <div className="flex items-center gap-2 px-2 py-1.5 text-xs text-muted-foreground">
          <Database aria-hidden className="size-3.5" />
          Data source: {DATA_SOURCE_LABEL[dataSource]}
        </div>
      </DropdownMenuContent>
    </DropdownMenu>
  )
}

/* -------------------------------------------------------------------------------------------- */
/* User menu (sidebar footer)                                                                    */
/* -------------------------------------------------------------------------------------------- */

const USER = { name: "Ana Kovačević", initials: "AK", email: "ana@bizhack.example", role: "Owner" }

/** Placeholder user (auth is pluggable and off in this build): theme, shortcuts, settings. */
export function UserMenu() {
  const { isMobile, setOpenMobile } = useSidebar()
  const { openShortcuts } = useCommandPalette()
  const { theme, setTheme } = useTheme()
  const close = () => isMobile && setOpenMobile(false)
  return (
    <DropdownMenu>
      <DropdownMenuTrigger asChild>
        <SidebarMenuButton
          size="lg"
          className="data-[state=open]:bg-sidebar-accent data-[state=open]:text-sidebar-accent-foreground"
          tooltip={`${USER.name} · account`}
          aria-label={`Account menu for ${USER.name}`}
        >
          <Avatar className="size-8 rounded-lg">
            <AvatarFallback className="rounded-lg bg-brand-soft text-xs font-semibold text-brand-soft-foreground">{USER.initials}</AvatarFallback>
          </Avatar>
          <span className="flex min-w-0 flex-1 flex-col leading-tight">
            <span className="truncate text-sm font-medium">{USER.name}</span>
            <span className="truncate text-[11px] text-sidebar-foreground/70">{USER.email}</span>
          </span>
          <ChevronsUpDown aria-hidden className="ml-auto size-4 text-sidebar-foreground/60" />
        </SidebarMenuButton>
      </DropdownMenuTrigger>
      <DropdownMenuContent className="w-60" side={isMobile ? "top" : "right"} align="end" sideOffset={6}>
        <DropdownMenuLabel className="flex items-center gap-2 font-normal">
          <Avatar className="size-8 rounded-lg">
            <AvatarFallback className="rounded-lg bg-brand-soft text-xs font-semibold text-brand-soft-foreground">{USER.initials}</AvatarFallback>
          </Avatar>
          <span className="flex min-w-0 flex-col leading-tight">
            <span className="truncate text-sm font-medium">{USER.name}</span>
            <span className="truncate text-xs text-muted-foreground">
              {USER.email} · {USER.role}
            </span>
          </span>
        </DropdownMenuLabel>
        <DropdownMenuSeparator />
        <DropdownMenuGroup>
          <DropdownMenuSub>
            <DropdownMenuSubTrigger>
              <SunMoon aria-hidden className="text-muted-foreground" />
              Theme
            </DropdownMenuSubTrigger>
            <DropdownMenuSubContent className="w-40">
              <DropdownMenuRadioGroup value={theme ?? "system"} onValueChange={setTheme}>
                <DropdownMenuRadioItem value="light">
                  <Sun aria-hidden /> Light
                </DropdownMenuRadioItem>
                <DropdownMenuRadioItem value="dark">
                  <Moon aria-hidden /> Dark
                </DropdownMenuRadioItem>
                <DropdownMenuRadioItem value="system">
                  <Monitor aria-hidden /> System
                </DropdownMenuRadioItem>
              </DropdownMenuRadioGroup>
            </DropdownMenuSubContent>
          </DropdownMenuSub>
          <DropdownMenuItem onSelect={openShortcuts}>
            <Keyboard aria-hidden />
            Keyboard shortcuts
            <DropdownMenuShortcut>
              <KeyboardShortcut keys="?" />
            </DropdownMenuShortcut>
          </DropdownMenuItem>
          <DropdownMenuItem asChild>
            <Link href="/settings/general" onClick={close}>
              <Settings aria-hidden />
              Settings
              <DropdownMenuShortcut>
                <KeyboardShortcut keys={["g", "s"]} sequence />
              </DropdownMenuShortcut>
            </Link>
          </DropdownMenuItem>
        </DropdownMenuGroup>
        <DropdownMenuSeparator />
        <DropdownMenuItem disabled>
          <LogOut aria-hidden />
          Sign out
          <span className="ml-auto text-xs">Auth off</span>
        </DropdownMenuItem>
      </DropdownMenuContent>
    </DropdownMenu>
  )
}
