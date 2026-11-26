"use client"

import { Download } from "lucide-react"
import { useSearchParams } from "next/navigation"
import { useCallback, useState } from "react"
import { toast } from "sonner"

import { bulkUpdateLeadStatusAction, exportLeadsCsvAction } from "@/components/leads/actions"
import type { LeadsScope } from "@/components/leads/query"
import { Button } from "@/components/ui/button"
import { Spinner } from "@/components/ui/spinner"
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip"
import { pluralize } from "@/lib/format"

export function downloadCsv(csv: string, filename: string) {
  const blob = new Blob([csv], { type: "text/csv;charset=utf-8" })
  const url = URL.createObjectURL(blob)
  const a = document.createElement("a")
  a.href = url
  a.download = filename
  a.rel = "noopener"
  document.body.appendChild(a)
  a.click()
  a.remove()
  setTimeout(() => URL.revokeObjectURL(url), 2000)
}

/** Current URL params without explorer-only state (the open sheet). */
export function exportParams(searchParams: URLSearchParams): Record<string, string> {
  const out: Record<string, string> = {}
  searchParams.forEach((v, k) => {
    if (k !== "lead") out[k] = v
  })
  return out
}

/**
 * Export leads to CSV (selected ids or everything matching the URL filters), download it, and
 * offer "Mark as exported" for leads that were still ready.
 */
export function useLeadExport(scope?: LeadsScope) {
  const [exporting, setExporting] = useState(false)
  const run = useCallback(
    async (input: { ids: string[] } | { params: Record<string, string> }) => {
      setExporting(true)
      try {
        const res = await exportLeadsCsvAction({ ...input, scope })
        if (!res.ok) {
          toast.error("Export failed", { description: res.error })
          return false
        }
        const { csv, filename, count, ready_ids } = res.data
        downloadCsv(csv, filename)
        toast.success(`Exported ${pluralize(count, "lead")}`, {
          description: filename,
          duration: 10_000,
          action:
            ready_ids.length > 0
              ? {
                  label: "Mark as exported",
                  onClick: async () => {
                    const r = await bulkUpdateLeadStatusAction(ready_ids, "exported")
                    if (r.ok) toast.success(`Marked ${pluralize(r.data.updated, "lead")} as exported`)
                    else toast.error("Couldn't update the leads", { description: r.error })
                  },
                }
              : undefined,
        })
        return true
      } finally {
        setExporting(false)
      }
    },
    [scope],
  )
  return { exportLeads: run, exporting }
}

/** "Export CSV" for a page header: exports every lead matching the current URL filters. */
export function ExportLeadsButton({ scope, variant = "default" }: { scope?: LeadsScope; variant?: "default" | "outline" }) {
  const searchParams = useSearchParams()
  const { exportLeads, exporting } = useLeadExport(scope)
  return (
    <Tooltip>
      <TooltipTrigger asChild>
        <Button variant={variant} onClick={() => void exportLeads({ params: exportParams(new URLSearchParams(searchParams.toString())) })} disabled={exporting}>
          {exporting ? <Spinner /> : <Download aria-hidden />}
          Export CSV
        </Button>
      </TooltipTrigger>
      <TooltipContent>Exports every lead matching the current view and filters</TooltipContent>
    </Tooltip>
  )
}

/** Static placeholder while the header button's URL state resolves. */
export function ExportLeadsButtonFallback({ variant = "default" }: { variant?: "default" | "outline" }) {
  return (
    <Button variant={variant} disabled>
      <Download aria-hidden />
      Export CSV
    </Button>
  )
}
