"use client"

import "./globals.css"

/** Last-resort boundary for errors in the root layout. Renders its own document. */
export default function GlobalError({ error, retry }: { error: unknown; retry?: () => void }) {
  const digest = error instanceof Error ? (error as Error & { digest?: string }).digest : undefined
  return (
    <html lang="en">
      <body className="flex min-h-svh items-center justify-center bg-background p-6 font-sans text-foreground antialiased">
        <title>Something went wrong · BizHack</title>
        <div role="alert" className="flex max-w-md flex-col items-center gap-3 text-center">
          <h1 className="text-page-title">Something went wrong</h1>
          <p className="text-sm text-muted-foreground">BizHack hit an unexpected error. Reload to try again.</p>
          {digest && <p className="text-mono-sm text-muted-foreground">Reference: {digest}</p>}
          <button
            type="button"
            onClick={() => (retry ? retry() : window.location.reload())}
            className="mt-2 h-9 rounded-md bg-primary px-4 text-sm font-medium text-primary-foreground outline-none focus-visible:ring-[3px] focus-visible:ring-ring/50"
          >
            Try again
          </button>
        </div>
      </body>
    </html>
  )
}
