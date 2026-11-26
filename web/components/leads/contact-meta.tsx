import { Clock, MailCheck, MailQuestion, MailWarning, MailX, type LucideIcon } from "lucide-react"

import { TONE_ICON_CLASS } from "@/components/app/status-badge"
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip"
import type { StatusTone } from "@/lib/status"
import type { ContactProvenance, EmailClass, PersonSourceType, VerifyStatus } from "@/lib/types"
import { cn } from "@/lib/utils"

/** Display metadata for contact points: verification, provenance, email class, person sources. */

export const VERIFY_STATUS_META: Record<VerifyStatus, { label: string; description: string; icon: LucideIcon; tone: StatusTone }> = {
  valid: { label: "Verified", description: "Mailbox exists and accepts mail", icon: MailCheck, tone: "success" },
  catch_all: { label: "Catch-all", description: "Domain accepts every address; mailbox can't be confirmed", icon: MailQuestion, tone: "warning" },
  unknown: { label: "Unverifiable", description: "The mail server didn't give a clear answer", icon: MailQuestion, tone: "muted" },
  invalid: { label: "Invalid", description: "Mailbox doesn't exist — will bounce", icon: MailX, tone: "danger" },
  disposable: { label: "Disposable", description: "Throwaway address — don't use", icon: MailX, tone: "danger" },
  freemail_published: { label: "Free-mail (published)", description: "Gmail / Yahoo etc. published by the org itself", icon: MailWarning, tone: "warning" },
  not_checked: { label: "Not checked", description: "Not verified yet", icon: Clock, tone: "muted" },
}

export const EMAIL_CLASS_LABEL: Record<EmailClass, string> = {
  personal_work: "Personal work email",
  role: "Role mailbox",
  org_freemail: "Org free-mail",
  personal_freemail: "Personal free-mail",
}

export const PERSON_SOURCE_LABEL: Record<PersonSourceType, string> = {
  registry: "Official registry",
  org_site: "Org website",
  org_pdf: "Org document (PDF)",
  org_social: "Org social profile",
  linkedin_xray: "LinkedIn (X-ray search)",
  linkedin_apify: "LinkedIn (Apify)",
  vendor: "Data vendor",
  manual: "Added manually",
}

/** "Published on org website", "Pattern-derived", "Email finder · hunter", … */
export function provenanceLabel(p: ContactProvenance | null | undefined, opts?: { sourceUrl?: string | null; orgDomain?: string | null }): string {
  if (!p) return "Unknown source"
  if (p === "org_published") {
    const host = hostOf(opts?.sourceUrl)
    if (host && opts?.orgDomain && host.endsWith(opts.orgDomain)) return "Published on org website"
    if (host && /facebook\.com|instagram\.com/.test(host)) return "Published on org social profile"
    return "Published by the org"
  }
  if (p === "registry") return "Official registry"
  if (p === "org_social") return "Org social profile"
  if (p === "pattern") return "Pattern-derived (name@domain)"
  const [kind, name] = p.split(":")
  const who = name ? ` · ${name.replace(/_/g, " ")}` : ""
  return kind === "finder" ? `Email finder${who}` : `Data vendor${who}`
}

export function hostOf(url: string | null | undefined): string | null {
  if (!url) return null
  try {
    return new URL(url).hostname.replace(/^www\./, "")
  } catch {
    return null
  }
}

/** Verification status as icon + label (never colour alone). */
export function VerifyStatusLabel({
  status,
  compact = false,
  tooltip = true,
  className,
}: {
  status: VerifyStatus
  /** Smaller text for table cells. */
  compact?: boolean
  tooltip?: boolean
  className?: string
}) {
  const meta = VERIFY_STATUS_META[status]
  const Icon = meta.icon
  const label = (
    <span className={cn("inline-flex min-w-0 items-center gap-1 whitespace-nowrap text-muted-foreground", compact ? "text-xs" : "text-sm", className)}>
      <Icon aria-hidden className={cn("shrink-0", compact ? "size-3.5" : "size-4", TONE_ICON_CLASS[meta.tone])} />
      <span className="truncate">{meta.label}</span>
    </span>
  )
  if (!tooltip) return label
  return (
    <Tooltip>
      <TooltipTrigger asChild>
        <span tabIndex={0} className="inline-flex min-w-0 rounded-sm outline-none focus-visible:ring-[3px] focus-visible:ring-ring/50">
          {label}
        </span>
      </TooltipTrigger>
      <TooltipContent className="max-w-64">{meta.description}</TooltipContent>
    </Tooltip>
  )
}
