"use client"

import { ArrowDown, ArrowUp } from "lucide-react"

import { KeyboardShortcut } from "@/components/app/keyboard-shortcut"
import { Button } from "@/components/ui/button"
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip"
import { cn } from "@/lib/utils"

/**
 * Position number plus accessible up/down buttons for a ranked fallback chain. Rows also accept
 * Alt+↑ / Alt+↓ (see useRankKeys) so keyboard users can reorder without hunting for buttons.
 */
export function RankControls({
  index,
  count,
  name,
  onMove,
  disabled,
}: {
  index: number
  count: number
  /** Item name for the aria-labels ("Move Reoon up"). */
  name: string
  onMove: (delta: -1 | 1) => void
  disabled?: boolean
}) {
  return (
    <div className="flex items-center gap-1.5">
      <span
        className={cn(
          "inline-flex size-6 shrink-0 items-center justify-center rounded-md text-xs font-semibold tabular-nums",
          index === 0 ? "bg-brand-soft text-brand-soft-foreground" : "bg-muted text-muted-foreground",
        )}
        aria-label={index === 0 ? "Primary" : `Fallback ${index}`}
      >
        {index + 1}
      </span>
      <div className="flex items-center">
        <MoveButton direction="up" disabled={disabled || index === 0} name={name} onClick={() => onMove(-1)} />
        <MoveButton direction="down" disabled={disabled || index === count - 1} name={name} onClick={() => onMove(1)} />
      </div>
    </div>
  )
}

function MoveButton({ direction, disabled, name, onClick }: { direction: "up" | "down"; disabled?: boolean; name: string; onClick: () => void }) {
  const Icon = direction === "up" ? ArrowUp : ArrowDown
  return (
    <Tooltip>
      <TooltipTrigger asChild>
        <Button
          type="button"
          variant="ghost"
          size="icon-xs"
          className="text-muted-foreground hover:text-foreground aria-disabled:cursor-default aria-disabled:opacity-30 aria-disabled:hover:bg-transparent"
          // aria-disabled (not disabled) keeps focus on the button after the row moves to an end.
          aria-disabled={disabled || undefined}
          onClick={() => {
            if (!disabled) onClick()
          }}
          aria-label={`Move ${name} ${direction}`}
          aria-keyshortcuts={direction === "up" ? "Alt+ArrowUp" : "Alt+ArrowDown"}
        >
          <Icon aria-hidden className="size-3.5" />
        </Button>
      </TooltipTrigger>
      <TooltipContent className="flex items-center gap-2">
        Move {direction}
        <KeyboardShortcut keys={direction === "up" ? "alt+↑" : "alt+↓"} />
      </TooltipContent>
    </Tooltip>
  )
}

/** onKeyDown for a reorderable row: Alt+↑ / Alt+↓ move it. */
export function rankKeyHandler(onMove: (delta: -1 | 1) => void) {
  return (e: React.KeyboardEvent) => {
    if (!e.altKey || e.metaKey || e.ctrlKey) return
    if (e.key === "ArrowUp") {
      e.preventDefault()
      onMove(-1)
    } else if (e.key === "ArrowDown") {
      e.preventDefault()
      onMove(1)
    }
  }
}
