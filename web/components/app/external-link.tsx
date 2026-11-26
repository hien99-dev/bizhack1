import { ArrowUpRight } from "lucide-react"

import { cn } from "@/lib/utils"

/** Link to an external site: new tab, no referrer/opener, visible arrow + sr-only hint. */
export function ExternalLink({
  href,
  children,
  className,
  showIcon = true,
}: {
  href: string
  children?: React.ReactNode
  className?: string
  showIcon?: boolean
}) {
  let label: React.ReactNode = children
  if (!label) {
    try {
      const u = new URL(href)
      label = `${u.hostname.replace(/^www\./, "")}${u.pathname === "/" ? "" : u.pathname}`
    } catch {
      label = href
    }
  }
  return (
    <a
      href={href}
      target="_blank"
      rel="noopener noreferrer nofollow"
      className={cn(
        "inline-flex min-w-0 items-center gap-0.5 rounded-sm text-brand underline-offset-4 outline-none hover:underline focus-visible:ring-[3px] focus-visible:ring-ring/50",
        className,
      )}
    >
      <span className="truncate">{label}</span>
      {showIcon && <ArrowUpRight aria-hidden className="size-3.5 shrink-0" />}
      <span className="sr-only">(opens in a new tab)</span>
    </a>
  )
}
