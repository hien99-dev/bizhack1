"use client"

import type { VisibilityState } from "@tanstack/react-table"
import { useMemo, useState } from "react"

import { ExplorerTable, type TableDensity } from "@/components/leads/explorer-table"
import { DEFAULT_LEAD_COLUMN_VISIBILITY, leadColumns } from "@/components/leads/lead-columns"
import { LeadDetailSheet } from "@/components/leads/lead-detail-sheet"
import type { LeadListItem } from "@/components/leads/query"
import type { LeadRow } from "@/lib/types"

/**
 * Self-contained leads table for embedding (campaign overview, org pages, …): the same columns
 * and cells as /leads, keyboard navigation (j/k/Enter), and the lead detail sheet in local state.
 * For the full screen with filters, URL state and bulk actions use <LeadsView/> instead.
 */
export function LeadsTable({
  rows,
  label = "Leads",
  hideCampaign = false,
  columnVisibility = DEFAULT_LEAD_COLUMN_VISIBILITY,
  density = "comfortable",
  maxHeight,
  empty,
  keyboard = true,
}: {
  /** Rows of v_lead_list. */
  rows: LeadRow[]
  label?: string
  /** Hide the campaign column (e.g. inside a campaign). */
  hideCampaign?: boolean
  columnVisibility?: VisibilityState
  density?: TableDensity
  maxHeight?: string
  empty?: React.ReactNode
  keyboard?: boolean
}) {
  const [openId, setOpenId] = useState<string | null>(null)
  const [cursorId, setCursorId] = useState<string | null>(null)
  const items: LeadListItem[] = rows
  const columns = useMemo(() => leadColumns({ onOpen: (r) => setOpenId(r.lead_id), scoped: hideCampaign }), [hideCampaign])
  const index = openId ? items.findIndex((r) => r.lead_id === openId) : -1

  return (
    <>
      <ExplorerTable<LeadListItem>
        label={label}
        columns={columns}
        data={items}
        getRowId={(r) => r.lead_id}
        columnVisibility={columnVisibility}
        cursorId={cursorId}
        onCursorChange={(id) => {
          setCursorId(id)
          if (openId && id) setOpenId(id)
        }}
        activeRowId={openId}
        onOpenRow={(r) => setOpenId(r.lead_id)}
        density={density}
        empty={empty}
        stickyColumnIds={["org"]}
        growColumnId="org"
        keyboard={keyboard}
        maxHeight={maxHeight}
      />
      <LeadDetailSheet
        leadId={openId}
        onOpenChange={(o) => !o && setOpenId(null)}
        onNavigate={
          index >= 0
            ? (d) => {
                const next = items[index + d]
                if (!next) return
                setOpenId(next.lead_id)
                setCursorId(next.lead_id)
              }
            : undefined
        }
        hasPrev={index > 0}
        hasNext={index >= 0 && index < items.length - 1}
        position={index >= 0 ? { index: index + 1, total: items.length } : undefined}
        onSelectLead={setOpenId}
      />
    </>
  )
}
