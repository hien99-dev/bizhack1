"use client"

import type { SortingState, VisibilityState } from "@tanstack/react-table"
import { Building2, SearchX } from "lucide-react"
import Link from "next/link"
import { useRouter } from "next/navigation"
import { useCallback, useEffect, useMemo, useOptimistic, useRef, useState, useTransition } from "react"

import { DataTablePagination } from "@/components/app/data-table"
import { EmptyState } from "@/components/app/empty-state"
import { ExplorerTable, type TableDensity } from "@/components/leads/explorer-table"
import { FacetFilter, ResetFiltersButton, type FacetOption } from "@/components/leads/facet-filter"
import type { CampaignOption } from "@/components/leads/server"
import { ColumnsMenu, DensityToggle, SearchBox, ShortcutsHint } from "@/components/leads/toolbar-controls"
import { usePersistentState } from "@/components/leads/use-persistent-state"
import {
  DEFAULT_ORG_COLUMN_VISIBILITY,
  ORG_COLUMN_IDS,
  ORG_COLUMN_LABEL,
  orgColumns,
  orgHref,
  orgSortingToSort,
  orgSortToSorting,
  type OrgColumnId,
} from "@/components/orgs/org-columns"
import {
  DEFAULT_ORGS_QUERY,
  hasActiveOrgFilters,
  ORG_PAGE_SIZES,
  serializeOrgsQuery,
  type OrgListItem,
  type OrgsQuery,
} from "@/components/orgs/query"
import { Button } from "@/components/ui/button"
import { COUNTRIES } from "@/lib/countries"
import { ICPS } from "@/lib/seed/icps"
import { ORG_STATUS_GROUPS, ORG_STATUS_META, VERDICT_META } from "@/lib/status"
import { VERDICTS, type CountryCode, type IcpKey, type OrgStatus, type Paginated, type Verdict } from "@/lib/types"

export interface OrgsExplorerProps {
  data: Paginated<OrgListItem>
  query: OrgsQuery
  basePath: string
  /** Fixed campaign scope (hides the campaign filter). */
  scope?: { campaignId?: string }
  campaigns?: CampaignOption[]
}

const COUNTRY_OPTIONS: FacetOption<CountryCode>[] = COUNTRIES.map((c) => ({
  value: c.code,
  label: c.name,
  hint: c.name_local,
  keywords: [c.code],
  render: (
    <span className="flex min-w-0 items-center gap-2">
      <span aria-hidden>{c.flag}</span>
      <span className="truncate">{c.name}</span>
    </span>
  ),
}))

const ICP_OPTIONS: FacetOption<IcpKey>[] = ICPS.map((i) => ({ value: i.key, label: i.short_label, keywords: [i.label] }))

const STATUS_OPTIONS: FacetOption<OrgStatus>[] = ORG_STATUS_GROUPS.flatMap((g) =>
  g.statuses.map((s) => {
    const meta = ORG_STATUS_META[s]
    const Icon = meta.icon
    return {
      value: s,
      label: meta.label,
      hint: g.label,
      render: (
        <span className="flex items-center gap-2">
          <Icon aria-hidden className="size-4 text-muted-foreground" />
          {meta.label}
        </span>
      ),
    }
  }),
)

const VERDICT_OPTIONS: FacetOption<Verdict>[] = VERDICTS.map((v) => {
  const meta = VERDICT_META[v]
  const Icon = meta.icon
  return {
    value: v,
    label: meta.label,
    render: (
      <span className="flex items-center gap-2">
        <Icon aria-hidden className="size-4 text-muted-foreground" />
        {meta.label}
      </span>
    ),
  }
})

const WEBSITE_OPTIONS: FacetOption<"yes" | "no">[] = [
  { value: "yes", label: "Has own website" },
  { value: "no", label: "No own website" },
]
const LEADS_OPTIONS: FacetOption<"yes" | "no">[] = [
  { value: "yes", label: "Has leads" },
  { value: "no", label: "No leads yet" },
]

const SHORTCUTS = [
  { keys: "j", label: "Next organization" },
  { keys: "k", label: "Previous organization" },
  { keys: "enter", label: "Open organization" },
  { keys: "mod+k", label: "Command palette" },
]

const tri = (v: boolean | null): ("yes" | "no")[] => (v === null ? [] : [v ? "yes" : "no"])
const fromTri = (v: ("yes" | "no")[]): boolean | null => (v[0] === "yes" ? true : v[0] === "no" ? false : null)

/** Universe explorer: every org across campaigns with filters, preferences and keyboard nav. */
export function OrgsExplorer({ data, query, basePath, scope = {}, campaigns = [] }: OrgsExplorerProps) {
  const router = useRouter()
  const [pending, startNav] = useTransition()
  const [q, setOptimisticQuery] = useOptimistic(query)
  const [cursorId, setCursorId] = useState<string | null>(null)
  const [search, setSearch] = useState(query.q)
  const searchTimer = useRef<ReturnType<typeof setTimeout> | null>(null)
  const [visibility, setVisibility] = usePersistentState<VisibilityState>("bizhack:orgs:columns:v1", DEFAULT_ORG_COLUMN_VISIBILITY)
  const [density, setDensity] = usePersistentState<TableDensity>("bizhack:orgs:density", "comfortable", (v): v is TableDensity => v === "comfortable" || v === "compact")

  const campaignId = scope.campaignId ?? q.campaign

  const navigate = useCallback(
    (next: OrgsQuery) => {
      startNav(() => {
        setOptimisticQuery(next)
        router.replace(`${basePath}${serializeOrgsQuery(next)}`, { scroll: false })
      })
    },
    [basePath, router, setOptimisticQuery],
  )
  const update = useCallback(
    (patch: Partial<OrgsQuery>) => {
      const paging = "page" in patch || "size" in patch
      navigate({ ...q, ...patch, ...(paging ? {} : { page: 1 }) })
    },
    [navigate, q],
  )

  const latestQuery = useRef(q)
  useEffect(() => {
    latestQuery.current = q
  }, [q])
  useEffect(() => {
    const timer = searchTimer
    // Don't fire a pending search after leaving the page (it would navigate back here).
    return () => {
      if (timer.current) clearTimeout(timer.current)
    }
  }, [])

  function onSearchChange(v: string) {
    setSearch(v)
    if (searchTimer.current) clearTimeout(searchTimer.current)
    searchTimer.current = setTimeout(() => navigate({ ...latestQuery.current, q: v, page: 1 }), 300)
  }
  function onSearchSubmit(v: string) {
    if (searchTimer.current) clearTimeout(searchTimer.current)
    if (v.trim() !== q.q.trim()) update({ q: v })
  }
  function resetFilters() {
    setSearch("")
    if (searchTimer.current) clearTimeout(searchTimer.current)
    update({ ...DEFAULT_ORGS_QUERY, sort: q.sort, size: q.size })
  }

  const columns = useMemo(() => orgColumns({ campaignId }), [campaignId])
  const sorting = useMemo(() => orgSortToSorting(q.sort), [q.sort])
  const onSortingChange = useCallback(
    (updater: SortingState | ((old: SortingState) => SortingState)) => {
      const next = typeof updater === "function" ? updater(sorting) : updater
      const sort = orgSortingToSort(next)
      if (sort) navigate({ ...q, sort, page: 1 })
    },
    [sorting, navigate, q],
  )
  const open = useCallback(
    (row: OrgListItem, opts: { newTab: boolean }) => {
      const href = orgHref(row, campaignId)
      if (opts.newTab) window.open(href, "_blank", "noopener")
      else router.push(href)
    },
    [router, campaignId],
  )

  const filtersActive = hasActiveOrgFilters(q, scope)
  const toggleable = ORG_COLUMN_IDS.filter((c) => c !== "name").map((id) => ({ id, label: ORG_COLUMN_LABEL[id] }))
  const campaignOptions: FacetOption<string>[] = campaigns.map((c) => ({ value: c.id, label: c.name, keywords: [c.country] }))

  return (
    <div className="flex flex-col gap-3">
      <div className="flex flex-wrap items-center gap-2" role="search" aria-label="Filter organizations">
        <SearchBox value={search} onChange={onSearchChange} onSubmit={onSearchSubmit} placeholder="Search name, city or domain…" label="Search organizations" />
        {!scope.campaignId && campaigns.length > 0 && (
          <FacetFilter title="Campaign" options={campaignOptions} selected={q.campaign ? [q.campaign] : []} onChange={(v) => update({ campaign: v[0] ?? null })} single searchable />
        )}
        <FacetFilter title="Country" options={COUNTRY_OPTIONS} selected={q.country} onChange={(v) => update({ country: v })} searchable />
        <FacetFilter title="Type" options={ICP_OPTIONS} selected={q.icp} onChange={(v) => update({ icp: v })} />
        <FacetFilter title="Status" options={STATUS_OPTIONS} selected={q.status} onChange={(v) => update({ status: v })} searchable />
        <FacetFilter title="Verdict" options={VERDICT_OPTIONS} selected={q.verdict} onChange={(v) => update({ verdict: v })} searchable={false} />
        <FacetFilter title="Website" options={WEBSITE_OPTIONS} selected={tri(q.website)} onChange={(v) => update({ website: fromTri(v) })} single searchable={false} />
        <FacetFilter title="Leads" options={LEADS_OPTIONS} selected={tri(q.leads)} onChange={(v) => update({ leads: fromTri(v) })} single searchable={false} />
        {filtersActive && <ResetFiltersButton onClick={resetFilters} />}
        <div className="ml-auto flex items-center gap-2">
          <ShortcutsHint items={SHORTCUTS} />
          <DensityToggle value={density} onChange={setDensity} />
          <ColumnsMenu<OrgColumnId>
            columns={toggleable}
            visibility={visibility}
            onChange={(id, v) => setVisibility((prev) => ({ ...prev, [id]: v }))}
            onReset={() => setVisibility(DEFAULT_ORG_COLUMN_VISIBILITY)}
          />
        </div>
      </div>

      <ExplorerTable<OrgListItem>
        label="Organizations"
        columns={columns}
        data={data.items}
        getRowId={(r) => r.id}
        columnVisibility={visibility}
        sorting={sorting}
        onSortingChange={onSortingChange}
        cursorId={cursorId}
        onCursorChange={setCursorId}
        onOpenRow={open}
        density={density}
        pending={pending}
        stickyColumnIds={["name"]}
        growColumnId="name"
        keyboard
        empty={
          filtersActive ? (
            <EmptyState
              icon={SearchX}
              title="No organizations match these filters"
              description="Search is script-insensitive — “Ужице” and “uzice” both work. Try fewer filters."
              action={<Button onClick={resetFilters}>Clear filters</Button>}
              size="sm"
              bordered={false}
            />
          ) : (
            <EmptyState
              icon={Building2}
              title="No organizations yet"
              description="Organisations are discovered from registries, maps and OpenStreetMap when a campaign starts."
              action={
                <Button asChild>
                  <Link href="/campaigns/new">Create a campaign</Link>
                </Button>
              }
              size="sm"
              bordered={false}
            />
          )
        }
      />

      <DataTablePagination
        page={data.page}
        pageSize={q.size}
        total={data.total}
        onPageChange={(p) => update({ page: p })}
        onPageSizeChange={(s) => update({ size: s, page: 1 })}
        pageSizeOptions={[...ORG_PAGE_SIZES]}
      />
    </div>
  )
}
