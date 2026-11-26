"use client"

import { io } from "next/cache"
import { use, useEffect, useState } from "react"

import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip"
import { formatDateTime, formatRelative } from "@/lib/format"
import { cn } from "@/lib/utils"

/** Re-render every minute so relative labels stay fresh. */
function useNow(intervalMs = 60_000): number {
  // io() keeps Date.now() out of prerendered output; it resolves immediately in the browser.
  use(io())
  const [now, setNow] = useState(() => Date.now())
  useEffect(() => {
    const id = setInterval(() => setNow(Date.now()), intervalMs)
    return () => clearInterval(id)
  }, [intervalMs])
  return now
}

/**
 * "2h ago" with the absolute date-time in a tooltip and a machine-readable <time>.
 * Set `tooltip={false}` inside dense tables where a title attribute is enough.
 */
export function RelativeTime({
  date,
  className,
  tooltip = true,
}: {
  date: string | number | Date | null | undefined
  className?: string
  tooltip?: boolean
}) {
  const now = useNow()
  if (date === null || date === undefined) return <span className={cn("text-muted-foreground", className)}>—</span>
  const d = date instanceof Date ? date : new Date(date)
  const absolute = formatDateTime(d)
  const label = (
    <time
      dateTime={d.toISOString()}
      title={tooltip ? undefined : absolute}
      suppressHydrationWarning
      className={cn("tabular-nums whitespace-nowrap", className)}
    >
      {formatRelative(d, now)}
    </time>
  )
  if (!tooltip) return label
  return (
    <Tooltip>
      <TooltipTrigger asChild>{label}</TooltipTrigger>
      <TooltipContent>{absolute}</TooltipContent>
    </Tooltip>
  )
}

