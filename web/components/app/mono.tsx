import { cn } from "@/lib/utils"

/** Monospace text for emails, domains, IDs and codes. Truncates when `truncate` is set. */
export function Mono({
  children,
  className,
  truncate,
  title,
}: {
  children: React.ReactNode
  className?: string
  truncate?: boolean
  title?: string
}) {
  return (
    <span className={cn("text-mono-sm", truncate && "block min-w-0 truncate", className)} title={title}>
      {children}
    </span>
  )
}
