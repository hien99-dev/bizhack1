"use client"

import { useEffect } from "react"

import { ErrorState } from "@/components/app/error-state"
import { PageContainer } from "@/components/app/page-header"

/**
 * Shared body for route `error.tsx` boundaries:
 *   export default function Error(props: RouteErrorProps) { return <RouteError {...props} title="…" /> }
 */
export interface RouteErrorProps {
  error: unknown
  /** Re-fetches and re-renders the segment (Next 16). */
  retry?: () => void
  /** Clears the error state without re-fetching. */
  reset?: () => void
}

export function RouteError({
  error,
  retry,
  reset,
  title = "This page failed to load",
  description,
  contained = true,
}: RouteErrorProps & { title?: string; description?: string; /** false inside layouts that already render a PageContainer. */ contained?: boolean }) {
  useEffect(() => {
    console.error(error)
  }, [error])
  const err = error instanceof Error ? (error as Error & { digest?: string }) : null
  const body = (
    <ErrorState
      variant="page"
      title={title}
      description={description ?? "A temporary problem stopped this page from loading. Your data is safe — try again."}
      error={err}
      onRetry={retry ?? reset}
    />
  )
  return contained ? <PageContainer>{body}</PageContainer> : body
}
