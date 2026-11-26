"use client"

import { CircleAlert, Clock } from "lucide-react"

import { RelativeTime } from "@/components/app/relative-time"
import { Spinner } from "@/components/ui/spinner"
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip"
import { commandStateLabel } from "@/lib/commands"
import type { PipelineCommand } from "@/lib/types"
import { cn } from "@/lib/utils"

/**
 * The campaign's latest pipeline command while it is queued / running, or when it failed (with the
 * worker's error). Done commands show nothing: their effect is visible in the status badge.
 */
export function CommandPill({ command }: { command: PipelineCommand | null }) {
  if (!command || command.status === "done") return null
  const failed = command.status === "failed"
  const label = commandStateLabel(command.kind, command.status)
  return (
    <Tooltip>
      <TooltipTrigger asChild>
        <span
          tabIndex={0}
          role="status"
          className={cn(
            "inline-flex h-6 items-center gap-1.5 rounded-full border px-2 text-xs font-medium outline-none focus-visible:ring-[3px] focus-visible:ring-ring/50",
            failed ? "border-danger/40 bg-danger-soft text-danger-soft-foreground" : "border-warning/40 bg-warning-soft text-warning-soft-foreground",
          )}
        >
          {failed ? <CircleAlert aria-hidden className="size-3.5" /> : command.status === "running" ? <Spinner aria-hidden className="size-3.5" /> : <Clock aria-hidden className="size-3.5" />}
          {label}
        </span>
      </TooltipTrigger>
      <TooltipContent className="max-w-xs">
        {failed ? (
          <span className="flex flex-col gap-0.5">
            <span>{command.error ?? "The worker reported an error."}</span>
            <span className="opacity-80">
              Failed <RelativeTime date={command.finished_at ?? command.created_at} tooltip={false} /> after {command.attempts} {command.attempts === 1 ? "attempt" : "attempts"}
            </span>
          </span>
        ) : (
          <span className="flex flex-col gap-0.5">
            <span>
              Queued <RelativeTime date={command.created_at} tooltip={false} /> by {command.created_by ?? "the console"}.
            </span>
            <span className="opacity-80">Runs when the pipeline worker (bizhack worker commands) picks it up.</span>
          </span>
        )}
      </TooltipContent>
    </Tooltip>
  )
}
