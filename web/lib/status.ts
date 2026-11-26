import {
  AtSign,
  Ban,
  CheckCheck,
  CircleCheck,
  CircleCheckBig,
  CircleDashed,
  CircleDot,
  CircleHelp,
  CirclePause,
  CircleSlash,
  CircleX,
  Clock,
  Download,
  Funnel,
  LoaderCircle,
  MailSearch,
  PencilLine,
  Pause,
  Play,
  Reply,
  Send,
  ShieldCheck,
  ShieldMinus,
  ShieldX,
  Sparkles,
  TriangleAlert,
  Users,
  UserX,
  Wallet,
  type LucideIcon,
} from "lucide-react"

import type { CampaignStatus, LeadStatus, OrgStatus, QaStatus, Verdict } from "@/lib/types"

/**
 * Visual tone of a status. Tones map to semantic tokens in StatusBadge; meaning is always carried
 * by icon + label as well (never colour alone).
 */
export type StatusTone = "neutral" | "muted" | "progress" | "info" | "success" | "warning" | "danger"

export interface StatusMeta {
  label: string
  description: string
  icon: LucideIcon
  tone: StatusTone
  /** Animate the icon (spinner) — honours prefers-reduced-motion. */
  spinning?: boolean
}

export const ORG_STATUS_META: Record<OrgStatus, StatusMeta> = {
  candidate: { label: "Candidate", description: "In the universe, not yet released", icon: CircleDashed, tone: "muted" },
  released: { label: "Released", description: "Released in a wave, waiting to be crawled", icon: CircleDot, tone: "neutral" },
  fetching: { label: "Fetching", description: "Crawling the website", icon: LoaderCircle, tone: "progress", spinning: true },
  fetched: { label: "Fetched", description: "Pages crawled and extracted", icon: Download, tone: "neutral" },
  prefiltered: { label: "Prefiltered", description: "Lexicon prefilter done", icon: Funnel, tone: "neutral" },
  qualifying: { label: "Qualifying", description: "LLM qualification in progress", icon: Sparkles, tone: "progress" },
  qualified: { label: "Qualified", description: "Meets the condition with verified evidence", icon: CircleCheck, tone: "success" },
  rejected: { label: "Rejected", description: "Does not meet the condition", icon: CircleX, tone: "muted" },
  uncertain: { label: "Uncertain", description: "Evidence inconclusive; may be escalated or rescued", icon: CircleHelp, tone: "warning" },
  parked: { label: "Parked", description: "Held back (budget, cap or manual)", icon: CirclePause, tone: "muted" },
  social_pending: { label: "Social check", description: "Checking Facebook / Instagram", icon: AtSign, tone: "progress" },
  people_pending: { label: "Finding people", description: "Looking for decision-makers", icon: Users, tone: "progress" },
  email_pending: { label: "Verifying email", description: "Finding and verifying contact emails", icon: MailSearch, tone: "progress" },
  lead_ready: { label: "Lead ready", description: "Qualified with a usable contact", icon: CircleCheckBig, tone: "success" },
  no_contact: { label: "No contact", description: "Qualified, but no usable contact found", icon: UserX, tone: "warning" },
  failed: { label: "Failed", description: "Pipeline error after retries", icon: TriangleAlert, tone: "danger" },
}

export const CAMPAIGN_STATUS_META: Record<CampaignStatus, StatusMeta> = {
  draft: { label: "Draft", description: "Being configured; spec not approved", icon: PencilLine, tone: "muted" },
  approved: { label: "Approved", description: "Spec approved, ready to start", icon: CircleCheck, tone: "info" },
  running: { label: "Running", description: "Pipeline is processing orgs", icon: Play, tone: "success" },
  paused: { label: "Paused", description: "Paused by a user", icon: Pause, tone: "warning" },
  budget_blocked: { label: "Budget blocked", description: "Stopped at the budget cap", icon: Wallet, tone: "danger" },
  exhausted: { label: "Exhausted", description: "Universe exhausted before the lead target", icon: CircleSlash, tone: "warning" },
  done: { label: "Done", description: "Lead target reached", icon: CheckCheck, tone: "neutral" },
}

export const VERDICT_META: Record<Verdict, StatusMeta> = {
  yes: { label: "Yes", description: "Meets the condition", icon: CircleCheck, tone: "success" },
  no: { label: "No", description: "Does not meet the condition", icon: CircleX, tone: "muted" },
  uncertain: { label: "Uncertain", description: "Evidence inconclusive", icon: CircleHelp, tone: "warning" },
  no_signal: { label: "No signal", description: "No relevant text found", icon: CircleDashed, tone: "muted" },
}

export const LEAD_STATUS_META: Record<LeadStatus, StatusMeta> = {
  ready: { label: "Ready", description: "Ready for export or outreach", icon: CircleDot, tone: "info" },
  exported: { label: "Exported", description: "Exported to CSV / Sheets", icon: Download, tone: "neutral" },
  in_outreach: { label: "In outreach", description: "A human is contacting this lead", icon: Send, tone: "info" },
  replied: { label: "Replied", description: "The lead replied", icon: Reply, tone: "success" },
  suppressed: { label: "Suppressed", description: "On the suppression list", icon: Ban, tone: "danger" },
  expired: { label: "Expired", description: "Contact data is stale", icon: Clock, tone: "muted" },
}

export const QA_STATUS_META: Record<QaStatus, StatusMeta> = {
  pending: { label: "QA pending", description: "Not reviewed yet", icon: Clock, tone: "muted" },
  pass: { label: "QA passed", description: "Reviewed and correct", icon: ShieldCheck, tone: "success" },
  fail: { label: "QA failed", description: "Reviewed and wrong", icon: ShieldX, tone: "danger" },
  skipped: { label: "QA skipped", description: "Not sampled", icon: ShieldMinus, tone: "muted" },
}

/** Org statuses grouped for filters and funnel legends. */
export const ORG_STATUS_GROUPS: { label: string; statuses: OrgStatus[] }[] = [
  { label: "Queued", statuses: ["candidate", "released", "parked"] },
  { label: "In progress", statuses: ["fetching", "fetched", "prefiltered", "qualifying", "social_pending", "people_pending", "email_pending"] },
  { label: "Outcome", statuses: ["qualified", "lead_ready", "no_contact", "uncertain", "rejected", "failed"] },
]

export const IN_FLIGHT_STATUSES: OrgStatus[] = [
  "released",
  "fetching",
  "fetched",
  "prefiltered",
  "qualifying",
  "social_pending",
  "people_pending",
  "email_pending",
]
