import { cn } from "@/lib/utils"

/** BizHack mark: a radar-like glyph on the brand colour. */
export function LogoMark({ className }: { className?: string }) {
  return (
    <span aria-hidden className={cn("flex size-7 shrink-0 items-center justify-center rounded-lg bg-primary text-primary-foreground", className)}>
      <svg viewBox="0 0 24 24" className="size-4" fill="none" stroke="currentColor" strokeWidth={2.2} strokeLinecap="round">
        <circle cx="12" cy="12" r="2.2" fill="currentColor" stroke="none" />
        <path d="M12 4a8 8 0 0 1 8 8" />
        <path d="M12 8a4 4 0 0 1 4 4" />
        <path d="M4 12a8 8 0 0 0 8 8" opacity={0.55} />
      </svg>
    </span>
  )
}

export function Wordmark({ className }: { className?: string }) {
  return (
    <span className={cn("text-[15px] font-semibold tracking-tight", className)}>
      Biz<span className="text-brand">Hack</span>
    </span>
  )
}
