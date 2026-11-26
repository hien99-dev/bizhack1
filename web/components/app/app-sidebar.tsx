"use client"

import { Building2, Contact, Cpu, Megaphone, PlugZap, Plus, Settings, SlidersHorizontal, Wallet, type LucideIcon } from "lucide-react"
import Link from "next/link"
import { usePathname } from "next/navigation"
import { useEffect } from "react"

import { UserMenu, WorkspaceSwitcher } from "@/components/app/app-shell-menus"
import { KeyboardShortcut } from "@/components/app/keyboard-shortcut"
import {
  Sidebar,
  SidebarContent,
  SidebarFooter,
  SidebarGroup,
  SidebarGroupContent,
  SidebarGroupLabel,
  SidebarHeader,
  SidebarMenu,
  SidebarMenuButton,
  SidebarMenuItem,
  SidebarMenuSub,
  SidebarMenuSubButton,
  SidebarMenuSubItem,
  SidebarRail,
  useSidebar,
} from "@/components/ui/sidebar"

interface NavItem {
  label: string
  href: string
  icon: LucideIcon
  shortcut: [string, string]
  /** Sub-pages, shown under the item while it is active (expanded sidebar only). */
  children?: { label: string; href: string; icon: LucideIcon }[]
}

export const PRIMARY_NAV: NavItem[] = [
  { label: "Campaigns", href: "/campaigns", icon: Megaphone, shortcut: ["g", "c"] },
  { label: "Leads", href: "/leads", icon: Contact, shortcut: ["g", "l"] },
  { label: "Organizations", href: "/organizations", icon: Building2, shortcut: ["g", "o"] },
]

export const SYSTEM_NAV: NavItem[] = [
  {
    label: "Settings",
    href: "/settings",
    icon: Settings,
    shortcut: ["g", "s"],
    children: [
      { label: "Providers", href: "/settings/providers", icon: PlugZap },
      { label: "Models", href: "/settings/models", icon: Cpu },
      { label: "Budgets", href: "/settings/budgets", icon: Wallet },
      { label: "General", href: "/settings/general", icon: SlidersHorizontal },
    ],
  },
]

function NavTooltip({ label, shortcut }: { label: string; shortcut: string | string[] }) {
  return (
    <span className="flex items-center gap-2">
      {label}
      <KeyboardShortcut keys={shortcut} sequence={Array.isArray(shortcut)} />
    </span>
  )
}

/** Collapse to icons on tablet widths (768–1279px); mobile uses the off-canvas sheet. */
function useAutoCollapse() {
  const { setOpen, isMobile } = useSidebar()
  useEffect(() => {
    if (isMobile) return
    const mql = window.matchMedia("(max-width: 1279px)")
    const apply = () => {
      if (mql.matches) setOpen(false)
    }
    apply()
    mql.addEventListener("change", apply)
    return () => mql.removeEventListener("change", apply)
    // eslint-disable-next-line react-hooks/exhaustive-deps -- run on breakpoint changes only
  }, [isMobile])
}

/** Active item: tinted background and weight (from the sidebar) plus a brand-coloured icon. */
const ACTIVE_CLASS = "data-[active=true]:[&>svg]:text-brand"

/**
 * Console navigation: workspace switcher, "New campaign", primary and system nav (with settings
 * sub-pages while active) and the user menu. Collapses to icons with tooltips (⌘B / Ctrl+B).
 * `workspaceName` may be a promise; the header shows the brand until it resolves.
 */
export function AppSidebar({ dataSource, workspaceName = "BizHack" }: { dataSource: "mock" | "postgres"; workspaceName?: Promise<string> | string }) {
  const pathname = usePathname()
  const { isMobile, setOpenMobile } = useSidebar()
  useAutoCollapse()
  const isActive = (href: string) => pathname === href || pathname.startsWith(`${href}/`)
  const onNavigate = () => {
    if (isMobile) setOpenMobile(false)
  }

  const renderItems = (items: NavItem[]) =>
    items.map((item) => {
      const active = isActive(item.href)
      return (
        <SidebarMenuItem key={item.href}>
          <SidebarMenuButton asChild isActive={active} className={ACTIVE_CLASS} tooltip={{ children: <NavTooltip label={item.label} shortcut={item.shortcut} /> }}>
            <Link href={item.href} onClick={onNavigate} aria-current={active && pathname === item.href ? "page" : undefined}>
              <item.icon aria-hidden />
              <span>{item.label}</span>
            </Link>
          </SidebarMenuButton>
          {item.children && active && (
            <SidebarMenuSub aria-label={`${item.label} sections`}>
              {item.children.map((c) => {
                const subActive = isActive(c.href)
                return (
                  <SidebarMenuSubItem key={c.href}>
                    <SidebarMenuSubButton asChild isActive={subActive}>
                      <Link href={c.href} onClick={onNavigate} aria-current={subActive ? "page" : undefined}>
                        <span>{c.label}</span>
                      </Link>
                    </SidebarMenuSubButton>
                  </SidebarMenuSubItem>
                )
              })}
            </SidebarMenuSub>
          )}
        </SidebarMenuItem>
      )
    })

  return (
    <Sidebar collapsible="icon" variant="sidebar">
      <SidebarHeader className="gap-3 pt-3">
        <SidebarMenu>
          <SidebarMenuItem>
            <WorkspaceSwitcher name={workspaceName} dataSource={dataSource} />
          </SidebarMenuItem>
          <SidebarMenuItem>
            <SidebarMenuButton
              asChild
              className="border bg-background shadow-xs hover:bg-accent"
              tooltip={{ children: <NavTooltip label="New campaign" shortcut="c" /> }}
            >
              <Link href="/campaigns/new" onClick={onNavigate}>
                <Plus aria-hidden />
                <span>New campaign</span>
                <KeyboardShortcut keys="c" className="ml-auto group-data-[collapsible=icon]:hidden" />
              </Link>
            </SidebarMenuButton>
          </SidebarMenuItem>
        </SidebarMenu>
      </SidebarHeader>
      <SidebarContent>
        <nav aria-label="Main" className="flex min-h-0 flex-1 flex-col">
          <SidebarGroup>
            <SidebarGroupLabel>Workspace</SidebarGroupLabel>
            <SidebarGroupContent>
              <SidebarMenu>{renderItems(PRIMARY_NAV)}</SidebarMenu>
            </SidebarGroupContent>
          </SidebarGroup>
          <SidebarGroup className="mt-auto">
            <SidebarGroupLabel>System</SidebarGroupLabel>
            <SidebarGroupContent>
              <SidebarMenu>{renderItems(SYSTEM_NAV)}</SidebarMenu>
            </SidebarGroupContent>
          </SidebarGroup>
        </nav>
      </SidebarContent>
      <SidebarFooter className="border-t border-sidebar-border pb-3">
        <SidebarMenu>
          <SidebarMenuItem>
            <UserMenu />
          </SidebarMenuItem>
        </SidebarMenu>
      </SidebarFooter>
      <SidebarRail />
    </Sidebar>
  )
}
