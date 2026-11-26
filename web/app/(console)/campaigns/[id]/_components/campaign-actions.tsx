"use client"

import {
  CheckCheck,
  CircleCheck,
  Copy,
  Download,
  Ellipsis,
  FileCode2,
  Hash,
  Layers,
  Pause,
  Play,
  SlidersHorizontal,
  Undo2,
  Wallet,
} from "lucide-react"
import Link from "next/link"
import { useEffect, useState } from "react"
import { toast } from "sonner"

import { ConfirmDialog } from "@/components/app/confirm-dialog"
import { KeyboardShortcut } from "@/components/app/keyboard-shortcut"
import { Button } from "@/components/ui/button"
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuSeparator,
  DropdownMenuShortcut,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu"
import { Spinner } from "@/components/ui/spinner"
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip"
import { formatUsd, pluralize } from "@/lib/format"
import { commandStateLabel } from "@/lib/commands"
import type { CampaignStatus, CommandKind, CommandStatus } from "@/lib/types"

import { useCampaignStatus } from "./campaign-status"
import { LimitsDialog } from "./limits-dialog"
import { ReleaseDialog } from "./release-dialog"

export interface CampaignActionsProps {
  id: string
  name: string
  budgetUsd: number
  spendUsd: number
  leadTarget: number
  maxCplUsd: number | null
  leadsTotal: number
  candidates: number
  /** Latest pipeline command while it is still pending / running (Postgres mode). */
  queued?: { kind: CommandKind; status: CommandStatus } | null
}

const RELEASABLE: CampaignStatus[] = ["approved", "running", "paused"]
const CAN_FINISH: CampaignStatus[] = ["running", "paused", "budget_blocked", "exhausted"]

function isTypingTarget(t: EventTarget | null): boolean {
  const el = t as HTMLElement | null
  return Boolean(el?.closest("input, textarea, select, [contenteditable=''], [contenteditable='true'], [role=dialog], [role=menu]"))
}

/** Header actions: primary status action, Duplicate, Export CSV and a ⋯ menu. */
export function CampaignActions({ id, name, budgetUsd, spendUsd, leadTarget, maxCplUsd, leadsTotal, candidates, queued = null }: CampaignActionsProps) {
  const { status, pending: changing, changeStatus } = useCampaignStatus()
  // A queued status command blocks the primary action until the worker has applied it.
  const statusQueued = queued !== null && queued.kind !== "campaign.release" && queued.kind !== "org.rerun_stage" && queued.kind !== "campaign.compile"
  const pending = changing || statusQueued
  const [limitsOpen, setLimitsOpen] = useState(false)
  const [releaseOpen, setReleaseOpen] = useState(false)
  const [doneOpen, setDoneOpen] = useState(false)
  const [startOpen, setStartOpen] = useState(false)
  const exportHref = `/campaigns/${id}/leads/export`

  const pause = () =>
    changeStatus("paused", { success: "Campaign paused", description: "In-flight orgs finish; no new waves are released.", undo: { label: "Resume", status: "running" } })
  const resume = () => changeStatus("running", { success: "Campaign resumed", description: "The pipeline picks up where it stopped." })

  // Page shortcuts: P pauses / resumes, E exports leads.
  useEffect(() => {
    function onKey(e: KeyboardEvent) {
      if (e.metaKey || e.ctrlKey || e.altKey || e.repeat || isTypingTarget(e.target)) return
      const key = e.key.toLowerCase()
      if (key === "p" && !pending) {
        if (status === "running") void pause()
        else if (status === "paused") void resume()
        else return
        e.preventDefault()
      } else if (key === "e" && leadsTotal > 0) {
        e.preventDefault()
        const a = document.createElement("a")
        a.href = exportHref
        a.download = ""
        a.click()
        toast.success("Exporting leads", { description: "Your CSV download starts in a moment." })
      }
    }
    window.addEventListener("keydown", onKey)
    return () => window.removeEventListener("keydown", onKey)
  })

  const canResumeBlocked = status === "budget_blocked" && budgetUsd > spendUsd

  let primary: React.ReactNode = null
  if (statusQueued && queued) {
    primary = (
      <Button disabled aria-live="polite">
        <Spinner />
        {commandStateLabel(queued.kind, queued.status)}
      </Button>
    )
  } else if (status === "draft") {
    primary = (
      <Button
        onClick={() => void changeStatus("approved", { success: "Spec approved", description: "The universe is attached; start the run when you're ready." })}
        disabled={pending}
      >
        {pending ? <Spinner /> : <CircleCheck aria-hidden />}
        Approve spec
      </Button>
    )
  } else if (status === "approved") {
    primary = (
      <Button onClick={() => setStartOpen(true)} disabled={pending}>
        {pending ? <Spinner /> : <Play aria-hidden />}
        Start run
      </Button>
    )
  } else if (status === "running" || status === "paused") {
    const running = status === "running"
    primary = (
      <Tooltip>
        <TooltipTrigger asChild>
          <Button variant={running ? "outline" : "default"} onClick={() => void (running ? pause() : resume())} disabled={pending}>
            {pending ? <Spinner /> : running ? <Pause aria-hidden /> : <Play aria-hidden />}
            {running ? "Pause" : "Resume"}
          </Button>
        </TooltipTrigger>
        <TooltipContent className="flex items-center gap-2">
          {running ? "Pause the run" : "Resume the run"} <KeyboardShortcut keys="p" />
        </TooltipContent>
      </Tooltip>
    )
  } else if (status === "budget_blocked") {
    primary = canResumeBlocked ? (
      <Button onClick={() => void resume()} disabled={pending}>
        {pending ? <Spinner /> : <Play aria-hidden />}
        Resume
      </Button>
    ) : (
      <Button onClick={() => setLimitsOpen(true)}>
        <Wallet aria-hidden />
        Raise budget
      </Button>
    )
  }

  return (
    <>
      <Button variant="outline" asChild>
        <Link href={`/campaigns/new?from=${id}`} aria-label={`Duplicate ${name}`}>
          <Copy aria-hidden />
          <span className="max-sm:sr-only">Duplicate</span>
        </Link>
      </Button>
      <Tooltip>
        <TooltipTrigger asChild>
          {leadsTotal > 0 ? (
            <Button variant="outline" asChild>
              <a href={exportHref} download aria-label={`Export ${pluralize(leadsTotal, "lead")} as CSV`}>
                <Download aria-hidden />
                <span className="max-sm:sr-only">Export CSV</span>
              </a>
            </Button>
          ) : (
            <span tabIndex={0} className="inline-flex rounded-md outline-none focus-visible:ring-[3px] focus-visible:ring-ring/50">
              <Button variant="outline" disabled aria-label="Export leads as CSV">
                <Download aria-hidden />
                <span className="max-sm:sr-only">Export CSV</span>
              </Button>
            </span>
          )}
        </TooltipTrigger>
        <TooltipContent className="flex items-center gap-2">
          {leadsTotal > 0 ? (
            <>
              Download {pluralize(leadsTotal, "lead")} (UTF-8 CSV) <KeyboardShortcut keys="e" />
            </>
          ) : (
            "No leads to export yet"
          )}
        </TooltipContent>
      </Tooltip>
      <DropdownMenu>
        <Tooltip>
          <TooltipTrigger asChild>
            <DropdownMenuTrigger asChild>
              <Button variant="outline" size="icon" aria-label="More campaign actions">
                <Ellipsis aria-hidden />
              </Button>
            </DropdownMenuTrigger>
          </TooltipTrigger>
          <TooltipContent>More actions</TooltipContent>
        </Tooltip>
        <DropdownMenuContent align="end" className="w-60">
          <DropdownMenuLabel className="text-xs font-normal text-muted-foreground">Campaign</DropdownMenuLabel>
          {RELEASABLE.includes(status) && (
            <DropdownMenuItem onSelect={() => setReleaseOpen(true)} disabled={candidates === 0}>
              <Layers aria-hidden />
              Release orgs…
              <DropdownMenuShortcut>{candidates}</DropdownMenuShortcut>
            </DropdownMenuItem>
          )}
          {status !== "done" && (
            <DropdownMenuItem onSelect={() => setLimitsOpen(true)}>
              <SlidersHorizontal aria-hidden />
              Budget and target…
            </DropdownMenuItem>
          )}
          <DropdownMenuItem asChild>
            <Link href={`/campaigns/${id}/spec`}>
              <FileCode2 aria-hidden />
              View compiled spec
            </Link>
          </DropdownMenuItem>
          <DropdownMenuItem
            onSelect={() => {
              void navigator.clipboard.writeText(id).then(
                () => toast.success("Campaign ID copied"),
                () => toast.error("Couldn't copy — your browser blocked clipboard access"),
              )
            }}
          >
            <Hash aria-hidden />
            Copy campaign ID
          </DropdownMenuItem>
          {(status === "approved" || CAN_FINISH.includes(status)) && <DropdownMenuSeparator />}
          {status === "approved" && (
            <DropdownMenuItem onSelect={() => void changeStatus("draft", { success: "Back to draft", description: "Edit and re-approve the spec before starting." })}>
              <Undo2 aria-hidden />
              Revert to draft
            </DropdownMenuItem>
          )}
          {CAN_FINISH.includes(status) && (
            <DropdownMenuItem variant="destructive" onSelect={() => setDoneOpen(true)}>
              <CheckCheck aria-hidden />
              Mark as done…
            </DropdownMenuItem>
          )}
        </DropdownMenuContent>
      </DropdownMenu>
      {primary}

      <ConfirmDialog
        open={startOpen}
        onOpenChange={setStartOpen}
        title="Start this campaign?"
        description={`BizHack releases the first wave of up to 20 orgs and starts spending against the ${formatUsd(budgetUsd)} budget. You can pause at any time.`}
        confirmLabel="Start run"
        onConfirm={() => changeStatus("running", { success: "Campaign started", description: "The first wave is being crawled." })}
      />
      <ConfirmDialog
        open={doneOpen}
        onOpenChange={setDoneOpen}
        destructive
        title="Mark this campaign as done?"
        description="No more orgs are released and in-flight work is dropped. A done campaign can't be restarted — duplicate it to run again. Leads stay available."
        confirmLabel="Mark as done"
        onConfirm={() => changeStatus("done", { success: "Campaign marked done" })}
      />
      <LimitsDialog
        open={limitsOpen}
        onOpenChange={setLimitsOpen}
        campaignId={id}
        spendUsd={spendUsd}
        defaults={{ budget_usd: budgetUsd, lead_target: leadTarget, max_cpl_usd: maxCplUsd }}
        onSaved={(v) => {
          if (status === "budget_blocked" && v.budget_usd > spendUsd) {
            toast("Budget is above spend", { description: "You can resume the run now.", action: { label: "Resume", onClick: () => void resume() } })
          }
        }}
      />
      {RELEASABLE.includes(status) && <ReleaseDialog open={releaseOpen} onOpenChange={setReleaseOpen} campaignId={id} candidates={candidates} />}
    </>
  )
}
