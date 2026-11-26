import { CalendarDays, CircleAlert, ShieldCheck } from "lucide-react"

import { EVIDENCE_CHANNEL_META } from "@/components/app/brand-icons"
import { ExternalLink } from "@/components/app/external-link"
import { formatDate } from "@/lib/format"
import type { Evidence } from "@/lib/types"
import { cn } from "@/lib/utils"

/**
 * A verbatim evidence quote in the source language/script with the English translation beside
 * it (side by side from md up, stacked below), plus channel, event date, verification and link.
 */
export function EvidenceQuote({
  evidence,
  lang,
  compact = false,
  className,
}: {
  evidence: Pick<Evidence, "channel" | "url" | "quote_orig" | "quote_en" | "event_date" | "verified"> & { lang?: string | null }
  /** Fallback language tag when evidence.lang is null (e.g. countryLang(country, script)). */
  lang?: string
  /** compact = single column, smaller text (tables, popovers). */
  compact?: boolean
  className?: string
}) {
  const channel = EVIDENCE_CHANNEL_META[evidence.channel]
  const ChannelIcon = channel.icon
  const quoteLang = evidence.lang ?? lang
  return (
    <figure className={cn("flex flex-col gap-2 rounded-lg border bg-card p-3", className)}>
      <div className={cn("grid gap-3", !compact && evidence.quote_en && "md:grid-cols-2")}>
        <blockquote lang={quoteLang} className={cn("border-l-2 border-brand/50 pl-3 text-pretty", compact ? "text-sm" : "text-[15px] leading-6")}>
          “{evidence.quote_orig}”
        </blockquote>
        {evidence.quote_en && (
          <p lang="en" className={cn("pl-3 text-muted-foreground text-pretty", compact ? "text-xs" : "text-sm leading-6", !compact && "md:border-l md:pl-3")}>
            <span className="sr-only">English translation: </span>
            {evidence.quote_en}
          </p>
        )}
      </div>
      <figcaption className="flex flex-wrap items-center gap-x-3 gap-y-1 text-xs text-muted-foreground">
        <span className="inline-flex items-center gap-1">
          <ChannelIcon className="size-3.5" aria-hidden />
          {channel.label}
        </span>
        {evidence.event_date && (
          <span className="inline-flex items-center gap-1">
            <CalendarDays className="size-3.5" aria-hidden />
            <span className="sr-only">Event date:</span>
            {formatDate(evidence.event_date)}
          </span>
        )}
        {evidence.verified ? (
          <span className="inline-flex items-center gap-1 text-success-soft-foreground">
            <ShieldCheck className="size-3.5" aria-hidden />
            Verified quote
          </span>
        ) : (
          <span className="inline-flex items-center gap-1 text-warning-soft-foreground">
            <CircleAlert className="size-3.5" aria-hidden />
            Not verified
          </span>
        )}
        <ExternalLink href={evidence.url} className="ml-auto max-w-[28ch] text-xs" />
      </figcaption>
    </figure>
  )
}
