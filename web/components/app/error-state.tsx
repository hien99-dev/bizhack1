"use client"

import { RefreshCw, TriangleAlert } from "lucide-react"
import { useTransition } from "react"

import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert"
import { Button } from "@/components/ui/button"
import { cn } from "@/lib/utils"

export interface ErrorStateProps {
  title?: string
  description?: React.ReactNode
  /** Shows error.digest as a reference for support. Never shows raw server messages. */
  error?: (Error & { digest?: string }) | null
  /** Retry handler (error boundaries pass `reset`). May return a promise. */
  onRetry?: () => void | Promise<void>
  retryLabel?: string
  /** inline = compact alert inside a card/section · page = centred block for route errors. */
  variant?: "inline" | "page"
  className?: string
}

export function ErrorState({
  title = "Something went wrong",
  description = "We couldn't load this. Check your connection and try again.",
  error,
  onRetry,
  retryLabel = "Try again",
  variant = "inline",
  className,
}: ErrorStateProps) {
  const [pending, startTransition] = useTransition()
  const retry = onRetry ? () => startTransition(async () => void (await onRetry())) : undefined
  const retryButton = retry && (
    <Button variant="outline" size="sm" onClick={retry} disabled={pending}>
      <RefreshCw aria-hidden className={cn(pending && "motion-safe:animate-spin")} />
      {retryLabel}
    </Button>
  )

  if (variant === "page") {
    return (
      <div role="alert" className={cn("flex min-h-72 flex-col items-center justify-center gap-4 rounded-xl border border-dashed p-8 text-center", className)}>
        <div className="flex size-10 items-center justify-center rounded-lg bg-danger-soft text-danger-soft-foreground">
          <TriangleAlert aria-hidden className="size-5" />
        </div>
        <div className="flex max-w-md flex-col gap-1">
          <h2 className="text-base font-semibold">{title}</h2>
          <p className="text-sm text-muted-foreground">{description}</p>
          {error?.digest && <p className="text-mono-sm mt-1 text-muted-foreground">Reference: {error.digest}</p>}
        </div>
        {retryButton}
      </div>
    )
  }

  return (
    <Alert variant="destructive" className={cn("items-start", className)}>
      <TriangleAlert aria-hidden />
      <AlertTitle>{title}</AlertTitle>
      <AlertDescription>
        <p>{description}</p>
        {error?.digest && <p className="text-mono-sm">Reference: {error.digest}</p>}
        {retryButton && <div className="mt-2">{retryButton}</div>}
      </AlertDescription>
    </Alert>
  )
}
