"use client"

import { CalendarDays, CircleAlert, MessageSquareQuote, Phone, ShieldCheck } from "lucide-react"

import { LinkedInIcon } from "@/components/app/brand-icons"
import { CopyButton } from "@/components/app/copy-button"
import { CountryBadge } from "@/components/app/country-badge"
import { Mono } from "@/components/app/mono"
import { StatusBadge } from "@/components/app/status-badge"
import { TierBadge } from "@/components/app/tier-badge"
import { TruncatedText } from "@/components/app/truncated-text"
import { hostOf, VerifyStatusLabel } from "@/components/leads/contact-meta"
import { langFor } from "@/components/leads/lang"
import type { LeadListItem } from "@/components/leads/query"
import { Badge } from "@/components/ui/badge"
import { HoverCard, HoverCardContent, HoverCardTrigger } from "@/components/ui/hover-card"
import { formatDate, formatPercent } from "@/lib/format"
import { personaLabel } from "@/lib/seed/personas"
import type { LeadRow } from "@/lib/types"
import { cn } from "@/lib/utils"

/** Cells of the leads table (also reused by the org detail page). */

export function LeadOrgCell({ row, onOpen }: { row: Pick<LeadRow, "org_name" | "org_name_latn" | "country" | "city">; onOpen?: () => void }) {
  const lang = langFor(row.country, row.org_name)
  const latn = row.org_name_latn && row.org_name_latn !== row.org_name ? row.org_name_latn : null
  const sub = [latn, row.city].filter(Boolean).join(" · ")
  return (
    <div className="flex min-w-0 flex-col gap-0.5">
      {onOpen ? (
        <button
          type="button"
          onClick={onOpen}
          className="min-w-0 rounded-sm text-left font-medium outline-none hover:underline focus-visible:ring-[3px] focus-visible:ring-ring/50"
        >
          <TruncatedText text={row.org_name} lang={lang} tooltip={false} />
        </button>
      ) : (
        <TruncatedText text={row.org_name} lang={lang} className="font-medium" tooltip={false} />
      )}
      <span className="flex min-w-0 items-center gap-1.5 text-xs text-muted-foreground">
        <CountryBadge code={row.country} tooltip={false} className="text-[11px] text-muted-foreground" />
        {sub && <TruncatedText text={sub} tooltip={false} lang={row.city && !latn ? lang : undefined} />}
      </span>
    </div>
  )
}

export function LeadPersonCell({ row }: { row: Pick<LeadRow, "person_name" | "person_role_raw" | "person_role" | "persona_key" | "country"> }) {
  if (!row.person_name) {
    return (
      <div className="flex min-w-0 flex-col gap-0.5">
        <span className="text-sm text-muted-foreground">Org-level contact</span>
        <span className="text-xs text-muted-foreground">No named decision-maker</span>
      </div>
    )
  }
  const lang = langFor(row.country, row.person_name)
  const roleLang = langFor(row.country, row.person_role_raw)
  return (
    <div className="flex min-w-0 flex-col gap-0.5">
      <TruncatedText text={row.person_name} lang={lang} className="font-medium" tooltip={false} />
      <span className="flex min-w-0 items-center gap-1.5 text-xs text-muted-foreground">
        {row.person_role_raw && (
          <span lang={roleLang} className="min-w-0 truncate" title={row.person_role ?? undefined}>
            {row.person_role_raw}
          </span>
        )}
        {row.persona_key && (
          <Badge variant="outline" className="h-4 max-w-28 shrink-0 truncate rounded-sm px-1 text-[10px] font-medium text-muted-foreground">
            {personaLabel(row.persona_key)}
          </Badge>
        )}
      </span>
    </div>
  )
}

export function LeadContactCell({ row }: { row: Pick<LeadListItem, "tier" | "contact_channel" | "contact_value" | "contact_verify_status" | "phone"> }) {
  const isEmail = row.contact_channel === "email"
  const isPhone = row.contact_channel === "phone"
  const primary = row.contact_value
  const phone = isPhone ? null : row.phone
  return (
    <div className="flex min-w-0 flex-col gap-0.5">
      <span className="flex min-w-0 items-center gap-1.5">
        <TierBadge tier={row.tier} size="sm" />
        {primary ? (
          <>
            {isPhone && <Phone aria-hidden className="size-3.5 shrink-0 text-muted-foreground" />}
            {row.contact_channel === "linkedin" ? (
              <span className="truncate text-sm text-muted-foreground">LinkedIn only</span>
            ) : (
              <Mono truncate title={primary}>
                {primary}
              </Mono>
            )}
            {(isEmail || isPhone) && <CopyButton value={primary} label={isEmail ? "Copy email" : "Copy phone number"} className="-my-1 shrink-0" />}
          </>
        ) : (
          <span className="text-sm text-muted-foreground">No direct contact</span>
        )}
      </span>
      <span className="flex min-w-0 items-center gap-2 text-xs text-muted-foreground">
        {isEmail && row.contact_verify_status && <VerifyStatusLabel status={row.contact_verify_status} compact tooltip={false} />}
        {phone && (
          <span className="inline-flex min-w-0 items-center gap-1">
            <Phone aria-hidden className="size-3 shrink-0" />
            <span className="sr-only">Phone:</span>
            <Mono truncate className="text-xs">
              {phone}
            </Mono>
          </span>
        )}
      </span>
    </div>
  )
}

export function LeadLinkedInCell({ url, name }: { url: string | null; name: string | null }) {
  if (!url) {
    return (
      <span className="text-muted-foreground">
        <span aria-hidden>—</span>
        <span className="sr-only">No LinkedIn profile</span>
      </span>
    )
  }
  return (
    <a
      href={url}
      target="_blank"
      rel="noopener noreferrer nofollow"
      className="inline-flex size-7 items-center justify-center rounded-md text-muted-foreground outline-none hover:bg-accent hover:text-foreground focus-visible:ring-[3px] focus-visible:ring-ring/50"
      title="Open LinkedIn profile"
    >
      <LinkedInIcon />
      <span className="sr-only">LinkedIn profile{name ? ` of ${name}` : ""} (opens in a new tab)</span>
    </a>
  )
}

/** Evidence count badge with a hover card showing the top quote (original + English). */
export function LeadEvidenceCell({ row, onOpen }: { row: LeadListItem; onOpen?: () => void }) {
  const count = row.evidence_count ?? (row.evidence_quote ? 1 : 0)
  if (!row.evidence_quote || count === 0) {
    return (
      <span className="text-xs text-muted-foreground">
        <span aria-hidden>—</span>
        <span className="sr-only">No evidence</span>
      </span>
    )
  }
  const lang = langFor(row.country, row.evidence_quote)
  const domain = hostOf(row.evidence_url)
  return (
    <HoverCard openDelay={250} closeDelay={100}>
      <HoverCardTrigger asChild>
        <button
          type="button"
          onClick={onOpen}
          className={cn(
            "inline-flex h-6 items-center gap-1 rounded-md border bg-background px-1.5 text-xs font-medium tabular-nums outline-none",
            "hover:bg-accent focus-visible:ring-[3px] focus-visible:ring-ring/50",
          )}
          aria-label={`${count} evidence ${count === 1 ? "quote" : "quotes"}${row.evidence_verified ? ", top quote verified" : ""}. Open lead details`}
        >
          <MessageSquareQuote aria-hidden className="size-3.5 text-muted-foreground" />
          {count}
          {row.evidence_verified && <ShieldCheck aria-hidden className="size-3.5 text-success" />}
        </button>
      </HoverCardTrigger>
      <HoverCardContent align="start" className="w-[26rem] p-0">
        <div className="flex items-center justify-between gap-2 border-b px-4 py-2.5">
          <span className="text-xs font-medium">Top evidence</span>
          {row.verdict && (
            <span className="flex items-center gap-2 text-xs text-muted-foreground">
              <StatusBadge kind="verdict" status={row.verdict} size="sm" />
              {row.confidence !== null && <span className="tabular-nums">{formatPercent(row.confidence)} confidence</span>}
            </span>
          )}
        </div>
        <div className="flex flex-col gap-2 px-4 py-3">
          <blockquote lang={lang} className="border-l-2 border-brand/50 pl-3 text-sm text-pretty">
            “{row.evidence_quote}”
          </blockquote>
          {row.evidence_quote_en && (
            <p lang="en" className="pl-3.5 text-xs text-pretty text-muted-foreground">
              <span className="sr-only">English translation: </span>
              {row.evidence_quote_en}
            </p>
          )}
        </div>
        <div className="flex flex-wrap items-center gap-x-3 gap-y-1 border-t px-4 py-2 text-xs text-muted-foreground">
          {domain && <Mono className="text-xs">{domain}</Mono>}
          {row.evidence_date && (
            <span className="inline-flex items-center gap-1">
              <CalendarDays aria-hidden className="size-3.5" />
              {formatDate(row.evidence_date)}
            </span>
          )}
          {row.evidence_verified ? (
            <span className="inline-flex items-center gap-1 text-success-soft-foreground">
              <ShieldCheck aria-hidden className="size-3.5" />
              Verified quote
            </span>
          ) : (
            <span className="inline-flex items-center gap-1 text-warning-soft-foreground">
              <CircleAlert aria-hidden className="size-3.5" />
              Not verified
            </span>
          )}
          {count > 1 && <span className="ml-auto">+{count - 1} more in details</span>}
        </div>
      </HoverCardContent>
    </HoverCard>
  )
}
