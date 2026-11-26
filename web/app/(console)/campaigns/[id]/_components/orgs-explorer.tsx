"use client"

import type { ColumnDef, SortingState } from "@tanstack/react-table"
import { Building2, SearchX } from "lucide-react"
import { Suspense, use, useCallback, useMemo, useState } from "react"

import { DataTable, DataTableColumnHeader, DataTablePagination } from "@/components/app/data-table"
import { EmptyState } from "@/components/app/empty-state"
import { RelativeTime } from "@/components/app/format"
import { StatusBadge, TONE_ICON_CLASS } from "@/components/app/status-badge"
import { TruncatedText } from "@/components/app/truncated-text"
import { formatSpend } from "@/components/charts/format"
import { Button } from "@/components/ui/button"
import { Skeleton } from "@/components/ui/skeleton"
import { countryLang } from "@/lib/countries"
import { formatNumber, formatPercent } from "@/lib/format"
import { getIcp } from "@/lib/seed/icps"
import { ORG_STATUS_GROUPS, ORG_STATUS_META, VERDICT_META } from "@/lib/status"
import { ORG_STATUSES, VERDICTS, type OrgRow, type OrgSort, type OrgStatus, type Paginated, type Verdict } from "@/lib/types"
import { cn } from "@/lib/utils"

import { FacetFilter, SearchFilter, useUrlParams } from "./filters"
import { OrgSheet } from "./org-sheet"

const SORT_BY_COLUMN: Record<string, OrgSort["field"]> = {
  org: "name",
  status: "status",
  verdict: "confidence",
  cost: "cost_usd",
  updated: "updated_at",
}
const COLUMN_BY_SORT = Object.fromEntries(Object.entries(SORT_BY_COLUMN).map(([k, v]) => [v, k])) as Record<OrgSort["field"], string>

function EvidenceCount({ counts, orgId }: { counts: Promise<Record<string, number>>; orgId: string }) {
  const map = use(counts)
  const n = map[orgId]
  return <span className={cn(n === undefined && "text-muted-foreground")}>{n === undefined ? "—" : formatNumber(n)}</span>
}

export function OrgsExplorer({
  campaignId,
  data,
  filters,
  sort,
  statusCounts,
  totalInCampaign,
  evidenceCounts,
}: {
  campaignId: string
  data: Paginated<OrgRow>
  filters: { status: OrgStatus[]; verdict: Verdict[]; q: string }
  sort: OrgSort
  statusCounts: Partial<Record<OrgStatus, number>>
  totalInCampaign: number
  evidenceCounts: Promise<Record<string, number>>
}) {
  const { pending, setParams, searchParams } = useUrlParams()
  const [selected, setSelected] = useState<string | null>(() => searchParams.get("org"))
  const [searchKey, setSearchKey] = useState(0)
  const filtered = filters.status.length > 0 || filters.verdict.length > 0 || filters.q !== ""

  // Open/close the sheet without a server round trip; the URL stays shareable (?org=…).
  const openOrg = useCallback((id: string | null) => {
    setSelected(id)
    const url = new URL(window.location.href)
    if (id) url.searchParams.set("org", id)
    else url.searchParams.delete("org")
    window.history.replaceState(null, "", url)
  }, [])

  const sorting: SortingState = [{ id: COLUMN_BY_SORT[sort.field] ?? "updated", desc: sort.dir === "desc" }]

  const columns = useMemo<ColumnDef<OrgRow, unknown>[]>(
    () => [
      {
        id: "org",
        accessorFn: (r) => r.name_latn ?? r.name_orig,
        header: ({ column }) => <DataTableColumnHeader column={column} title="Organization" />,
        size: 320,
        cell: ({ row }) => {
          const r = row.original
          const lang = countryLang(r.country, r.script)
          const sub = [r.name_latn && r.name_latn !== r.name_orig ? r.name_latn : null, r.city].filter(Boolean).join(" · ")
          return (
            <button
              type="button"
              onClick={() => openOrg(r.id)}
              className="flex w-full max-w-[300px] min-w-0 flex-col rounded-sm text-left outline-none focus-visible:ring-[3px] focus-visible:ring-ring/50"
              aria-label={`Open details for ${r.name_latn ?? r.name_orig}`}
            >
              <TruncatedText text={r.name_orig} lang={lang} className="font-medium" tooltip={false} />
              {sub && <TruncatedText text={sub} className="text-xs text-muted-foreground" tooltip={false} />}
            </button>
          )
        },
      },
      {
        id: "type",
        header: "Type",
        size: 150,
        enableSorting: false,
        cell: ({ row }) => (
          <TruncatedText text={row.original.icp_types.map((k) => getIcp(k).short_label).join(", ") || "—"} className="max-w-[140px] text-muted-foreground" />
        ),
      },
      {
        id: "status",
        accessorFn: (r) => r.campaign_org?.status ?? "",
        header: ({ column }) => <DataTableColumnHeader column={column} title="Status" />,
        size: 150,
        cell: ({ row }) => (row.original.campaign_org ? <StatusBadge kind="org" status={row.original.campaign_org.status} size="sm" /> : "—"),
      },
      {
        id: "verdict",
        accessorFn: (r) => r.campaign_org?.confidence ?? -1,
        header: ({ column }) => <DataTableColumnHeader column={column} title="Verdict" />,
        size: 160,
        cell: ({ row }) => {
          const co = row.original.campaign_org
          if (!co?.verdict) return <span className="text-muted-foreground">—</span>
          return (
            <span className="inline-flex items-center gap-2">
              <StatusBadge kind="verdict" status={co.verdict} variant="plain" size="sm" />
              {co.confidence != null && <span className="text-xs text-muted-foreground tabular-nums">{formatPercent(co.confidence)}</span>}
            </span>
          )
        },
      },
      {
        id: "evidence",
        header: "Evidence",
        size: 90,
        enableSorting: false,
        meta: { align: "right" },
        cell: ({ row }) =>
          row.original.campaign_org?.verdict_id ? (
            <Suspense fallback={<Skeleton className="ml-auto h-4 w-5" />}>
              <EvidenceCount counts={evidenceCounts} orgId={row.original.id} />
            </Suspense>
          ) : (
            <span className="text-muted-foreground">—</span>
          ),
      },
      {
        id: "cost",
        accessorFn: (r) => r.campaign_org?.cost_usd ?? 0,
        header: ({ column }) => <DataTableColumnHeader column={column} title="Cost" align="right" />,
        size: 100,
        meta: { align: "right" },
        cell: ({ row }) => formatSpend(row.original.campaign_org?.cost_usd ?? 0),
      },
      {
        id: "updated",
        accessorFn: (r) => r.campaign_org?.updated_at ?? r.updated_at,
        header: ({ column }) => <DataTableColumnHeader column={column} title="Updated" align="right" />,
        size: 110,
        meta: { align: "right" },
        cell: ({ row }) => <RelativeTime date={row.original.campaign_org?.updated_at ?? row.original.updated_at} tooltip={false} className="text-muted-foreground" />,
      },
    ],
    [evidenceCounts, openOrg],
  )

  const statusOptions = ORG_STATUSES.map((s) => ({
    value: s,
    label: ORG_STATUS_META[s].label,
    icon: ORG_STATUS_META[s].icon,
    iconClassName: TONE_ICON_CLASS[ORG_STATUS_META[s].tone],
    count: statusCounts[s] ?? 0,
  }))
  const verdictOptions = VERDICTS.map((v) => ({
    value: v,
    label: VERDICT_META[v].label,
    icon: VERDICT_META[v].icon,
    iconClassName: TONE_ICON_CLASS[VERDICT_META[v].tone],
  }))

  const clearAll = () => {
    setSearchKey((k) => k + 1)
    setParams({ status: null, verdict: null, q: null })
  }

  return (
    <div className="flex flex-col gap-3">
      <h2 className="sr-only">Organizations</h2>
      <div className="flex flex-wrap items-center gap-2" role="search" aria-label="Filter organizations">
        <SearchFilter key={searchKey} value={filters.q} onCommit={(q) => setParams({ q })} placeholder="Search name, city, domain…" label="Search organizations" />
        <FacetFilter
          label="Status"
          options={statusOptions}
          groups={ORG_STATUS_GROUPS.map((g) => ({ label: g.label, values: g.statuses }))}
          selected={filters.status}
          onChange={(v) => setParams({ status: v.join(",") })}
        />
        <FacetFilter label="Verdict" options={verdictOptions} selected={filters.verdict} onChange={(v) => setParams({ verdict: v.join(",") })} />
        {filtered && (
          <Button variant="ghost" size="sm" onClick={clearAll}>
            Clear filters
          </Button>
        )}
        <p className="ml-auto text-sm text-muted-foreground tabular-nums" aria-live="polite">
          {filtered ? `${formatNumber(data.total)} of ${formatNumber(totalInCampaign)} orgs` : `${formatNumber(data.total)} orgs`}
        </p>
      </div>

      <div className={cn("flex flex-col gap-3 transition-opacity", pending && "opacity-60")} aria-busy={pending || undefined}>
        <DataTable
          label="Organizations in this campaign"
          columns={columns}
          data={data.items}
          getRowId={(r) => r.id}
          onRowClick={(r) => openOrg(r.id)}
          activeRowId={selected ?? undefined}
          sorting={sorting}
          manualSorting
          onSortingChange={(updater) => {
            const next = typeof updater === "function" ? updater(sorting) : updater
            const s = next[0]
            if (!s) return setParams({ sort: null, dir: null })
            setParams({ sort: SORT_BY_COLUMN[s.id] ?? "updated_at", dir: s.desc ? "desc" : "asc" })
          }}
          maxHeight="calc(100svh - 17rem)"
          empty={
            filtered ? (
              <EmptyState
                icon={SearchX}
                size="sm"
                bordered={false}
                title="No orgs match these filters"
                description="Try another status or verdict, or clear the search."
                action={
                  <Button variant="outline" size="sm" onClick={clearAll}>
                    Clear filters
                  </Button>
                }
              />
            ) : (
              <EmptyState
                icon={Building2}
                size="sm"
                bordered={false}
                title="No organizations yet"
                description="Discovery runs when the campaign starts; orgs appear here as candidates."
              />
            )
          }
        />
        {data.total > 0 && (
          <DataTablePagination page={data.page} pageSize={data.page_size} total={data.total} onPageChange={(p) => setParams({ page: String(p) }, { resetPage: false })} />
        )}
      </div>

      <OrgSheet campaignId={campaignId} orgId={selected} onOpenChange={(open) => !open && openOrg(null)} />
    </div>
  )
}
