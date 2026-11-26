"use client"

import type { RowSelectionState, SortingState, VisibilityState } from "@tanstack/react-table"
import { Contact, Mail, SearchX } from "lucide-react"
import Link from "next/link"
import { useRouter, useSearchParams } from "next/navigation"
import { useCallback, useEffect, useMemo, useOptimistic, useRef, useState, useTransition } from "react"
import { toast } from "sonner"

import { LinkedInIcon } from "@/components/app/brand-icons"
import { DataTablePagination } from "@/components/app/data-table"
import { EmptyState } from "@/components/app/empty-state"
import { TierBadge } from "@/components/app/tier-badge"
import { addLeadsToManualQueueAction, bulkUpdateLeadQaAction, listLeadIdsAction } from "@/components/leads/actions"
import { BulkActionsBar, QUEUE_KINDS } from "@/components/leads/bulk-actions-bar"
import { ExplorerTable, type TableDensity } from "@/components/leads/explorer-table"
import { FacetFilter, ResetFiltersButton, ToggleFilter, type FacetOption } from "@/components/leads/facet-filter"
import {
  DEFAULT_LEAD_COLUMN_VISIBILITY,
  LEAD_COLUMN_IDS,
  LEAD_COLUMN_LABEL,
  LEAD_FIXED_COLUMNS,
  leadColumns,
  sortingToSort,
  sortToSorting,
  type LeadColumnId,
} from "@/components/leads/lead-columns"
import { LeadDetailSheet } from "@/components/leads/lead-detail-sheet"
import type { QueueableKind } from "@/components/leads/manual-queue"
import { QaRejectDialog } from "@/components/leads/qa-reject-dialog"
import {
  DEFAULT_LEADS_QUERY,
  hasActiveLeadFilters,
  LEAD_PAGE_SIZES,
  LEAD_VIEWS,
  serializeLeadsQuery,
  type LeadListItem,
  type LeadsQuery,
  type LeadsScope,
  type LeadViewKey,
} from "@/components/leads/query"
import type { CampaignOption, LeadsPageData } from "@/components/leads/server"
import { ColumnsMenu, DensityToggle, SearchBox, ShortcutsHint, ViewTabs } from "@/components/leads/toolbar-controls"
import { exportParams, useLeadExport } from "@/components/leads/use-lead-export"
import { usePersistentState } from "@/components/leads/use-persistent-state"
import { Button } from "@/components/ui/button"
import { COUNTRIES } from "@/lib/countries"
import { updateLeadQaAction } from "@/lib/data/actions"
import { pluralize } from "@/lib/format"
import { ICPS } from "@/lib/seed/icps"
import { QA_STATUS_META } from "@/lib/status"
import { TIER_META } from "@/lib/tiers"
import { CONTACT_TIERS, QA_STATUSES, type ContactTier, type CountryCode, type IcpKey, type QaStatus } from "@/lib/types"
import { cn } from "@/lib/utils"

export interface LeadsExplorerProps {
  data: LeadsPageData
  /** Parsed from the URL on the server (parseLeadsQuery). */
  query: LeadsQuery
  /** Path the URL state is written to, e.g. "/leads" or "/campaigns/<id>/leads". */
  basePath: string
  /** Fixed scope: hides the campaign filter/column and constrains exports. */
  scope?: LeadsScope
  /** Options for the campaign filter (omit when scoped). */
  campaigns?: CampaignOption[]
  /** Show "Export CSV" in the toolbar (turn off when the page header has it). */
  toolbarExport?: boolean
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

const TIER_OPTIONS: FacetOption<ContactTier>[] = CONTACT_TIERS.map((t) => ({
  value: t,
  label: t,
  keywords: [TIER_META[t].short],
  render: (
    <span className="flex min-w-0 items-center gap-2">
      <TierBadge tier={t} size="sm" tooltip={false} />
      <span className="truncate text-muted-foreground">{TIER_META[t].short}</span>
    </span>
  ),
}))

const ICP_OPTIONS: FacetOption<IcpKey>[] = ICPS.map((i) => ({ value: i.key, label: i.short_label, keywords: [i.label] }))

const QA_OPTIONS: FacetOption<QaStatus>[] = QA_STATUSES.map((q) => {
  const meta = QA_STATUS_META[q]
  const Icon = meta.icon
  return {
    value: q,
    label: meta.label.replace(/^QA /, "").replace(/^./, (c) => c.toUpperCase()),
    render: (
      <span className="flex items-center gap-2">
        <Icon aria-hidden className="size-4 text-muted-foreground" />
        {meta.label}
      </span>
    ),
  }
})

const SHORTCUTS = [
  { keys: "j", label: "Next lead" },
  { keys: "k", label: "Previous lead" },
  { keys: "enter", label: "Open details" },
  { keys: "x", label: "Select / deselect" },
  { keys: "esc", label: "Close or clear selection" },
  { keys: "mod+k", label: "Command palette" },
]

function setLeadParam(id: string | null) {
  const params = new URLSearchParams(window.location.search)
  if (id) params.set("lead", id)
  else params.delete("lead")
  const qs = params.toString()
  window.history.replaceState(null, "", `${window.location.pathname}${qs ? `?${qs}` : ""}`)
}

/**
 * The leads screen: saved views, search + filters, column/density preferences, the leads table
 * with keyboard navigation and bulk actions, pagination, and the lead detail sheet (?lead=<id>).
 * URL is the source of truth for filters; the server re-renders on change (kept on screen while
 * pending), QA changes are optimistic.
 */
export function LeadsExplorer({ data, query, basePath, scope = {}, campaigns = [], toolbarExport = true }: LeadsExplorerProps) {
  const router = useRouter()
  const searchParams = useSearchParams()
  const openLeadId = searchParams.get("lead")

  const [navPending, startNav] = useTransition()
  const [, startMutation] = useTransition()
  const [q, setOptimisticQuery] = useOptimistic(query)
  const [rows, patchRows] = useOptimistic(data.page.items, (state: LeadListItem[], p: { ids: string[]; patch: Partial<LeadListItem> }) =>
    state.map((r) => (p.ids.includes(r.lead_id) ? { ...r, ...p.patch } : r)),
  )

  const [selection, setSelection] = useState<RowSelectionState>({})
  const [cursorId, setCursorId] = useState<string | null>(openLeadId)
  const [allMatching, setAllMatching] = useState(false)
  const [selectingAll, setSelectingAll] = useState(false)
  const [bulkRejectOpen, setBulkRejectOpen] = useState(false)
  const [busy, setBusy] = useState(false)
  const [search, setSearch] = useState(query.q)
  const searchTimer = useRef<ReturnType<typeof setTimeout> | null>(null)

  const [visibility, setVisibility] = usePersistentState<VisibilityState>("bizhack:leads:columns:v1", DEFAULT_LEAD_COLUMN_VISIBILITY)
  const [density, setDensity] = usePersistentState<TableDensity>("bizhack:leads:density", "comfortable", (v): v is TableDensity => v === "comfortable" || v === "compact")
  const { exportLeads, exporting } = useLeadExport(scope)

  const scoped = Boolean(scope.campaignId)
  const selectedIds = useMemo(() => Object.keys(selection).filter((k) => selection[k]), [selection])

  /* URL state ------------------------------------------------------------------------------- */

  const navigate = useCallback(
    (next: LeadsQuery) => {
      const url = `${basePath}${serializeLeadsQuery(next, { lead: new URLSearchParams(window.location.search).get("lead") })}`
      startNav(() => {
        setOptimisticQuery(next)
        router.replace(url, { scroll: false })
      })
    },
    [basePath, router, setOptimisticQuery],
  )

  const update = useCallback(
    (patch: Partial<LeadsQuery>) => {
      const paging = "page" in patch || "size" in patch
      if (!paging) {
        setSelection({})
        setAllMatching(false)
      }
      navigate({ ...q, ...patch, ...(paging ? {} : { page: 1 }) })
    },
    [navigate, q],
  )

  // The debounced search must apply on top of the latest filters, not the ones from when typing began.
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
    searchTimer.current = setTimeout(() => {
      setSelection({})
      setAllMatching(false)
      navigate({ ...latestQuery.current, q: v, page: 1 })
    }, 300)
  }
  function onSearchSubmit(v: string) {
    if (searchTimer.current) clearTimeout(searchTimer.current)
    if (v.trim() !== q.q.trim()) update({ q: v })
  }
  function resetFilters() {
    setSearch("")
    if (searchTimer.current) clearTimeout(searchTimer.current)
    update({ ...DEFAULT_LEADS_QUERY, view: q.view, sort: q.sort, size: q.size })
  }

  /* Sheet ----------------------------------------------------------------------------------- */

  const openIndex = openLeadId ? rows.findIndex((r) => r.lead_id === openLeadId) : -1

  const openLead = useCallback((row: LeadListItem) => {
    setCursorId(row.lead_id)
    setLeadParam(row.lead_id)
  }, [])

  const onCursorChange = useCallback(
    (id: string | null) => {
      setCursorId(id)
      if (openLeadId && id) setLeadParam(id)
    },
    [openLeadId],
  )

  function navigateSheet(dir: 1 | -1) {
    const next = rows[openIndex + dir]
    if (next) openLead(next)
  }

  /* Mutations ------------------------------------------------------------------------------- */

  const mutateQa = useCallback(
    (ids: string[], qa: QaStatus, reason?: string): Promise<boolean> => {
      const before = new Map(rows.filter((r) => ids.includes(r.lead_id)).map((r) => [r.lead_id, r.qa_status]))
      return new Promise<boolean>((resolve) => {
        startMutation(async () => {
          patchRows({ ids, patch: { qa_status: qa } })
          const res = ids.length === 1 ? await updateLeadQaAction(ids[0], qa, reason) : await bulkUpdateLeadQaAction(ids, qa, reason)
          if (!res.ok) {
            toast.error("Couldn't update QA", { description: res.error })
            resolve(false)
            return
          }
          const label = qa === "pass" ? "marked QA passed" : qa === "fail" ? "rejected" : "reset to QA pending"
          toast.success(`${ids.length === 1 ? "Lead" : pluralize(ids.length, "lead")} ${label}`, {
            action: before.size
              ? {
                  label: "Undo",
                  onClick: () => {
                    const groups = new Map<QaStatus, string[]>()
                    for (const [id, s] of before) groups.set(s, [...(groups.get(s) ?? []), id])
                    startMutation(async () => {
                      for (const [s, list] of groups) patchRows({ ids: list, patch: { qa_status: s } })
                      const results = await Promise.all([...groups].map(([s, list]) => bulkUpdateLeadQaAction(list, s)))
                      if (results.every((r) => r.ok)) toast.success("QA change undone")
                      else toast.error("Couldn't undo the QA change")
                    })
                  },
                }
              : undefined,
          })
          resolve(true)
        })
      })
    },
    [rows, patchRows],
  )

  async function bulkQa(qa: QaStatus, reason?: string): Promise<boolean> {
    const ids = selectedIds
    setBusy(true)
    const ok = await mutateQa(ids, qa, reason)
    setBusy(false)
    if (ok) {
      setSelection({})
      setAllMatching(false)
    }
    return ok
  }

  async function queue(kind: QueueableKind) {
    setBusy(true)
    const res = await addLeadsToManualQueueAction(selectedIds, kind)
    setBusy(false)
    const label = QUEUE_KINDS.find((k) => k.kind === kind)?.label ?? kind
    if (!res.ok) {
      toast.error("Couldn't add to the manual queue", { description: res.error })
      return
    }
    const { created, skipped_missing, skipped_duplicate } = res.data
    const notes = [
      skipped_missing ? `${pluralize(skipped_missing, "lead")} skipped — ${kind === "call" ? "no phone number" : kind === "linkedin" ? "no LinkedIn profile" : "missing data"}` : null,
      skipped_duplicate ? `${pluralize(skipped_duplicate, "lead")} already queued` : null,
    ].filter(Boolean)
    if (created === 0) toast.warning(`No ${label.toLowerCase()} tasks added`, { description: notes.join(" · ") || undefined })
    else toast.success(`Added ${pluralize(created, `${label.toLowerCase()} task`)} to the manual queue`, { description: notes.join(" · ") || undefined })
  }

  async function selectAllMatching() {
    setSelectingAll(true)
    const res = await listLeadIdsAction(exportParams(new URLSearchParams(window.location.search)), scope)
    setSelectingAll(false)
    if (!res.ok) {
      toast.error("Couldn't select all leads", { description: res.error })
      return
    }
    setSelection(Object.fromEntries(res.data.map((id) => [id, true])))
    setAllMatching(true)
  }

  /* Table ----------------------------------------------------------------------------------- */

  const columns = useMemo(() => leadColumns({ onOpen: openLead, scoped }), [openLead, scoped])
  const sorting = useMemo(() => sortToSorting(q.sort), [q.sort])
  const onSortingChange = useCallback(
    (updater: SortingState | ((old: SortingState) => SortingState)) => {
      const next = typeof updater === "function" ? updater(sorting) : updater
      const sort = sortingToSort(next)
      if (sort) navigate({ ...q, sort, page: 1 })
    },
    [sorting, navigate, q],
  )

  const toggleable = LEAD_COLUMN_IDS.filter((c) => !LEAD_FIXED_COLUMNS.includes(c) && !(scoped && c === "campaign")).map((id) => ({ id, label: LEAD_COLUMN_LABEL[id] }))
  const filtersActive = hasActiveLeadFilters(q, scope)
  const views = LEAD_VIEWS.map((v) => ({ ...v, count: data.viewCounts[v.key] }))
  const campaignOptions: FacetOption<string>[] = campaigns.map((c) => ({
    value: c.id,
    label: c.name,
    keywords: [c.country],
  }))

  const empty = filtersActive ? (
    <EmptyState
      icon={SearchX}
      title="No leads match these filters"
      description="Try a different search, or clear filters to see every lead in this view."
      action={<Button onClick={resetFilters}>Clear filters</Button>}
      size="sm"
      bordered={false}
    />
  ) : q.view !== "all" ? (
    <EmptyState
      icon={Contact}
      title={q.view === "a-tier" ? "No A-tier leads yet" : q.view === "needs-qa" ? "Nothing waiting for QA" : "Nothing exported yet"}
      description={
        q.view === "a-tier"
          ? "A-tier leads have a named decision-maker with a work email. They appear as campaigns verify emails."
          : q.view === "needs-qa"
            ? "Every lead in scope has been reviewed. Nice work."
            : "Export leads to CSV and mark them as exported to track them here."
      }
      action={
        <Button variant="outline" onClick={() => update({ view: "all" })}>
          Show all leads
        </Button>
      }
      size="sm"
      bordered={false}
    />
  ) : (
    <EmptyState
      icon={Mail}
      title="No leads yet"
      description="Leads appear once a campaign qualifies organisations and finds a named contact. Nothing is ever sent automatically."
      action={
        <Button asChild>
          <Link href="/campaigns/new">Create a campaign</Link>
        </Button>
      }
      size="sm"
      bordered={false}
    />
  )

  return (
    <div className={cn("flex flex-col gap-3", selectedIds.length > 0 && "pb-16")}>
      <div className="flex flex-wrap items-center justify-between gap-2">
        <ViewTabs<LeadViewKey> views={views} active={q.view} onChange={(v) => update({ view: v })} />
        <div className="flex items-center gap-2">
          <ShortcutsHint items={SHORTCUTS} />
          <DensityToggle value={density} onChange={setDensity} />
          <ColumnsMenu<LeadColumnId>
            columns={toggleable}
            visibility={visibility}
            onChange={(id, v) => setVisibility((prev) => ({ ...prev, [id]: v }))}
            onReset={() => setVisibility(DEFAULT_LEAD_COLUMN_VISIBILITY)}
          />
          {toolbarExport && (
            <Button
              variant="outline"
              size="sm"
              className="h-8"
              disabled={exporting || data.page.total === 0}
              onClick={() => void exportLeads({ params: exportParams(new URLSearchParams(window.location.search)) })}
            >
              Export CSV
            </Button>
          )}
        </div>
      </div>

      <div className="flex flex-wrap items-center gap-2" role="search" aria-label="Filter leads">
        <SearchBox value={search} onChange={onSearchChange} onSubmit={onSearchSubmit} placeholder="Search org, person or email…" label="Search leads" />
        {!scoped && campaigns.length > 0 && (
          <FacetFilter title="Campaign" options={campaignOptions} selected={q.campaign ? [q.campaign] : []} onChange={(v) => update({ campaign: v[0] ?? null })} single searchable />
        )}
        <FacetFilter title="Country" options={COUNTRY_OPTIONS} selected={q.country} onChange={(v) => update({ country: v })} searchable />
        <FacetFilter title="Tier" options={TIER_OPTIONS} selected={q.tier} onChange={(v) => update({ tier: v })} searchable={false} />
        <FacetFilter title="Org type" options={ICP_OPTIONS} selected={q.icp} onChange={(v) => update({ icp: v })} />
        <FacetFilter title="QA" options={QA_OPTIONS} selected={q.qa} onChange={(v) => update({ qa: v })} searchable={false} />
        <ToggleFilter pressed={q.linkedin} onPressedChange={(v) => update({ linkedin: v })} icon={LinkedInIcon}>
          Has LinkedIn
        </ToggleFilter>
        <ToggleFilter pressed={q.freemail} onPressedChange={(v) => update({ freemail: v })}>
          Free-mail (B2)
        </ToggleFilter>
        {filtersActive && <ResetFiltersButton onClick={resetFilters} />}
      </div>

      <ExplorerTable<LeadListItem>
        label="Leads"
        columns={columns}
        data={rows}
        getRowId={(r) => r.lead_id}
        rowLabel={(r) => `${r.person_name ?? "org-level lead"} at ${r.org_name_latn ?? r.org_name}`}
        columnVisibility={visibility}
        sorting={sorting}
        onSortingChange={onSortingChange}
        rowSelection={selection}
        onRowSelectionChange={(s) => {
          setSelection(s)
          setAllMatching(false)
        }}
        cursorId={cursorId}
        onCursorChange={onCursorChange}
        activeRowId={openLeadId}
        onOpenRow={openLead}
        density={density}
        pending={navPending}
        empty={empty}
        stickyColumnIds={["org"]}
        growColumnId="org"
        keyboard
      />

      <DataTablePagination
        page={data.page.page}
        pageSize={q.size}
        total={data.page.total}
        onPageChange={(p) => update({ page: p })}
        onPageSizeChange={(s) => update({ size: s, page: 1 })}
        pageSizeOptions={[...LEAD_PAGE_SIZES]}
      />

      <BulkActionsBar
        count={selectedIds.length}
        total={data.page.total}
        allMatchingSelected={allMatching}
        onSelectAllMatching={selectedIds.length >= rows.length && rows.length > 0 ? selectAllMatching : undefined}
        selectingAll={selectingAll}
        busy={busy}
        onQaPass={() => void bulkQa("pass")}
        onQaReject={() => setBulkRejectOpen(true)}
        onExport={() => void exportLeads({ ids: selectedIds })}
        exporting={exporting}
        onQueue={(k) => void queue(k)}
        onClear={() => {
          setSelection({})
          setAllMatching(false)
        }}
      />

      <QaRejectDialog open={bulkRejectOpen} onOpenChange={setBulkRejectOpen} count={selectedIds.length} onConfirm={(reason) => bulkQa("fail", reason)} />

      <LeadDetailSheet
        leadId={openLeadId}
        onOpenChange={(open) => {
          if (!open) setLeadParam(null)
        }}
        onNavigate={openIndex >= 0 ? navigateSheet : undefined}
        hasPrev={openIndex > 0}
        hasNext={openIndex >= 0 && openIndex < rows.length - 1}
        position={openIndex >= 0 ? { index: (data.page.page - 1) * data.page.page_size + openIndex + 1, total: data.page.total } : undefined}
        onQaChange={(id, qa, reason) => mutateQa([id], qa, reason)}
        onSelectLead={(id) => {
          setCursorId(id)
          setLeadParam(id)
        }}
      />
    </div>
  )
}
