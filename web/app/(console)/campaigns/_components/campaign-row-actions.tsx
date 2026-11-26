"use client"

import {
  CheckCheck,
  CircleCheck,
  Copy,
  CopyPlus,
  ExternalLink,
  FileText,
  MoreHorizontal,
  Pause,
  Play,
  Wallet,
} from "lucide-react"
import Link from "next/link"
import { useState } from "react"
import { toast } from "sonner"

import { ConfirmDialog } from "@/components/app/confirm-dialog"
import { Button } from "@/components/ui/button"
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu"
import type { CampaignStatus, CampaignSummary } from "@/lib/types"

export type StatusChange = (campaign: CampaignSummary, next: CampaignStatus, verb: string) => Promise<boolean>

/** Per-row menu: open, status transitions (optimistic, via `onStatusChange`), duplicate, copy ID, mark done. */
export function CampaignRowActions({ campaign, onStatusChange }: { campaign: CampaignSummary; onStatusChange: StatusChange }) {
  const [confirmDone, setConfirmDone] = useState(false)
  const base = `/campaigns/${campaign.id}`
  const s = campaign.status
  const canFinish = s === "running" || s === "paused" || s === "budget_blocked" || s === "exhausted"

  async function copyId() {
    try {
      await navigator.clipboard.writeText(campaign.id)
      toast.success("Campaign ID copied")
    } catch {
      toast.error("Couldn't copy to the clipboard")
    }
  }

  // Menu and dialog are portalled, but React events still bubble to the row: stop them here so
  // clicks inside the dialog never trigger the row's navigation.
  return (
    <div className="contents" data-no-row-click onClick={(e) => e.stopPropagation()}>
      <DropdownMenu>
        <DropdownMenuTrigger asChild>
          <Button variant="ghost" size="icon-sm" aria-label={`Actions for ${campaign.name}`} data-no-row-click className="text-muted-foreground data-[state=open]:bg-accent">
            <MoreHorizontal aria-hidden />
          </Button>
        </DropdownMenuTrigger>
        <DropdownMenuContent align="end" className="w-52">
          <DropdownMenuLabel className="truncate text-xs font-normal text-muted-foreground">{campaign.name}</DropdownMenuLabel>
          <DropdownMenuItem asChild>
            <Link href={base}>
              <ExternalLink aria-hidden />
              Open campaign
            </Link>
          </DropdownMenuItem>
          {s === "draft" && (
            <DropdownMenuItem asChild>
              <Link href={`${base}/spec`}>
                <FileText aria-hidden />
                Review spec
              </Link>
            </DropdownMenuItem>
          )}
          {s === "approved" && (
            <DropdownMenuItem onSelect={() => void onStatusChange(campaign, "running", "Started")}>
              <Play aria-hidden />
              Start campaign
            </DropdownMenuItem>
          )}
          {s === "draft" && (
            <DropdownMenuItem onSelect={() => void onStatusChange(campaign, "approved", "Approved")}>
              <CircleCheck aria-hidden />
              Approve spec
            </DropdownMenuItem>
          )}
          {s === "running" && (
            <DropdownMenuItem onSelect={() => void onStatusChange(campaign, "paused", "Paused")}>
              <Pause aria-hidden />
              Pause
            </DropdownMenuItem>
          )}
          {s === "paused" && (
            <DropdownMenuItem onSelect={() => void onStatusChange(campaign, "running", "Resumed")}>
              <Play aria-hidden />
              Resume
            </DropdownMenuItem>
          )}
          {s === "budget_blocked" && (
            <DropdownMenuItem asChild>
              <Link href={base}>
                <Wallet aria-hidden />
                Raise budget…
              </Link>
            </DropdownMenuItem>
          )}
          <DropdownMenuSeparator />
          <DropdownMenuItem asChild>
            <Link href={`/campaigns/new?from=${encodeURIComponent(campaign.id)}`}>
              <CopyPlus aria-hidden />
              Duplicate as new…
            </Link>
          </DropdownMenuItem>
          <DropdownMenuItem onSelect={() => void copyId()}>
            <Copy aria-hidden />
            Copy campaign ID
          </DropdownMenuItem>
          {canFinish && (
            <>
              <DropdownMenuSeparator />
              <DropdownMenuItem variant="destructive" onSelect={() => setConfirmDone(true)}>
                <CheckCheck aria-hidden />
                Mark as done…
              </DropdownMenuItem>
            </>
          )}
        </DropdownMenuContent>
      </DropdownMenu>
      <ConfirmDialog
        open={confirmDone}
        onOpenChange={setConfirmDone}
        title={`Mark “${campaign.name}” as done?`}
        description="The pipeline stops releasing organisations and no further spend is made. Leads found so far stay available. This can't be undone."
        confirmLabel="Mark as done"
        destructive
        onConfirm={() => onStatusChange(campaign, "done", "Marked as done")}
      />
    </div>
  )
}
