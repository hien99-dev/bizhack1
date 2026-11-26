"use client"

import { History } from "lucide-react"
import { useState } from "react"

import { EmptyState } from "@/components/app/empty-state"
import { SectionCard } from "@/components/app/section-card"
import { formatDate, formatNumber, isoDateInDisplayTz } from "@/lib/format"
import type { ActivityEvent } from "@/lib/types"
import { cn } from "@/lib/utils"

import { ACTIVITY_GROUP_LABEL, ACTIVITY_KIND_META, type ActivityGroup } from "../_lib/activity"
import { ActivityFeed } from "./activity-feed"

const GROUPS = Object.keys(ACTIVITY_GROUP_LABEL) as ActivityGroup[]

/** Event log grouped by day, filterable by event group. */
export function ActivityLog({ events }: { events: ActivityEvent[] }) {
  const [group, setGroup] = useState<ActivityGroup | "all">("all")
  const counts = Object.fromEntries(GROUPS.map((g) => [g, events.filter((e) => ACTIVITY_KIND_META[e.kind].group === g).length])) as Record<ActivityGroup, number>
  const visible = group === "all" ? events : events.filter((e) => ACTIVITY_KIND_META[e.kind].group === group)
  const days: { day: string; items: ActivityEvent[] }[] = []
  for (const e of visible) {
    const day = isoDateInDisplayTz(e.at)
    const last = days[days.length - 1]
    if (last?.day === day) last.items.push(e)
    else days.push({ day, items: [e] })
  }

  const chips: { key: ActivityGroup | "all"; label: string; count: number }[] = [
    { key: "all", label: "All", count: events.length },
    ...GROUPS.filter((g) => counts[g] > 0).map((g) => ({ key: g, label: ACTIVITY_GROUP_LABEL[g], count: counts[g] })),
  ]

  return (
    <SectionCard title="Event log" description="Status changes, waves, budget alerts, new leads, QA samples and provider errors.">
      {events.length === 0 ? (
        <EmptyState icon={History} size="sm" title="No events yet" description="Events are recorded from the moment the campaign is created." />
      ) : (
        <div className="flex flex-col gap-4">
          <div className="flex flex-wrap gap-1" role="group" aria-label="Filter events">
            {chips.map((c) => (
              <button
                key={c.key}
                type="button"
                aria-pressed={group === c.key}
                onClick={() => setGroup(c.key)}
                className={cn(
                  "inline-flex h-7 items-center gap-1.5 rounded-full border px-2.5 text-xs font-medium outline-none hover:bg-accent focus-visible:ring-[3px] focus-visible:ring-ring/50",
                  group === c.key ? "border-primary bg-brand-soft text-brand-soft-foreground" : "text-foreground",
                )}
              >
                {c.label}
                <span className={cn("tabular-nums", group === c.key ? "text-brand-soft-foreground/80" : "text-muted-foreground")}>{formatNumber(c.count)}</span>
              </button>
            ))}
          </div>
          <div className="flex flex-col gap-5">
            {days.map((d) => (
              <section key={d.day} aria-labelledby={`day-${d.day}`} className="grid gap-3 md:grid-cols-[8rem_minmax(0,1fr)]">
                <h3 id={`day-${d.day}`} className="text-label pt-1.5 md:sticky md:top-2 md:self-start">
                  {formatDate(d.day)}
                </h3>
                <ActivityFeed events={d.items} />
              </section>
            ))}
          </div>
        </div>
      )}
    </SectionCard>
  )
}
