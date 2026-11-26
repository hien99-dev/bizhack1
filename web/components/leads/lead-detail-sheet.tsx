"use client"

import {
  ArrowUpRight,
  Building2,
  ChevronDown,
  ChevronUp,
  CircleAlert,
  Coins,
  Contact,
  Mail,
  MessageSquareQuote,
  RotateCcw,
  ShieldCheck,
  ShieldX,
  UserRound,
  WandSparkles,
  X,
} from "lucide-react"
import Link from "next/link"
import { useEffect, useRef, useState } from "react"
import { toast } from "sonner"

import { CONTACT_CHANNEL_META, LinkedInIcon, SOCIAL_ICON, SOCIAL_LABEL } from "@/components/app/brand-icons"
import { CopyButton } from "@/components/app/copy-button"
import { CountryBadge } from "@/components/app/country-badge"
import { EmptyState } from "@/components/app/empty-state"
import { ErrorState } from "@/components/app/error-state"
import { EvidenceQuote } from "@/components/app/evidence-quote"
import { ExternalLink } from "@/components/app/external-link"
import { DateText, Money, Num } from "@/components/app/format"
import { KeyboardShortcut } from "@/components/app/keyboard-shortcut"
import { Mono } from "@/components/app/mono"
import { RelativeTime } from "@/components/app/relative-time"
import { StatusBadge } from "@/components/app/status-badge"
import { TierBadge } from "@/components/app/tier-badge"
import { getLeadSheetAction, type LeadSheetData } from "@/components/leads/actions"
import { EMAIL_CLASS_LABEL, PERSON_SOURCE_LABEL, provenanceLabel, VerifyStatusLabel } from "@/components/leads/contact-meta"
import { langFor } from "@/components/leads/lang"
import { QaRejectDialog } from "@/components/leads/qa-reject-dialog"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { Sheet, SheetContent, SheetDescription, SheetTitle } from "@/components/ui/sheet"
import { Skeleton } from "@/components/ui/skeleton"
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip"
import type { ActionResult } from "@/lib/data/actions"
import { updateLeadQaAction } from "@/lib/data/actions"
import { STAGE_LABEL } from "@/lib/chart"
import { countryLang } from "@/lib/countries"
import { formatPercent, pluralize } from "@/lib/format"
import { personaLabel } from "@/lib/seed/personas"
import { TIER_META } from "@/lib/tiers"
import type { ContactPoint, LeadRow, QaStatus } from "@/lib/types"
import { cn } from "@/lib/utils"

export interface LeadDetailSheetProps {
  /** Lead to show; null closes the sheet. */
  leadId: string | null
  onOpenChange: (open: boolean) => void
  /** Previous / next lead in the surrounding list (J / K). */
  onNavigate?: (direction: 1 | -1) => void
  hasPrev?: boolean
  hasNext?: boolean
  /** "3 of 50" in the header. */
  position?: { index: number; total: number }
  /**
   * QA change handler from the surrounding list (optimistic row update + toast). Resolve false when
   * it failed. Without it the sheet calls updateLeadQaAction itself.
   */
  onQaChange?: (leadId: string, qa: QaStatus, reason?: string) => Promise<boolean>
  /** Open another lead (siblings at the same org). Defaults to switching in place. */
  onSelectLead?: (leadId: string) => void
}

type Loaded = { id: string; key: number; res: ActionResult<LeadSheetData | null> }

/**
 * Lead detail side sheet: person + org, every contact point with provenance and verification,
 * LinkedIn and socials, the qualification verdict with ALL evidence quotes (original + English),
 * the cost behind the lead, and QA actions. "Draft email" is a disabled placeholder (phase 4).
 */
export function LeadDetailSheet({ leadId, onOpenChange, onNavigate, hasPrev, hasNext, position, onQaChange, onSelectLead }: LeadDetailSheetProps) {
  const [innerId, setInnerId] = useState<string | null>(null)
  const [prevLeadId, setPrevLeadId] = useState(leadId)
  if (prevLeadId !== leadId) {
    setPrevLeadId(leadId)
    setInnerId(null)
  }
  const id = innerId ?? leadId

  const [loaded, setLoaded] = useState<Loaded | null>(null)
  const [reloadKey, setReloadKey] = useState(0)
  const [qaOverride, setQaOverride] = useState<{ id: string; qa: QaStatus; reason?: string } | null>(null)
  const [rejectOpen, setRejectOpen] = useState(false)
  const contentRef = useRef<HTMLDivElement>(null)

  useEffect(() => {
    if (!id) return
    let cancelled = false
    // Short debounce so holding J/K doesn't queue a request per row.
    const t = setTimeout(() => {
      getLeadSheetAction(id).then(
        (res) => !cancelled && setLoaded({ id, key: reloadKey, res }),
        () => !cancelled && setLoaded({ id, key: reloadKey, res: { ok: false, error: "Network error" } }),
      )
    }, 90)
    return () => {
      cancelled = true
      clearTimeout(t)
    }
  }, [id, reloadKey])

  // Fresh server data supersedes any optimistic QA value.
  const [prevLoaded, setPrevLoaded] = useState(loaded)
  if (prevLoaded !== loaded) {
    setPrevLoaded(loaded)
    setQaOverride(null)
  }

  const loading = Boolean(id) && (!loaded || loaded.id !== id || loaded.key !== reloadKey)
  const data = !loading && loaded?.res.ok ? loaded.res.data : null
  const error = !loading && loaded && !loaded.res.ok ? loaded.res.error : null

  const qa: QaStatus | null = data ? (qaOverride?.id === data.detail.lead.lead_id ? qaOverride.qa : data.detail.lead.qa_status) : null

  async function changeQa(next: QaStatus, reason?: string): Promise<boolean> {
    if (!data) return false
    const lid = data.detail.lead.lead_id
    const before = qa
    setQaOverride({ id: lid, qa: next, reason })
    let ok: boolean
    if (onQaChange) {
      ok = await onQaChange(lid, next, reason)
    } else {
      const res = await updateLeadQaAction(lid, next, reason)
      ok = res.ok
      if (res.ok) toast.success(next === "pass" ? "Marked QA passed" : next === "fail" ? "Lead rejected" : "QA reset to pending")
      else toast.error("Couldn't update QA", { description: res.error })
    }
    if (!ok) setQaOverride(before ? { id: lid, qa: before } : null)
    return ok
  }

  const title = data ? (data.detail.person?.full_name ?? data.detail.org.name_orig) : "Lead details"

  return (
    <Sheet open={Boolean(leadId)} onOpenChange={onOpenChange}>
      <SheetContent
        side="right"
        showCloseButton={false}
        ref={contentRef}
        data-explorer-keys=""
        className="w-full gap-0 p-0 outline-none sm:max-w-2xl"
        onOpenAutoFocus={(e) => {
          // Focus the sheet itself (not the first badge/button) so J/K work immediately.
          e.preventDefault()
          contentRef.current?.focus()
        }}
      >
        <header className="flex items-start gap-3 border-b px-6 py-4">
          <div className="flex min-w-0 flex-1 flex-col gap-1.5">
            {data ? (
              <SheetHeaderBody data={data} qa={qa} />
            ) : (
              <>
                <SheetTitle className="sr-only">{title}</SheetTitle>
                <SheetDescription className="sr-only">Loading lead details</SheetDescription>
                <Skeleton className="h-6 w-56" />
                <Skeleton className="h-4 w-72" />
                <div className="flex gap-2 pt-1">
                  <Skeleton className="h-6 w-24" />
                  <Skeleton className="h-6 w-20" />
                </div>
              </>
            )}
          </div>
          <div className="flex shrink-0 items-center gap-1">
            {onNavigate && (
              <>
                {position && (
                  <span className="mr-1 hidden text-xs text-muted-foreground tabular-nums sm:inline">
                    {position.index} of {position.total}
                  </span>
                )}
                <NavButton label="Previous lead" keys="k" disabled={!hasPrev} onClick={() => onNavigate(-1)} icon={ChevronUp} />
                <NavButton label="Next lead" keys="j" disabled={!hasNext} onClick={() => onNavigate(1)} icon={ChevronDown} />
              </>
            )}
            <NavButton label="Close" keys="esc" onClick={() => onOpenChange(false)} icon={X} />
          </div>
        </header>

        <div className="min-h-0 flex-1 overflow-y-auto" aria-busy={loading || undefined}>
          {loading ? (
            <SheetSkeleton />
          ) : error ? (
            <div className="p-6">
              <ErrorState title="Couldn't load this lead" description={error} onRetry={() => setReloadKey((k) => k + 1)} />
            </div>
          ) : !data ? (
            <div className="p-6">
              <EmptyState icon={Contact} title="Lead not found" description="It may have been suppressed or deleted." size="sm" />
            </div>
          ) : (
            <SheetBody data={data} onSelectLead={onSelectLead ?? setInnerId} />
          )}
        </div>

        <footer className="flex flex-wrap items-center gap-2 border-t bg-muted/30 px-6 py-3">
          {data && qa !== "pass" && (
            <Button size="sm" onClick={() => void changeQa("pass")}>
              <ShieldCheck aria-hidden />
              Mark QA passed
            </Button>
          )}
          {data && qa !== "fail" && (
            <Button size="sm" variant="outline" onClick={() => setRejectOpen(true)}>
              <ShieldX aria-hidden />
              Reject…
            </Button>
          )}
          {data && (qa === "pass" || qa === "fail") && (
            <Button size="sm" variant="ghost" onClick={() => void changeQa("pending")}>
              <RotateCcw aria-hidden />
              Reset QA
            </Button>
          )}
          {!data && <Skeleton className="h-8 w-36" />}
          <div className="ml-auto">
            <Tooltip>
              <TooltipTrigger asChild>
                <span tabIndex={0} className="inline-flex rounded-md outline-none focus-visible:ring-[3px] focus-visible:ring-ring/50">
                  <Button size="sm" variant="outline" disabled>
                    <WandSparkles aria-hidden />
                    Draft email
                    <span className="sr-only"> — coming soon: AI drafts in the org&apos;s language</span>
                  </Button>
                </span>
              </TooltipTrigger>
              <TooltipContent>Coming soon — AI drafts in the org&apos;s language</TooltipContent>
            </Tooltip>
          </div>
        </footer>

        <QaRejectDialog open={rejectOpen} onOpenChange={setRejectOpen} onConfirm={(reason) => changeQa("fail", reason)} />
      </SheetContent>
    </Sheet>
  )
}

function NavButton({
  label,
  keys,
  icon: Icon,
  onClick,
  disabled,
}: {
  label: string
  keys: string
  icon: typeof X
  onClick: () => void
  disabled?: boolean
}) {
  return (
    <Tooltip>
      <TooltipTrigger asChild>
        <Button variant="ghost" size="icon-sm" aria-label={label} onClick={onClick} disabled={disabled} aria-keyshortcuts={keys === "esc" ? "Escape" : keys.toUpperCase()}>
          <Icon aria-hidden />
        </Button>
      </TooltipTrigger>
      <TooltipContent className="flex items-center gap-2">
        {label}
        <KeyboardShortcut keys={keys} />
      </TooltipContent>
    </Tooltip>
  )
}

/* -------------------------------------------------------------------------------------------- */
/* Header                                                                                        */
/* -------------------------------------------------------------------------------------------- */

function SheetHeaderBody({ data, qa }: { data: LeadSheetData; qa: QaStatus | null }) {
  const { lead, org, person } = data.detail
  const lang = countryLang(org.country, org.script)
  const personLang = langFor(org.country, person?.full_name)
  return (
    <>
      <SheetTitle className="text-lg leading-tight font-semibold text-balance">
        {person ? <span lang={personLang}>{person.full_name}</span> : <span lang={lang}>{org.name_orig}</span>}
      </SheetTitle>
      <SheetDescription asChild>
        <div className="flex min-w-0 flex-col gap-0.5 text-sm text-muted-foreground">
          {person ? (
            <span className="flex flex-wrap items-center gap-x-1.5">
              {person.role_raw && <span lang={langFor(org.country, person.role_raw)}>{person.role_raw}</span>}
              {person.role_raw && person.role_norm && <span aria-hidden>·</span>}
              {person.role_norm && <span className="capitalize">{person.role_norm}</span>}
              {person.name_latn && person.name_latn !== person.full_name && <span className="text-xs">({person.name_latn})</span>}
            </span>
          ) : (
            <span>Org-level contact — no named decision-maker</span>
          )}
          {person && (
            <span className="flex min-w-0 items-center gap-1.5">
              <Building2 aria-hidden className="size-3.5 shrink-0" />
              <span lang={lang} className="truncate text-foreground">
                {org.name_orig}
              </span>
              {org.name_latn && org.name_latn !== org.name_orig && <span className="truncate text-xs">{org.name_latn}</span>}
            </span>
          )}
        </div>
      </SheetDescription>
      <div className="flex flex-wrap items-center gap-2 pt-1">
        <TierBadge tier={lead.tier} showLabel />
        {qa && <StatusBadge kind="qa" status={qa} tooltip />}
        <StatusBadge kind="lead" status={lead.lead_status} tooltip />
        <CountryBadge code={org.country} showName />
        {lead.persona_key && (
          <Badge variant="outline" className="rounded-sm font-normal text-muted-foreground">
            {personaLabel(lead.persona_key)}
          </Badge>
        )}
      </div>
    </>
  )
}

/* -------------------------------------------------------------------------------------------- */
/* Body                                                                                          */
/* -------------------------------------------------------------------------------------------- */

function Section({ title, icon: Icon, children, actions, id }: { title: string; icon: typeof X; children: React.ReactNode; actions?: React.ReactNode; id?: string }) {
  return (
    <section aria-labelledby={id} className="flex flex-col gap-3 border-b px-6 py-5 last:border-b-0">
      <div className="flex items-center justify-between gap-2">
        <h3 id={id} className="flex items-center gap-2 text-section-title">
          <Icon aria-hidden className="size-4 text-muted-foreground" />
          {title}
        </h3>
        {actions}
      </div>
      {children}
    </section>
  )
}

function SheetBody({ data, onSelectLead }: { data: LeadSheetData; onSelectLead: (id: string) => void }) {
  const { lead, org, person, contacts, verdict, socials, campaign, siblings } = data.detail
  const orgLang = countryLang(org.country, org.script)
  const orgHref = `/organizations/${org.id}?campaign=${campaign.id}`
  const sorted = sortContacts(contacts, lead)
  const totalCost = data.costs.reduce((s, c) => s + c.spend_usd, 0)
  const share = totalCost / data.leads_at_org

  return (
    <>
      <Section title="Contact points" icon={Mail} id="lead-contacts">
        {sorted.length === 0 ? (
          <p className="text-sm text-muted-foreground">No contact points found for this lead.</p>
        ) : (
          <ul className="flex flex-col divide-y rounded-lg border">
            {sorted.map((c) => (
              <ContactItem key={c.id} contact={c} best={c.value === lead.contact_value} orgDomain={org.website_domain} personName={person?.full_name ?? null} />
            ))}
          </ul>
        )}
        <p className="text-xs text-muted-foreground">
          <span className="font-medium text-foreground">{lead.tier}</span> — {TIER_META[lead.tier].description}.
        </p>
      </Section>

      <Section title="Qualification" icon={MessageSquareQuote} id="lead-evidence">
        {verdict ? (
          <div className="flex flex-col gap-3">
            <div className="flex flex-wrap items-center gap-x-3 gap-y-2 text-sm">
              <StatusBadge kind="verdict" status={verdict.verdict} />
              {verdict.confidence !== null && (
                <span className="text-muted-foreground">
                  <span className="font-medium text-foreground tabular-nums">{formatPercent(verdict.confidence)}</span> confidence
                </span>
              )}
              {verdict.evidence_tier && (
                <span className="text-muted-foreground">
                  Evidence tier <span className="font-medium text-foreground">{verdict.evidence_tier}</span>
                </span>
              )}
              {verdict.last_event_date && (
                <span className="text-muted-foreground">
                  Last event <DateText date={verdict.last_event_date} className="font-medium text-foreground" />
                </span>
              )}
              {verdict.escalated && <Badge variant="outline">Escalated</Badge>}
            </div>
            <p className="rounded-md bg-muted/50 px-3 py-2 text-sm text-pretty">
              <span className="font-medium">Condition:</span> {campaign.condition_text}
            </p>
            {verdict.rationale && <p className="text-sm text-pretty text-muted-foreground">{verdict.rationale}</p>}
            {(verdict.audience.length > 0 || verdict.event_types.length > 0) && (
              <div className="flex flex-wrap gap-1.5">
                {verdict.audience.map((a) => (
                  <Badge key={`a-${a}`} variant="secondary" className="rounded-sm font-normal">
                    {a.replace(/_/g, " ")}
                  </Badge>
                ))}
                {verdict.event_types.map((t) => (
                  <Badge key={`e-${t}`} variant="outline" className="rounded-sm font-normal">
                    {t.replace(/_/g, " ")}
                  </Badge>
                ))}
              </div>
            )}
            <div className="flex flex-col gap-2">
              <h4 className="text-label">
                {pluralize(verdict.evidence.length, "evidence quote")} · original and English
              </h4>
              {verdict.evidence.length === 0 ? (
                <p className="text-sm text-muted-foreground">The model returned no quotes.</p>
              ) : (
                [...verdict.evidence].sort((a, b) => a.rank - b.rank).map((e) => <EvidenceQuote key={e.id} evidence={e} lang={orgLang} />)
              )}
            </div>
            <p className="flex flex-wrap gap-x-3 gap-y-1 text-xs text-muted-foreground">
              <span>
                Condition <Mono className="text-xs">{verdict.condition_key}</Mono>
              </span>
              {verdict.model_id && (
                <span>
                  Model <Mono className="text-xs">{verdict.model_id}</Mono>
                </span>
              )}
              <span>
                Prompt <Mono className="text-xs">{verdict.prompt_version}</Mono>
              </span>
              <span>
                <RelativeTime date={verdict.created_at} />
              </span>
            </p>
          </div>
        ) : (
          <p className="text-sm text-muted-foreground">No verdict is attached to this lead.</p>
        )}
      </Section>

      <Section title="Person & LinkedIn" icon={UserRound} id="lead-person">
        {person ? (
          <dl className="grid grid-cols-[8rem_1fr] gap-x-4 gap-y-2 text-sm">
            <dt className="text-muted-foreground">Name</dt>
            <dd className="min-w-0">
              <span lang={langFor(org.country, person.full_name)}>{person.full_name}</span>
              {person.name_latn && person.name_latn !== person.full_name && <span className="ml-1.5 text-muted-foreground">{person.name_latn}</span>}
            </dd>
            <dt className="text-muted-foreground">Role</dt>
            <dd className="min-w-0">
              {person.role_raw ? <span lang={langFor(org.country, person.role_raw)}>{person.role_raw}</span> : "—"}
              {person.role_tier && (
                <Badge variant="outline" className="ml-2 rounded-sm px-1 text-[10px]">
                  {person.role_tier}
                </Badge>
              )}
            </dd>
            <dt className="text-muted-foreground">Found via</dt>
            <dd className="flex min-w-0 flex-wrap items-center gap-x-2">
              {PERSON_SOURCE_LABEL[person.source_type]}
              {person.source_url && <ExternalLink href={person.source_url} className="max-w-[32ch] text-sm" />}
            </dd>
            <dt className="text-muted-foreground">Last confirmed</dt>
            <dd className="flex items-center gap-2">
              <RelativeTime date={person.last_confirmed ?? person.first_seen} />
              {person.stale_flag && (
                <span className="inline-flex items-center gap-1 text-xs text-warning-soft-foreground">
                  <CircleAlert aria-hidden className="size-3.5" />
                  May be stale
                </span>
              )}
            </dd>
            <dt className="text-muted-foreground">LinkedIn</dt>
            <dd>
              {person.linkedin_url ? (
                <a
                  href={person.linkedin_url}
                  target="_blank"
                  rel="noopener noreferrer nofollow"
                  className="inline-flex items-center gap-1.5 rounded-sm text-brand outline-none hover:underline focus-visible:ring-[3px] focus-visible:ring-ring/50"
                >
                  <LinkedInIcon className="size-4" />
                  View profile
                  <ArrowUpRight aria-hidden className="size-3.5" />
                  <span className="sr-only">(opens in a new tab)</span>
                </a>
              ) : (
                <span className="text-muted-foreground">
                  Not found{campaign.linkedin_mode === "off" ? " — LinkedIn lookup is off for this campaign" : ""}
                </span>
              )}
            </dd>
          </dl>
        ) : (
          <p className="text-sm text-muted-foreground">No named person — this is an org-level (tier D) lead.</p>
        )}
        {socials.length > 0 && (
          <div className="flex flex-wrap gap-2">
            {socials.map((s) => {
              const Icon = SOCIAL_ICON[s.platform]
              return (
                <a
                  key={s.id}
                  href={s.url ?? "#"}
                  target="_blank"
                  rel="noopener noreferrer nofollow"
                  className="inline-flex items-center gap-1.5 rounded-md border px-2 py-1 text-xs outline-none hover:bg-accent focus-visible:ring-[3px] focus-visible:ring-ring/50"
                >
                  <Icon className="size-3.5" />
                  <span className="font-medium">{SOCIAL_LABEL[s.platform]}</span>
                  <Mono className="text-xs text-muted-foreground">@{s.handle}</Mono>
                  {s.followers !== null && (
                    <span className="text-muted-foreground">
                      · <Num value={s.followers} compact /> followers
                    </span>
                  )}
                  <span className="sr-only">(opens in a new tab)</span>
                </a>
              )
            })}
          </div>
        )}
      </Section>

      <Section title="Cost" icon={Coins} id="lead-cost">
        {data.costs.length === 0 ? (
          <p className="text-sm text-muted-foreground">No provider calls are recorded for this org in this campaign.</p>
        ) : (
          <div className="overflow-hidden rounded-lg border">
            <table className="w-full text-sm">
              <caption className="sr-only">Provider spend for this organization in {campaign.name}</caption>
              <thead className="bg-muted/50 text-xs text-muted-foreground">
                <tr>
                  <th scope="col" className="px-3 py-2 text-left font-medium">
                    Stage
                  </th>
                  <th scope="col" className="px-3 py-2 text-left font-medium">
                    Provider
                  </th>
                  <th scope="col" className="px-3 py-2 text-right font-medium">
                    Calls
                  </th>
                  <th scope="col" className="px-3 py-2 text-right font-medium">
                    Spend
                  </th>
                </tr>
              </thead>
              <tbody>
                {data.costs.map((c) => (
                  <tr key={`${c.stage}-${c.provider}`} className="border-t">
                    <td className="px-3 py-1.5">{STAGE_LABEL[c.stage] ?? c.stage}</td>
                    <td className="px-3 py-1.5">
                      <Mono>{c.provider}</Mono>
                    </td>
                    <td className="px-3 py-1.5 text-right tabular-nums">
                      <Num value={c.n_calls} />
                    </td>
                    <td className="px-3 py-1.5 text-right">
                      <Money value={c.spend_usd} precision="unit" />
                    </td>
                  </tr>
                ))}
              </tbody>
              <tfoot className="border-t bg-muted/30 font-medium">
                <tr className="border-t">
                  <td colSpan={3} className="px-3 py-2">
                    Org total
                  </td>
                  <td className="px-3 py-2 text-right">
                    <Money value={totalCost} precision="unit" />
                  </td>
                </tr>
              </tfoot>
            </table>
          </div>
        )}
        <dl className="grid grid-cols-2 gap-3 text-sm sm:grid-cols-3">
          <div className="rounded-lg border px-3 py-2">
            <dt className="text-label">This lead&apos;s share</dt>
            <dd className="mt-0.5 font-medium">
              <Money value={share} precision="unit" />
            </dd>
            {data.leads_at_org > 1 && <dd className="text-xs text-muted-foreground">Split across {data.leads_at_org} leads</dd>}
          </div>
          <div className="rounded-lg border px-3 py-2">
            <dt className="text-label">Campaign cost / lead</dt>
            <dd className="mt-0.5 font-medium">
              <Money value={campaign.stats.cost_per_lead_usd} precision="unit" />
            </dd>
            <dd className="text-xs text-muted-foreground">Includes discovery overhead</dd>
          </div>
          <div className="rounded-lg border px-3 py-2">
            <dt className="text-label">Score</dt>
            <dd className="mt-0.5 font-medium tabular-nums">{lead.score !== null ? lead.score.toFixed(2) : "—"}</dd>
            <dd className="text-xs text-muted-foreground">{lead.counted ? "Counts toward target" : "Not counted"}</dd>
          </div>
        </dl>
      </Section>

      {siblings.length > 0 && (
        <Section title={`Other leads at this organization (${siblings.length})`} icon={Contact} id="lead-siblings">
          <ul className="flex flex-col divide-y rounded-lg border">
            {siblings.map((s) => (
              <li key={s.lead_id}>
                <button
                  type="button"
                  onClick={() => onSelectLead(s.lead_id)}
                  className="flex w-full items-center gap-3 px-3 py-2 text-left text-sm outline-none hover:bg-accent focus-visible:ring-[3px] focus-visible:ring-ring/50 focus-visible:ring-inset"
                >
                  <TierBadge tier={s.tier} size="sm" tooltip={false} />
                  <span className="min-w-0 flex-1 truncate" lang={langFor(s.country, s.person_name)}>
                    {s.person_name ?? "Org-level contact"}
                  </span>
                  <span className="truncate text-xs text-muted-foreground" lang={langFor(s.country, s.person_role_raw)}>
                    {s.person_role_raw}
                  </span>
                </button>
              </li>
            ))}
          </ul>
        </Section>
      )}

      <Section
        title="Organization"
        icon={Building2}
        id="lead-org"
        actions={
          <Button variant="outline" size="sm" asChild>
            <Link href={orgHref}>
              Open organization
              <ArrowUpRight aria-hidden />
            </Link>
          </Button>
        }
      >
        <dl className="grid grid-cols-[8rem_1fr] gap-x-4 gap-y-2 text-sm">
          <dt className="text-muted-foreground">Name</dt>
          <dd className="min-w-0">
            <span lang={orgLang}>{org.name_orig}</span>
            {org.name_latn && org.name_latn !== org.name_orig && <span className="block text-xs text-muted-foreground">{org.name_latn}</span>}
          </dd>
          <dt className="text-muted-foreground">Location</dt>
          <dd lang={orgLang}>{[org.address, org.city].filter(Boolean).join(", ") || "—"}</dd>
          <dt className="text-muted-foreground">Website</dt>
          <dd className="min-w-0">{org.website_url ? <ExternalLink href={org.website_url} /> : <span className="text-muted-foreground">No website</span>}</dd>
          <dt className="text-muted-foreground">Campaign</dt>
          <dd className="min-w-0">
            <Link href={`/campaigns/${campaign.id}`} className="rounded-sm text-brand underline-offset-4 outline-none hover:underline focus-visible:ring-[3px] focus-visible:ring-ring/50">
              {campaign.name}
            </Link>
          </dd>
          <dt className="text-muted-foreground">Lead ID</dt>
          <dd className="flex min-w-0 items-center gap-1">
            <Mono truncate>{lead.lead_id}</Mono>
            <CopyButton value={lead.lead_id} label="Copy lead ID" />
          </dd>
          <dt className="text-muted-foreground">Created</dt>
          <dd>
            <RelativeTime date={lead.created_at} />
            {lead.exported_at && (
              <span className="text-muted-foreground">
                {" "}
                · exported <RelativeTime date={lead.exported_at} />
              </span>
            )}
          </dd>
        </dl>
      </Section>
    </>
  )
}

function sortContacts(contacts: ContactPoint[], lead: LeadRow): ContactPoint[] {
  const rank = (c: ContactPoint) => (c.value === lead.contact_value ? 0 : c.person_id && c.person_id === lead.person_id ? 1 : c.channel === "email" ? 2 : 3)
  return [...contacts].sort((a, b) => rank(a) - rank(b))
}

function ContactItem({ contact: c, best, orgDomain, personName }: { contact: ContactPoint; best: boolean; orgDomain: string | null; personName: string | null }) {
  const meta = CONTACT_CHANNEL_META[c.channel]
  const Icon = meta.icon
  const copyable = c.channel === "email" || c.channel === "phone"
  return (
    <li className={cn("flex flex-col gap-1.5 px-3 py-2.5", best && "bg-brand-soft/40")}>
      <div className="flex min-w-0 items-center gap-2">
        <Icon aria-hidden className="size-4 shrink-0 text-muted-foreground" />
        <span className="sr-only">{meta.label}:</span>
        {c.channel === "linkedin" || c.channel === "form" || c.channel === "fb_inbox" || c.channel === "ig_dm" ? (
          <ExternalLink href={c.value} className="text-sm">
            {meta.label}
          </ExternalLink>
        ) : (
          <Mono truncate title={c.value}>
            {c.value}
          </Mono>
        )}
        {copyable && <CopyButton value={c.value} label={c.channel === "email" ? "Copy email" : "Copy phone number"} />}
        <span className="ml-auto flex shrink-0 items-center gap-1.5">
          {best && (
            <Badge variant="outline" className="rounded-sm border-brand/30 text-brand-soft-foreground">
              Best contact
            </Badge>
          )}
          {c.tier && <TierBadge tier={c.tier} size="sm" />}
        </span>
      </div>
      <div className="flex flex-wrap items-center gap-x-3 gap-y-1 pl-6 text-xs text-muted-foreground">
        {c.channel === "email" && <VerifyStatusLabel status={c.verify_status} compact />}
        {c.email_class && <span>{EMAIL_CLASS_LABEL[c.email_class]}</span>}
        <span>{c.person_id ? (personName ? `Belongs to ${personName}` : "Personal") : "Org-level"}</span>
        <span>{provenanceLabel(c.provenance, { sourceUrl: c.source_url, orgDomain })}</span>
        {c.source_url && <ExternalLink href={c.source_url} className="max-w-[30ch] text-xs" />}
        <span>
          seen <RelativeTime date={c.observed_at} />
        </span>
        {c.verifier && c.verified_at && (
          <span>
            verified by <Mono className="text-xs">{c.verifier}</Mono>
          </span>
        )}
      </div>
      {c.excerpt && (
        <p className="ml-6 rounded-md bg-muted/60 px-2 py-1 text-xs text-muted-foreground">
          <span className="sr-only">Excerpt from the source: </span>
          <Mono className="text-xs">{c.excerpt}</Mono>
        </p>
      )}
    </li>
  )
}

function SheetSkeleton() {
  return (
    <div className="flex flex-col gap-6 px-6 py-5" aria-hidden>
      {[3, 5, 3].map((lines, i) => (
        <div key={i} className="flex flex-col gap-3">
          <Skeleton className="h-5 w-36" />
          {Array.from({ length: lines }).map((_, j) => (
            <Skeleton key={j} className={cn("h-4", j === lines - 1 ? "w-2/3" : "w-full")} />
          ))}
        </div>
      ))}
    </div>
  )
}
