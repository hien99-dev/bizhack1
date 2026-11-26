"use client"

import { ChevronDown, Download, ListTodo, Phone, Search, ShieldCheck, ShieldX, X } from "lucide-react"

import { LinkedInIcon } from "@/components/app/brand-icons"
import { KeyboardShortcut } from "@/components/app/keyboard-shortcut"
import type { QueueableKind } from "@/components/leads/manual-queue"
import { Button } from "@/components/ui/button"
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu"
import { Separator } from "@/components/ui/separator"
import { Spinner } from "@/components/ui/spinner"
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip"
import { formatNumber, pluralize } from "@/lib/format"

export const QUEUE_KINDS: { kind: QueueableKind; label: string; description: string; icon: React.ComponentType<{ className?: string; "aria-hidden"?: boolean }> }[] = [
  { kind: "call", label: "Call", description: "Phone the org (needs a phone number)", icon: Phone },
  { kind: "linkedin", label: "LinkedIn message", description: "Message the person (needs a profile)", icon: LinkedInIcon },
  { kind: "research", label: "Research", description: "Find a better contact by hand", icon: Search },
]

/** Floating bar shown while rows are selected. */
export function BulkActionsBar({
  count,
  total,
  allMatchingSelected,
  onSelectAllMatching,
  selectingAll,
  busy,
  onQaPass,
  onQaReject,
  onExport,
  exporting,
  onQueue,
  onClear,
}: {
  count: number
  /** Leads matching the filters (for "Select all N"). */
  total: number
  allMatchingSelected: boolean
  onSelectAllMatching?: () => void
  selectingAll?: boolean
  busy?: boolean
  onQaPass: () => void
  onQaReject: () => void
  onExport: () => void
  exporting?: boolean
  onQueue: (kind: QueueableKind) => void
  onClear: () => void
}) {
  if (count === 0) return null
  return (
    <div className="pointer-events-none fixed inset-x-0 bottom-5 z-40 flex justify-center px-4">
      <div
        role="toolbar"
        aria-label="Bulk actions for selected leads"
        className="pointer-events-auto flex max-w-full items-center gap-1 overflow-x-auto rounded-xl border bg-popover p-1.5 text-popover-foreground shadow-lg animate-in fade-in-0 slide-in-from-bottom-2"
      >
        <span className="px-2 text-sm font-medium whitespace-nowrap tabular-nums" aria-live="polite">
          {pluralize(count, "lead")} selected
        </span>
        {onSelectAllMatching && !allMatchingSelected && total > count && (
          <Button variant="link" size="sm" className="h-8 px-1.5 whitespace-nowrap" onClick={onSelectAllMatching} disabled={selectingAll}>
            {selectingAll && <Spinner />}
            Select all {formatNumber(total)}
          </Button>
        )}
        <Separator orientation="vertical" className="mx-1 data-[orientation=vertical]:h-5" />
        <Button variant="ghost" size="sm" onClick={onQaPass} disabled={busy}>
          <ShieldCheck aria-hidden className="text-success" />
          QA passed
        </Button>
        <Button variant="ghost" size="sm" onClick={onQaReject} disabled={busy}>
          <ShieldX aria-hidden className="text-danger" />
          Reject…
        </Button>
        <Button variant="ghost" size="sm" onClick={onExport} disabled={exporting}>
          {exporting ? <Spinner /> : <Download aria-hidden />}
          Export
        </Button>
        <DropdownMenu>
          <DropdownMenuTrigger asChild>
            <Button variant="ghost" size="sm" disabled={busy}>
              <ListTodo aria-hidden />
              <span className="whitespace-nowrap">Add to manual queue</span>
              <ChevronDown aria-hidden className="opacity-60" />
            </Button>
          </DropdownMenuTrigger>
          <DropdownMenuContent align="end" side="top" className="w-64">
            <DropdownMenuLabel className="text-xs text-muted-foreground">Create a task for a human</DropdownMenuLabel>
            <DropdownMenuSeparator />
            {QUEUE_KINDS.map((k) => (
              <DropdownMenuItem key={k.kind} onSelect={() => onQueue(k.kind)} className="items-start">
                <k.icon aria-hidden className="mt-0.5 size-4" />
                <span className="flex flex-col">
                  <span>{k.label}</span>
                  <span className="text-xs text-muted-foreground">{k.description}</span>
                </span>
              </DropdownMenuItem>
            ))}
          </DropdownMenuContent>
        </DropdownMenu>
        <Separator orientation="vertical" className="mx-1 data-[orientation=vertical]:h-5" />
        <Tooltip>
          <TooltipTrigger asChild>
            <Button variant="ghost" size="icon-sm" onClick={onClear} aria-label="Clear selection" aria-keyshortcuts="Escape">
              <X aria-hidden />
            </Button>
          </TooltipTrigger>
          <TooltipContent className="flex items-center gap-2">
            Clear selection <KeyboardShortcut keys="esc" />
          </TooltipContent>
        </Tooltip>
      </div>
    </div>
  )
}
