import { CircleDashed, CircleHelp, Flag, ShieldAlert, ShieldCheck, ShieldX, type LucideIcon } from "lucide-react"

import type { StatusTone } from "@/lib/status"
import type { EmailClass, PersonSourceType, VerifyStatus } from "@/lib/types"

export const VERIFY_META: Record<VerifyStatus, { label: string; icon: LucideIcon; tone: StatusTone }> = {
  valid: { label: "Verified", icon: ShieldCheck, tone: "success" },
  invalid: { label: "Invalid", icon: ShieldX, tone: "danger" },
  catch_all: { label: "Catch-all", icon: ShieldAlert, tone: "warning" },
  unknown: { label: "Unknown", icon: CircleHelp, tone: "muted" },
  disposable: { label: "Disposable", icon: ShieldX, tone: "danger" },
  freemail_published: { label: "Published free-mail", icon: Flag, tone: "warning" },
  not_checked: { label: "Not checked", icon: CircleDashed, tone: "muted" },
}

export const EMAIL_CLASS_LABEL: Record<EmailClass, string> = {
  personal_work: "Personal work email",
  role: "Role mailbox",
  org_freemail: "Org free-mail",
  personal_freemail: "Personal free-mail",
}

export const SOURCE_TYPE_LABEL: Record<PersonSourceType, string> = {
  registry: "Registry",
  org_site: "Org website",
  org_pdf: "Org PDF",
  org_social: "Org social page",
  linkedin_xray: "LinkedIn (X-ray)",
  linkedin_apify: "LinkedIn (Apify)",
  vendor: "Vendor",
  manual: "Manual",
}

/** "org_published" → "Published by the org", "finder:hunter" → "Finder (hunter)". */
export function provenanceLabel(p: string | null | undefined): string {
  if (!p) return "—"
  if (p === "org_published") return "Published by the org"
  if (p === "registry") return "Registry"
  if (p === "org_social") return "Org social page"
  if (p === "pattern") return "Pattern + verification"
  const [kind, name] = p.split(":")
  const base = kind === "finder" ? "Finder" : kind === "vendor" ? "Vendor" : kind
  return name ? `${base} (${name})` : base
}
