"use client"

import type { LucideIcon } from "lucide-react"
import Link from "next/link"
import { usePathname } from "next/navigation"

import { cn } from "@/lib/utils"

export interface TabNavItem {
  label: string
  href: string
  icon?: LucideIcon
  /** Count badge (e.g. number of leads). */
  count?: number
  /** Match only the exact path (use for the index tab). */
  exact?: boolean
}

/** Route-based tabs (each tab is a URL). Use for page sections like campaign detail and settings. */
export function TabNav({ items, label, className }: { items: TabNavItem[]; label: string; className?: string }) {
  const pathname = usePathname()
  return (
    <nav aria-label={label} className={cn("-mx-1 overflow-x-auto border-b", className)}>
      <ul className="flex min-w-max items-center gap-1 px-1">
        {items.map((item) => {
          const active = item.exact ? pathname === item.href : pathname === item.href || pathname.startsWith(`${item.href}/`)
          const Icon = item.icon
          return (
            <li key={item.href}>
              <Link
                href={item.href}
                aria-current={active ? "page" : undefined}
                className={cn(
                  "relative inline-flex h-10 items-center gap-2 rounded-md px-3 text-sm font-medium whitespace-nowrap text-muted-foreground transition-colors outline-none",
                  "hover:text-foreground focus-visible:ring-[3px] focus-visible:ring-ring/50",
                  "after:absolute after:inset-x-2 after:-bottom-px after:h-0.5 after:rounded-full",
                  active && "text-foreground after:bg-primary",
                )}
              >
                {Icon && <Icon aria-hidden className="size-4" />}
                {item.label}
                {item.count !== undefined && (
                  <span className="rounded-full bg-muted px-1.5 text-xs leading-5 font-medium text-muted-foreground tabular-nums">
                    {item.count.toLocaleString("en-US")}
                  </span>
                )}
              </Link>
            </li>
          )
        })}
      </ul>
    </nav>
  )
}
