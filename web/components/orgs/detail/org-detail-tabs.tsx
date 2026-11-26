"use client"

import { useState } from "react"

import { ORG_TABS, type OrgTab } from "@/components/orgs/detail/tabs"
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs"
import { formatNumber } from "@/lib/format"

const LABEL: Record<OrgTab, string> = {
  overview: "Overview",
  evidence: "Evidence",
  pages: "Pages crawled",
  people: "People",
  sources: "Sources",
}

/** Client tabs over server-rendered panels; the active tab is mirrored to ?tab= (shallow). */
export function OrgDetailTabs({
  defaultTab,
  counts,
  panels,
}: {
  defaultTab: OrgTab
  counts: Partial<Record<OrgTab, number>>
  panels: Record<OrgTab, React.ReactNode>
}) {
  const [tab, setTab] = useState<OrgTab>(defaultTab)
  return (
    <Tabs
      value={tab}
      onValueChange={(v) => {
        const next = v as OrgTab
        setTab(next)
        const params = new URLSearchParams(window.location.search)
        if (next === "overview") params.delete("tab")
        else params.set("tab", next)
        const qs = params.toString()
        window.history.replaceState(null, "", `${window.location.pathname}${qs ? `?${qs}` : ""}`)
      }}
      className="gap-5"
    >
      <div className="-mx-1 overflow-x-auto border-b px-1">
        <TabsList className="h-10 gap-1 rounded-none bg-transparent p-0">
          {ORG_TABS.map((t) => (
            <TabsTrigger
              key={t}
              value={t}
              className="relative h-10 flex-none rounded-md border-0 px-3 text-muted-foreground shadow-none after:absolute after:inset-x-2 after:-bottom-px after:h-0.5 after:rounded-full data-[state=active]:bg-transparent data-[state=active]:text-foreground data-[state=active]:shadow-none data-[state=active]:after:bg-primary dark:data-[state=active]:bg-transparent"
            >
              {LABEL[t]}
              {counts[t] !== undefined && (
                <span className="rounded-full bg-muted px-1.5 text-xs leading-5 font-medium text-muted-foreground tabular-nums">{formatNumber(counts[t])}</span>
              )}
            </TabsTrigger>
          ))}
        </TabsList>
      </div>
      {ORG_TABS.map((t) => (
        <TabsContent key={t} value={t} className="outline-none">
          {panels[t]}
        </TabsContent>
      ))}
    </Tabs>
  )
}
