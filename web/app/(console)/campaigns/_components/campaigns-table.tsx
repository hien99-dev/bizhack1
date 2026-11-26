"use client"

import type { ColumnDef, SortingState } from "@tanstack/react-table"
import { Search, SearchX, X } from "lucide-react"
import Link from "next/link"
import { useSearchParams } from "next/navigation"
import { useOptimistic, useRef, useState, useTransition } from "react"
import { toast } from "sonner"

import { CountryBadge } from "@/components/app/country-badge"
import { DataTable, DataTableColumnHeader } from "@/components/app/data-table"
import { EmptyState } from "@/components/app/empty-state"
import { Money, RelativeTime } from "@/components/app/format"
import { StatusBadge } from "@/components/app/status-badge"
import { TruncatedText } from "@/components/app/truncated-text"
import { Button } from "@/components/ui/button"
import { InputGroup, InputGroupAddon, InputGroupButton, InputGroupInput } from "@/components/ui/input-group"
import { COUNTRIES, getCountry } from "@/lib/countries"
import { commandStateLabel, isQueued, WORKER_HINT } from "@/lib/commands"
import { updateCampaignStatusAction } from "@/lib/data/actions"
import { formatNumber, formatPercent, formatUsd } from "@/lib/format"
import { icpLabel } from "@/lib/seed/icps"
import { CAMPAIGN_STATUS_META } from "@/lib/status"
import { matchesQuery } from "@/lib/translit"
import type { CampaignStatus, CampaignSummary, CountryCode } from "@/lib/types"

import { CampaignRowActions, type StatusChange } from "./campaign-row-actions"
import { FacetedFilter } from "./faceted-filter"
import { IcpChips } from "./icp-chips"
import { budgetTone, Meter } from "./meter"

/** Display / sort order for statuses: live work first, finished last. */
const STATUS_ORDER: CampaignStatus[] = ["running", "budget_blocked", "paused", "approved", "draft", "exhausted", "done"]

function lastTouched(c: CampaignSummary): string {
  return c.stats.last_activity_at ?? c.updated_at
}

function budgetText(v: number): string {
  return formatUsd(v, { precision: Number.isInteger(v) ? "whole" : "cost" })
}

function parseList<T extends string>(raw: string | null, allowed: readonly T[]): T[] {
  if (!raw) return []
  const set = new Set(raw.split(","))
  return allowed.filter((a) => set.has(a))
}

const COUNTRY_CODES_ORDER = COUNTRIES.map((c) => c.code)

/*
 * Sticky first (name) and last (actions) columns while the table scrolls sideways. Sticky cells
 * need an opaque background that tracks the row's hover / open-menu state.
 */
const STICKY_CELL =
  "sticky z-[1] bg-card group-hover/row:bg-[color-mix(in_oklch,var(--muted)_50%,var(--card))] group-has-aria-expanded/row:bg-[color-mix(in_oklch,var(--muted)_50%,var(--card))]"
const STICKY_HEAD =
  "z-20 bg-[color-mix(in_oklch,var(--muted)_50%,var(--card))] supports-[backdrop-filter]:bg-[color-mix(in_oklch,var(--muted)_50%,var(--card))]"

/**
 * Campaigns table with search, status and country filters (synced to the URL with
 * history.replaceState, so a reload or shared link keeps them), client-side sorting and
 * optimistic status changes from the row menu.
 */
export function CampaignsTable({ campaigns }: { campaigns: CampaignSummary[] }) {
  const searchParams = useSearchParams()
  const [query, setQuery] = useState(() => searchParams.get("q") ?? "")
  const [statuses, setStatuses] = useState<CampaignStatus[]>(() => parseList(searchParams.get("status"), STATUS_ORDER))
  const [countries, setCountries] = useState<CountryCode[]>(() => parseList(searchParams.get("country"), COUNTRY_CODES_ORDER))
  const [sorting, setSorting] = useState<SortingState>([{ id: "updated", desc: true }])
  const searchRef = useRef<HTMLInputElement>(null)

  const [, startTransition] = useTransition()
  const [rows, applyOptimistic] = useOptimistic(campaigns, (state, patch: { id: string; status: CampaignStatus }) =>
    state.map((c) => (c.id === patch.id ? { ...c, status: patch.status } : c)),
  )

  function syncUrl(next: { q?: string; status?: CampaignStatus[]; country?: CountryCode[] }) {
    const params = new URLSearchParams(window.location.search)
    const q = next.q ?? query
    const st = next.status ?? statuses
    const co = next.country ?? countries
    if (q.trim()) params.set("q", q.trim())
    else params.delete("q")
    if (st.length) params.set("status", st.join(","))
    else params.delete("status")
    if (co.length) params.set("country", co.join(","))
    else params.delete("country")
    const qs = params.toString()
    window.history.replaceState(null, "", qs ? `?${qs}` : window.location.pathname)
  }

  const updateQuery = (q: string) => {
    setQuery(q)
    syncUrl({ q })
  }
  const updateStatuses = (st: CampaignStatus[]) => {
    setStatuses(st)
    syncUrl({ status: st })
  }
  const updateCountries = (co: CountryCode[]) => {
    setCountries(co)
    syncUrl({ country: co })
  }
  const clearAll = () => {
    setQuery("")
    setStatuses([])
    setCountries([])
    syncUrl({ q: "", status: [], country: [] })
    searchRef.current?.focus()
  }

  const matchesSearch = (c: CampaignSummary) => {
    const q = query.trim()
    if (!q) return true
    const country = getCountry(c.country)
    return matchesQuery([c.name, c.condition_text, country.name, country.name_local, c.country, ...c.icp_keys.map(icpLabel)], q)
  }

  const searched = rows.filter(matchesSearch)
  const filtered = searched
    .filter((c) => statuses.length === 0 || statuses.includes(c.status))
    .filter((c) => countries.length === 0 || countries.includes(c.country))

  // Facet counts respect the other active filters (status counts ignore the status filter, etc.).
  const statusCounts = new Map<CampaignStatus, number>()
  for (const c of searched) {
    if (countries.length && !countries.includes(c.country)) continue
    statusCounts.set(c.status, (statusCounts.get(c.status) ?? 0) + 1)
  }
  const countryCounts = new Map<CountryCode, number>()
  for (const c of searched) {
    if (statuses.length && !statuses.includes(c.status)) continue
    countryCounts.set(c.country, (countryCounts.get(c.country) ?? 0) + 1)
  }
  const presentCountries = new Set(rows.map((c) => c.country))

  const onStatusChange: StatusChange = async (campaign, next, verb) => {
    return new Promise<boolean>((resolve) => {
      startTransition(async () => {
        applyOptimistic({ id: campaign.id, status: next })
        const res = await updateCampaignStatusAction(campaign.id, next)
        if (res.ok && isQueued(res.data.command)) {
          toast.success(`${commandStateLabel(res.data.command.kind, res.data.command.status)}: ${campaign.name}`, { description: WORKER_HINT })
          resolve(true)
        } else if (res.ok) {
          toast.success(`${verb}: ${campaign.name}`, { description: `Status is now ${CAMPAIGN_STATUS_META[next].label.toLowerCase()}.` })
          resolve(true)
        } else {
          toast.error(`Couldn't update “${campaign.name}”`, { description: res.error })
          resolve(false)
        }
      })
    })
  }

  const columns: ColumnDef<CampaignSummary, unknown>[] = [
    {
      id: "name",
      accessorFn: (c) => c.name.toLocaleLowerCase(),
      header: ({ column }) => <DataTableColumnHeader column={column} title="Campaign" />,
      size: 260,
      meta: { className: `${STICKY_CELL} left-0`, headerClassName: `${STICKY_HEAD} left-0` },
      cell: ({ row }) => (
        <div className="flex w-[clamp(12rem,22vw,17rem)] min-w-0 flex-col">
          <Link
            href={`/campaigns/${row.original.id}`}
            className="truncate font-medium text-foreground underline-offset-4 outline-none hover:underline focus-visible:rounded-sm focus-visible:ring-[3px] focus-visible:ring-ring/50"
            title={row.original.name}
          >
            {row.original.name}
          </Link>
          <TruncatedText text={row.original.condition_text} className="text-xs text-muted-foreground" />
        </div>
      ),
    },
    {
      id: "country",
      accessorFn: (c) => c.country,
      header: ({ column }) => <DataTableColumnHeader column={column} title="Country" />,
      size: 76,
      cell: ({ row }) => <CountryBadge code={row.original.country} />,
    },
    {
      id: "status",
      accessorFn: (c) => STATUS_ORDER.indexOf(c.status),
      header: ({ column }) => <DataTableColumnHeader column={column} title="Status" />,
      size: 132,
      cell: ({ row }) => <StatusBadge kind="campaign" status={row.original.status} tooltip />,
    },
    {
      id: "progress",
      accessorFn: (c) => c.stats.progress,
      header: ({ column }) => <DataTableColumnHeader column={column} title="Leads" />,
      size: 160,
      cell: ({ row }) => {
        const c = row.original
        const text = `${formatNumber(c.stats.leads_counted)} / ${formatNumber(c.lead_target)} leads`
        return (
          <div className="flex w-36 flex-col gap-1.5">
            <div className="flex items-baseline justify-between gap-2 text-xs">
              <span className="tabular-nums">
                <span className="font-medium text-foreground">{formatNumber(c.stats.leads_counted)}</span>
                <span className="text-muted-foreground"> / {formatNumber(c.lead_target)} leads</span>
              </span>
              <span className="text-muted-foreground tabular-nums">{formatPercent(Math.min(c.stats.progress, 9.99))}</span>
            </div>
            <Meter value={c.stats.progress} tone={c.stats.progress >= 1 ? "success" : "brand"} label="Progress to lead target" valueText={text} />
          </div>
        )
      },
    },
    {
      id: "spend",
      accessorFn: (c) => c.stats.spend_usd,
      header: ({ column }) => <DataTableColumnHeader column={column} title="Spend" />,
      size: 148,
      cell: ({ row }) => {
        const c = row.original
        const text = `${formatUsd(c.stats.spend_usd)} of ${budgetText(c.budget_usd)}`
        return (
          <div className="flex w-32 flex-col gap-1.5">
            <span className="text-xs tabular-nums">
              <span className="font-medium text-foreground">{formatUsd(c.stats.spend_usd)}</span>
              <span className="text-muted-foreground"> of {budgetText(c.budget_usd)}</span>
            </span>
            <Meter value={c.stats.budget_used} tone={budgetTone(c.stats.budget_used)} label="Budget used" valueText={text} />
          </div>
        )
      },
    },
    {
      id: "cpl",
      accessorFn: (c) => c.stats.cost_per_lead_usd ?? undefined,
      sortUndefined: "last",
      header: ({ column }) => <DataTableColumnHeader column={column} title="Cost / lead" align="right" />,
      size: 100,
      meta: { align: "right" },
      cell: ({ row }) =>
        row.original.stats.cost_per_lead_usd === null ? (
          <span className="text-muted-foreground" aria-label="No leads yet">
            —
          </span>
        ) : (
          <Money value={row.original.stats.cost_per_lead_usd} precision="unit" className="text-sm" />
        ),
    },
    {
      id: "icps",
      header: "Org types",
      enableSorting: false,
      size: 184,
      cell: ({ row }) => <IcpChips icps={row.original.icp_keys} />,
    },
    {
      id: "updated",
      accessorFn: (c) => new Date(lastTouched(c)).getTime(),
      header: ({ column }) => <DataTableColumnHeader column={column} title="Updated" align="right" />,
      size: 96,
      meta: { align: "right" },
      cell: ({ row }) => <RelativeTime date={lastTouched(row.original)} className="text-xs text-muted-foreground" />,
    },
    {
      id: "actions",
      header: () => <span className="sr-only">Actions</span>,
      enableSorting: false,
      size: 48,
      meta: {
        align: "right",
        label: "Actions",
        className: `${STICKY_CELL} right-0`,
        headerClassName: `${STICKY_HEAD} right-0`,
      },
      cell: ({ row }) => <CampaignRowActions campaign={row.original} onStatusChange={onStatusChange} />,
    },
  ]

  const hasFilters = Boolean(query.trim()) || statuses.length > 0 || countries.length > 0

  return (
    <section aria-label="Campaign list" className="flex flex-col gap-3">
      <div className="flex flex-wrap items-center gap-2">
        <InputGroup className="h-8 w-full sm:w-72">
          <InputGroupAddon>
            <Search aria-hidden />
          </InputGroupAddon>
          <InputGroupInput
            ref={searchRef}
            type="search"
            value={query}
            onChange={(e) => updateQuery(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Escape" && query) {
                e.preventDefault()
                e.stopPropagation()
                updateQuery("")
              }
            }}
            placeholder="Search campaigns…"
            aria-label="Search campaigns by name, condition, country or organisation type"
            className="h-8 [&::-webkit-search-cancel-button]:hidden"
          />
          {query && (
            <InputGroupAddon align="inline-end">
              <InputGroupButton size="icon-xs" aria-label="Clear search" onClick={() => updateQuery("")}>
                <X aria-hidden />
              </InputGroupButton>
            </InputGroupAddon>
          )}
        </InputGroup>
        <FacetedFilter
          title="Status"
          searchable={false}
          selected={statuses}
          onChange={updateStatuses}
          options={STATUS_ORDER.map((s) => {
            const meta = CAMPAIGN_STATUS_META[s]
            const Icon = meta.icon
            return { value: s, label: meta.label, icon: <Icon aria-hidden className="size-4 text-muted-foreground" />, count: statusCounts.get(s) ?? 0 }
          })}
        />
        <FacetedFilter
          title="Country"
          selected={countries}
          onChange={updateCountries}
          options={COUNTRIES.filter((c) => presentCountries.has(c.code) || countries.includes(c.code)).map((c) => ({
            value: c.code,
            label: c.name,
            keywords: [c.name_local, c.code],
            icon: (
              <span aria-hidden className="text-sm leading-none">
                {c.flag}
              </span>
            ),
            count: countryCounts.get(c.code) ?? 0,
          }))}
        />
        {hasFilters && (
          <Button variant="ghost" size="sm" className="h-8 px-2 text-muted-foreground" onClick={clearAll}>
            Reset
            <X aria-hidden />
          </Button>
        )}
        <p className="ml-auto text-xs text-muted-foreground tabular-nums" aria-live="polite">
          {hasFilters ? `${formatNumber(filtered.length)} of ${formatNumber(rows.length)} campaigns` : `${formatNumber(rows.length)} campaigns`}
        </p>
      </div>
      <DataTable
        label="Campaigns"
        columns={columns}
        data={filtered}
        getRowId={(c) => c.id}
        sorting={sorting}
        onSortingChange={setSorting}
        rowHref={(c) => `/campaigns/${c.id}`}
        maxHeight="calc(100svh - 20rem)"
        className="min-h-48"
        empty={
          <EmptyState
            size="sm"
            bordered={false}
            icon={SearchX}
            title="No campaigns match"
            description="Try a different search, or clear the filters to see every campaign."
            action={
              <Button variant="outline" size="sm" onClick={clearAll}>
                Clear filters
              </Button>
            }
          />
        }
      />
    </section>
  )
}
