"use client"

import { RefreshCw } from "lucide-react"
import { io } from "next/cache"
import { useRouter } from "next/navigation"
import { use, useCallback, useEffect, useRef, useState, useTransition } from "react"

import { Button } from "@/components/ui/button"
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip"
import { cn } from "@/lib/utils"

function ago(ms: number): string {
  const s = Math.max(0, Math.round(ms / 1000))
  if (s < 5) return "just now"
  if (s < 60) return `${s}s ago`
  const m = Math.floor(s / 60)
  return m < 60 ? `${m}m ago` : `${Math.floor(m / 60)}h ago`
}

/**
 * Re-renders the current route's Server Components on an interval while `active` and the tab is
 * visible (router.refresh: no full reload, client state is kept), and shows "Updated Xs ago" with a
 * manual refresh button. `fast` polls every few seconds (a pipeline command is queued).
 */
export function LiveRefresh({
  active,
  fast = false,
  intervalMs = 10_000,
  fastIntervalMs = 3_000,
  className,
}: {
  active: boolean
  fast?: boolean
  intervalMs?: number
  fastIntervalMs?: number
  className?: string
}) {
  // io() keeps Date.now() out of prerendered output; it resolves immediately in the browser.
  use(io())
  const router = useRouter()
  const [pending, startTransition] = useTransition()
  const [updatedAt, setUpdatedAt] = useState(() => Date.now())
  const [now, setNow] = useState(() => Date.now())
  const updatedRef = useRef(updatedAt)
  const every = fast ? fastIntervalMs : intervalMs

  const refresh = useCallback(() => {
    const t = Date.now()
    updatedRef.current = t
    setUpdatedAt(t)
    startTransition(() => router.refresh())
  }, [router])

  useEffect(() => {
    if (!active) return
    const tick = setInterval(() => {
      const t = Date.now()
      setNow(t)
      if (document.visibilityState === "visible" && t - updatedRef.current >= every) refresh()
    }, 1000)
    const onVisible = () => {
      if (document.visibilityState === "visible" && Date.now() - updatedRef.current >= every) refresh()
    }
    document.addEventListener("visibilitychange", onVisible)
    return () => {
      clearInterval(tick)
      document.removeEventListener("visibilitychange", onVisible)
    }
  }, [active, every, refresh])

  if (!active) return null
  return (
    <span className={cn("inline-flex items-center gap-1 text-xs text-muted-foreground", className)}>
      <span className="tabular-nums" suppressHydrationWarning>
        {pending ? "Updating…" : `Updated ${ago(now - updatedAt)}`}
      </span>
      <Tooltip>
        <TooltipTrigger asChild>
          <Button type="button" variant="ghost" size="icon" className="size-6" onClick={refresh} disabled={pending} aria-label="Refresh now">
            <RefreshCw aria-hidden className={cn("size-3.5", pending && "motion-safe:animate-spin")} />
          </Button>
        </TooltipTrigger>
        <TooltipContent>Refreshes every {Math.round(every / 1000)}s while this tab is visible</TooltipContent>
      </Tooltip>
    </span>
  )
}
