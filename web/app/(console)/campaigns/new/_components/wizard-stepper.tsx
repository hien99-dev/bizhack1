"use client"

import { Check } from "lucide-react"

import { cn } from "@/lib/utils"

import { STEPS } from "./wizard-model"

/**
 * Horizontal stepper. Completed and current steps (and any step up to the first incomplete one)
 * are clickable; later steps are disabled until the earlier ones are valid.
 */
export function WizardStepper({
  current,
  reachable,
  complete,
  onSelect,
}: {
  current: number
  /** Highest index the user may jump to. */
  reachable: number
  /** Per-step validity. */
  complete: boolean[]
  onSelect: (index: number) => void
}) {
  const pct = (current / (STEPS.length - 1)) * 100
  return (
    <nav aria-label="Campaign setup steps" className="flex flex-col gap-3">
      <ol className="flex items-center gap-1.5">
        {STEPS.map((s, i) => {
          const isCurrent = i === current
          const isDone = complete[i] && i < current
          const enabled = i <= reachable && !isCurrent
          return (
            <li key={s.slug} className={cn("flex min-w-0 items-center gap-1.5", i < STEPS.length - 1 && "flex-1")}>
              <button
                type="button"
                onClick={() => !isCurrent && onSelect(i)}
                disabled={!enabled && !isCurrent}
                aria-current={isCurrent ? "step" : undefined}
                aria-label={`Step ${i + 1}: ${s.title}${isDone ? " (complete)" : isCurrent ? " (current)" : ""}`}
                className={cn(
                  "group/step flex min-w-0 shrink-0 items-center gap-2 rounded-md py-1 pr-1.5 pl-0.5 text-left outline-none focus-visible:ring-[3px] focus-visible:ring-ring/50",
                  enabled && "hover:bg-accent/60",
                  !enabled && !isCurrent && "cursor-not-allowed",
                )}
              >
                <span
                  aria-hidden
                  className={cn(
                    "flex size-6 shrink-0 items-center justify-center rounded-full border text-xs font-semibold tabular-nums transition-colors",
                    isCurrent && "border-primary bg-primary text-primary-foreground",
                    isDone && "border-primary/40 bg-brand-soft text-brand-soft-foreground",
                    !isCurrent && !isDone && "bg-background text-muted-foreground",
                  )}
                >
                  {isDone ? <Check className="size-3.5" /> : i + 1}
                </span>
                <span
                  className={cn(
                    "hidden truncate text-sm @3xl:inline",
                    isCurrent ? "font-medium text-foreground" : isDone ? "text-foreground/80" : "text-muted-foreground",
                    isCurrent && "inline",
                  )}
                >
                  {s.short}
                </span>
              </button>
              {i < STEPS.length - 1 && (
                <span aria-hidden className={cn("h-px min-w-3 flex-1 rounded-full", i < current ? "bg-primary/50" : "bg-border")} />
              )}
            </li>
          )
        })}
      </ol>
      <div aria-hidden className="h-0.5 w-full overflow-hidden rounded-full bg-muted @3xl:hidden">
        <div className="h-full rounded-full bg-primary transition-[width] duration-300 motion-reduce:transition-none" style={{ width: `${pct}%` }} />
      </div>
    </nav>
  )
}
