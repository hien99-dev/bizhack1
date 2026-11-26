"use client"

import { Cpu, PlugZap, SlidersHorizontal, Wallet } from "lucide-react"

import { TabNav, type TabNavItem } from "@/components/app/tab-nav"

/** Settings sections (client wrapper so the tabs can carry icons). */
export const SETTINGS_SECTIONS: (TabNavItem & { description: string })[] = [
  { label: "Providers", href: "/settings/providers", icon: PlugZap, description: "Ranked adapters per capability, caps and health" },
  { label: "Models", href: "/settings/models", icon: Cpu, description: "LLM task routes, prices and evals" },
  { label: "Budgets", href: "/settings/budgets", icon: Wallet, description: "Monthly budget, alerts and campaign caps" },
  { label: "General", href: "/settings/general", icon: SlidersHorizontal, description: "Workspace defaults, theme and shortcuts" },
]

export function SettingsTabs() {
  return <TabNav label="Settings sections" items={SETTINGS_SECTIONS} />
}
