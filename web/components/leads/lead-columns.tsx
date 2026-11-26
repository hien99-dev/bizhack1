"use client"

import type { ColumnDef, SortingState, VisibilityState } from "@tanstack/react-table"
import Link from "next/link"

import { DataTableColumnHeader } from "@/components/app/data-table"
import { Percent } from "@/components/app/format"
import { RelativeTime } from "@/components/app/relative-time"
import { StatusBadge } from "@/components/app/status-badge"
import { TruncatedText } from "@/components/app/truncated-text"
import { LeadContactCell, LeadEvidenceCell, LeadLinkedInCell, LeadOrgCell, LeadPersonCell } from "@/components/leads/lead-cells"
import type { LeadListItem } from "@/components/leads/query"
import { formatDate, formatNumber } from "@/lib/format"
import { icpLabel } from "@/lib/seed/icps"
import type { LeadSort } from "@/lib/types"

/** Column ids of the leads table, in display order. */
export const LEAD_COLUMN_IDS = ["org", "person", "contact", "linkedin", "evidence", "campaign", "icp", "qa", "status", "score", "confidence", "last_event", "created"] as const
export type LeadColumnId = (typeof LEAD_COLUMN_IDS)[number]

export const LEAD_COLUMN_LABEL: Record<LeadColumnId, string> = {
  org: "Organization",
  person: "Person",
  contact: "Contact & tier",
  linkedin: "LinkedIn",
  evidence: "Evidence",
  campaign: "Campaign",
  icp: "Org type",
  qa: "QA",
  status: "Lead status",
  score: "Score",
  confidence: "Confidence",
  last_event: "Last event",
  created: "Created",
}

/** Columns users can't hide. */
export const LEAD_FIXED_COLUMNS: LeadColumnId[] = ["org"]

export const DEFAULT_LEAD_COLUMN_VISIBILITY: VisibilityState = {
  icp: false,
  status: false,
  score: false,
  confidence: false,
  last_event: false,
}

/** Table column ↔ server sort field. */
const SORT_FIELD: Partial<Record<LeadColumnId, LeadSort["field"]>> = {
  org: "org_name",
  contact: "tier",
  score: "score",
  confidence: "confidence",
  last_event: "last_event_date",
  created: "created_at",
}

export function sortToSorting(sort: LeadSort): SortingState {
  const col = (Object.entries(SORT_FIELD) as [LeadColumnId, LeadSort["field"]][]).find(([, f]) => f === sort.field)?.[0]
  return col ? [{ id: col, desc: sort.dir === "desc" }] : []
}

export function sortingToSort(sorting: SortingState): LeadSort | null {
  const s = sorting[0]
  const field = s ? SORT_FIELD[s.id as LeadColumnId] : undefined
  return field ? { field, dir: s.desc ? "desc" : "asc" } : null
}

export function leadColumns({ onOpen, scoped }: { onOpen: (row: LeadListItem) => void; scoped?: boolean }): ColumnDef<LeadListItem, unknown>[] {
  const cols: ColumnDef<LeadListItem, unknown>[] = [
    {
      id: "org",
      accessorFn: (r) => r.org_name_latn ?? r.org_name,
      size: 248,
      enableHiding: false,
      header: ({ column }) => <DataTableColumnHeader column={column} title="Organization" />,
      cell: ({ row }) => <LeadOrgCell row={row.original} onOpen={() => onOpen(row.original)} />,
    },
    {
      id: "person",
      size: 216,
      header: "Person",
      cell: ({ row }) => <LeadPersonCell row={row.original} />,
    },
    {
      id: "contact",
      accessorFn: (r) => r.tier,
      size: 288,
      header: ({ column }) => <DataTableColumnHeader column={column} title="Contact & tier" />,
      cell: ({ row }) => <LeadContactCell row={row.original} />,
    },
    {
      id: "linkedin",
      size: 76,
      header: () => <span>LinkedIn</span>,
      meta: { align: "center" },
      cell: ({ row }) => <LeadLinkedInCell url={row.original.person_linkedin_url} name={row.original.person_name} />,
    },
    {
      id: "evidence",
      size: 92,
      header: "Evidence",
      cell: ({ row }) => <LeadEvidenceCell row={row.original} onOpen={() => onOpen(row.original)} />,
    },
    {
      id: "campaign",
      size: 180,
      header: "Campaign",
      cell: ({ row }) => (
        <Link
          href={`/campaigns/${row.original.campaign_id}`}
          className="block min-w-0 rounded-sm text-sm text-muted-foreground outline-none hover:text-foreground hover:underline focus-visible:ring-[3px] focus-visible:ring-ring/50"
        >
          <TruncatedText text={row.original.campaign_name} tooltip={false} />
        </Link>
      ),
    },
    {
      id: "icp",
      size: 140,
      header: "Org type",
      cell: ({ row }) =>
        row.original.icp_types.length ? (
          <TruncatedText text={row.original.icp_types.map(icpLabel).join(", ")} className="text-sm text-muted-foreground" tooltip={false} />
        ) : (
          <span className="text-muted-foreground">—</span>
        ),
    },
    {
      id: "qa",
      size: 124,
      header: "QA",
      cell: ({ row }) => <StatusBadge kind="qa" status={row.original.qa_status} variant="plain" />,
    },
    {
      id: "status",
      size: 124,
      header: "Lead status",
      cell: ({ row }) => <StatusBadge kind="lead" status={row.original.lead_status} variant="plain" />,
    },
    {
      id: "score",
      accessorFn: (r) => r.score ?? -1,
      size: 84,
      sortDescFirst: true,
      meta: { align: "right" },
      header: ({ column }) => <DataTableColumnHeader column={column} title="Score" align="right" />,
      cell: ({ row }) => <span className="tabular-nums">{formatNumber(row.original.score, { maximumFractionDigits: 2, minimumFractionDigits: 2 })}</span>,
    },
    {
      id: "confidence",
      accessorFn: (r) => r.confidence ?? -1,
      size: 112,
      sortDescFirst: true,
      meta: { align: "right" },
      header: ({ column }) => <DataTableColumnHeader column={column} title="Confidence" align="right" />,
      cell: ({ row }) => <Percent value={row.original.confidence} />,
    },
    {
      id: "last_event",
      accessorFn: (r) => r.last_event_date ?? "",
      size: 120,
      sortDescFirst: true,
      header: ({ column }) => <DataTableColumnHeader column={column} title="Last event" />,
      cell: ({ row }) => <span className="text-sm whitespace-nowrap tabular-nums">{row.original.last_event_date ? formatDate(row.original.last_event_date) : "—"}</span>,
    },
    {
      id: "created",
      accessorFn: (r) => r.created_at,
      size: 104,
      sortDescFirst: true,
      header: ({ column }) => <DataTableColumnHeader column={column} title="Created" />,
      cell: ({ row }) => <RelativeTime date={row.original.created_at} className="text-sm text-muted-foreground" />,
    },
  ]
  return scoped ? cols.filter((c) => c.id !== "campaign") : cols
}
