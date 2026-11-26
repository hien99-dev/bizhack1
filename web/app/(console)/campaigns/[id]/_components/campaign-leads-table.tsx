"use client"

import type { ColumnDef, SortingState } from "@tanstack/react-table"
import { Contact, Download, Flag, SearchX } from "lucide-react"
import Link from "next/link"
import { useMemo, useState } from "react"

import { CONTACT_CHANNEL_META } from "@/components/app/brand-icons"
import { CopyButton } from "@/components/app/copy-button"
import { DataTable, DataTableColumnHeader, DataTablePagination } from "@/components/app/data-table"
import { EmptyState } from "@/components/app/empty-state"
import { RelativeTime } from "@/components/app/format"
import { Mono } from "@/components/app/mono"
import { StatusBadge, TONE_ICON_CLASS } from "@/components/app/status-badge"
import { TierBadge } from "@/components/app/tier-badge"
import { TruncatedText } from "@/components/app/truncated-text"
import { Button } from "@/components/ui/button"
import { Switch } from "@/components/ui/switch"
import { countryLang } from "@/lib/countries"
import { formatNumber, formatPercent, pluralize } from "@/lib/format"
import { personaLabel } from "@/lib/seed/personas"
import { TIER_META } from "@/lib/tiers"
import { CONTACT_TIERS, type ContactTier, type LeadRow, type LeadSort, type Paginated } from "@/lib/types"
import { cn } from "@/lib/utils"

import { VERIFY_META } from "../_lib/contact-meta"
import { SearchFilter, useUrlParams } from "./filters"

const SORT_BY_COLUMN: Record<string, LeadSort["field"]> = { org: "org_name", tier: "tier", confidence: "confidence", created: "created_at" }
const COLUMN_BY_SORT: Partial<Record<LeadSort["field"], string>> = { org_name: "org", tier: "tier", confidence: "confidence", created_at: "created" }

/**
 * Compact, campaign-scoped leads table. Row click opens the shared lead sheet on /leads
 * (?lead=<id>). The /leads screen owns the full-featured table.
 */
export function CampaignLeadsTable({
  campaignId,
  data,
  filters,
  sort,
  tierCounts,
  totalInCampaign,
}: {
  campaignId: string
  data: Paginated<LeadRow>
  filters: { tier: ContactTier[]; q: string; counted: boolean }
  sort: LeadSort
  tierCounts: Partial<Record<ContactTier, number>>
  totalInCampaign: number
}) {
  const { pending, setParams } = useUrlParams()
  const [searchKey, setSearchKey] = useState(0)
  const filtered = filters.tier.length > 0 || filters.q !== "" || filters.counted
  const tiers = new Set(filters.tier)
  const exportHref = `/campaigns/${campaignId}/leads/export${filters.tier.length ? `?tier=${filters.tier.join(",")}` : ""}`
  const sorting: SortingState = [{ id: COLUMN_BY_SORT[sort.field] ?? "tier", desc: sort.dir === "desc" }]

  const toggleTier = (t: ContactTier) => {
    const next = new Set(tiers)
    if (next.has(t)) next.delete(t)
    else next.add(t)
    setParams({ tier: CONTACT_TIERS.filter((x) => next.has(x)).join(",") })
  }
  const clearAll = () => {
    setSearchKey((k) => k + 1)
    setParams({ tier: null, q: null, counted: null })
  }

  const columns = useMemo<ColumnDef<LeadRow, unknown>[]>(
    () => [
      {
        id: "org",
        accessorFn: (r) => r.org_name_latn ?? r.org_name,
        header: ({ column }) => <DataTableColumnHeader column={column} title="Organization" />,
        size: 240,
        cell: ({ row }) => {
          const r = row.original
          const lang = countryLang(r.country, null)
          const sub = [r.org_name_latn && r.org_name_latn !== r.org_name ? r.org_name_latn : null, r.city].filter(Boolean).join(" · ")
          return (
            <Link
              href={`/leads?lead=${r.lead_id}`}
              className="flex max-w-[230px] min-w-0 flex-col rounded-sm outline-none hover:underline focus-visible:ring-[3px] focus-visible:ring-ring/50"
            >
              <TruncatedText text={r.org_name} lang={lang} className="font-medium" tooltip={false} />
              {sub && <TruncatedText text={sub} className="text-xs text-muted-foreground" tooltip={false} />}
            </Link>
          )
        },
      },
      {
        id: "person",
        header: "Decision-maker",
        size: 190,
        enableSorting: false,
        cell: ({ row }) => {
          const r = row.original
          if (!r.person_name) return <span className="text-muted-foreground">Org-level contact</span>
          const lang = countryLang(r.country, null)
          return (
            <span className="flex max-w-[180px] min-w-0 flex-col">
              <TruncatedText text={r.person_name} lang={lang} tooltip={false} />
              <TruncatedText
                text={[r.person_role_raw, r.persona_key ? personaLabel(r.persona_key) : r.person_role].filter(Boolean).join(" · ")}
                lang={lang}
                className="text-xs text-muted-foreground"
              />
            </span>
          )
        },
      },
      {
        id: "tier",
        accessorFn: (r) => TIER_META[r.tier].rank,
        header: ({ column }) => <DataTableColumnHeader column={column} title="Tier" />,
        size: 64,
        cell: ({ row }) => <TierBadge tier={row.original.tier} size="sm" />,
      },
      {
        id: "contact",
        header: "Contact",
        size: 260,
        enableSorting: false,
        cell: ({ row }) => {
          const r = row.original
          if (!r.contact_value || !r.contact_channel) return <span className="text-muted-foreground">—</span>
          const ch = CONTACT_CHANNEL_META[r.contact_channel]
          const Icon = ch.icon
          const v = r.contact_verify_status ? VERIFY_META[r.contact_verify_status] : null
          const VIcon = v?.icon
          return (
            <span className="flex max-w-[250px] min-w-0 items-center gap-1.5">
              <Icon aria-hidden className="size-3.5 shrink-0 text-muted-foreground" />
              <span className="sr-only">{ch.label}:</span>
              <Mono truncate title={r.contact_value} className={cn(r.tier === "B2" && "text-warning-soft-foreground")}>
                {r.contact_value}
              </Mono>
              {VIcon && (
                <span title={v.label} className="inline-flex shrink-0">
                  <VIcon aria-hidden className={cn("size-3.5", TONE_ICON_CLASS[v.tone])} />
                  <span className="sr-only">{v.label}</span>
                </span>
              )}
              <CopyButton value={r.contact_value} label={`Copy ${ch.label.toLowerCase()}`} className="opacity-0 group-hover/row:opacity-100 focus-visible:opacity-100" />
            </span>
          )
        },
      },
      {
        id: "confidence",
        accessorFn: (r) => r.confidence ?? -1,
        header: ({ column }) => <DataTableColumnHeader column={column} title="Confidence" align="right" />,
        size: 96,
        meta: { align: "right" },
        cell: ({ row }) => (row.original.confidence != null ? formatPercent(row.original.confidence) : <span className="text-muted-foreground">—</span>),
      },
      {
        id: "qa",
        header: "QA",
        size: 110,
        enableSorting: false,
        cell: ({ row }) => <StatusBadge kind="qa" status={row.original.qa_status} variant="plain" size="sm" />,
      },
      {
        id: "status",
        header: "Status",
        size: 104,
        enableSorting: false,
        cell: ({ row }) => <StatusBadge kind="lead" status={row.original.lead_status} size="sm" />,
      },
      {
        id: "created",
        accessorFn: (r) => r.created_at,
        header: ({ column }) => <DataTableColumnHeader column={column} title="Found" align="right" />,
        size: 80,
        meta: { align: "right" },
        cell: ({ row }) => <RelativeTime date={row.original.created_at} tooltip={false} className="text-muted-foreground" />,
      },
    ],
    [],
  )

  return (
    <div className="flex flex-col gap-3">
      <h2 className="sr-only">Leads</h2>
      <div className="flex flex-wrap items-center gap-2" role="search" aria-label="Filter leads">
        <SearchFilter key={searchKey} value={filters.q} onCommit={(q) => setParams({ q })} placeholder="Search org, person, email…" label="Search leads" />
        <div className="flex flex-wrap items-center gap-1" role="group" aria-label="Filter by contact tier">
          {CONTACT_TIERS.map((t) => {
            const on = tiers.has(t)
            return (
              <button
                key={t}
                type="button"
                aria-pressed={on}
                title={TIER_META[t].description}
                onClick={() => toggleTier(t)}
                className={cn(
                  "inline-flex h-8 items-center gap-1.5 rounded-md border px-2.5 text-xs font-semibold outline-none hover:bg-accent focus-visible:ring-[3px] focus-visible:ring-ring/50",
                  on ? "border-primary bg-brand-soft text-brand-soft-foreground" : "border-dashed text-foreground",
                )}
              >
                {TIER_META[t].flagged && <Flag aria-hidden className="size-3" />}
                {t}
                <span className={cn("font-normal tabular-nums", on ? "text-brand-soft-foreground/80" : "text-muted-foreground")}>{formatNumber(tierCounts[t] ?? 0)}</span>
              </button>
            )
          })}
        </div>
        <label className="inline-flex h-8 items-center gap-2 px-1 text-sm">
          <Switch checked={filters.counted} onCheckedChange={(v) => setParams({ counted: v ? "1" : null })} aria-label="Only leads counted toward the target" />
          Counted only
        </label>
        {filtered && (
          <Button variant="ghost" size="sm" onClick={clearAll}>
            Clear filters
          </Button>
        )}
        <div className="ml-auto flex items-center gap-3">
          <p className="text-sm text-muted-foreground tabular-nums" aria-live="polite">
            {filtered ? `${formatNumber(data.total)} of ${pluralize(totalInCampaign, "lead")}` : pluralize(data.total, "lead")}
          </p>
          {data.total > 0 ? (
            <Button variant="outline" size="sm" asChild>
              <a href={exportHref} download>
                <Download aria-hidden />
                Export CSV
              </a>
            </Button>
          ) : (
            <Button variant="outline" size="sm" disabled>
              <Download aria-hidden />
              Export CSV
            </Button>
          )}
        </div>
      </div>

      <div className={cn("flex flex-col gap-3 transition-opacity", pending && "opacity-60")} aria-busy={pending || undefined}>
        <DataTable
          label="Leads in this campaign"
          columns={columns}
          data={data.items}
          getRowId={(r) => r.lead_id}
          rowHref={(r) => `/leads?lead=${r.lead_id}`}
          sorting={sorting}
          manualSorting
          onSortingChange={(updater) => {
            const next = typeof updater === "function" ? updater(sorting) : updater
            const s = next[0]
            if (!s) return setParams({ sort: null, dir: null })
            setParams({ sort: SORT_BY_COLUMN[s.id] ?? "tier", dir: s.desc ? "desc" : "asc" })
          }}
          maxHeight="calc(100svh - 17rem)"
          empty={
            filtered ? (
              <EmptyState
                icon={SearchX}
                size="sm"
                bordered={false}
                title="No leads match these filters"
                description="Try another tier or clear the search."
                action={
                  <Button variant="outline" size="sm" onClick={clearAll}>
                    Clear filters
                  </Button>
                }
              />
            ) : (
              <EmptyState
                icon={Contact}
                size="sm"
                bordered={false}
                title="No leads yet"
                description="Leads appear once qualified orgs have a named decision-maker or a usable org contact."
              />
            )
          }
        />
        {data.total > 0 && (
          <DataTablePagination page={data.page} pageSize={data.page_size} total={data.total} onPageChange={(p) => setParams({ page: String(p) }, { resetPage: false })} />
        )}
      </div>
    </div>
  )
}
