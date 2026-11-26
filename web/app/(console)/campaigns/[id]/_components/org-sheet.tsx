"use client"

import { ArrowUpRight, Building2, Coins, RotateCcw, Sparkles } from "lucide-react"
import Link from "next/link"
import { useCallback, useEffect, useState, useTransition } from "react"
import { toast } from "sonner"

import { CONTACT_CHANNEL_META, SOCIAL_ICON, SOCIAL_LABEL } from "@/components/app/brand-icons"
import { CopyButton } from "@/components/app/copy-button"
import { CountryBadge } from "@/components/app/country-badge"
import { EmptyState } from "@/components/app/empty-state"
import { ErrorState } from "@/components/app/error-state"
import { EvidenceQuote } from "@/components/app/evidence-quote"
import { ExternalLink } from "@/components/app/external-link"
import { DateText, RelativeTime } from "@/components/app/format"
import { Mono } from "@/components/app/mono"
import { StatusBadge, TONE_ICON_CLASS } from "@/components/app/status-badge"
import { TierBadge } from "@/components/app/tier-badge"
import { formatSpend, providerLabel } from "@/components/charts/format"
import { Button } from "@/components/ui/button"
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu"
import { Sheet, SheetContent, SheetDescription, SheetHeader, SheetTitle } from "@/components/ui/sheet"
import { Skeleton } from "@/components/ui/skeleton"
import { Spinner } from "@/components/ui/spinner"
import { STAGE_LABEL } from "@/lib/chart"
import { countryLang } from "@/lib/countries"
import { isQueued, WORKER_HINT } from "@/lib/commands"
import { getOrgAction, requeueOrgAction } from "@/lib/data/actions"
import { formatNumber, formatPercent } from "@/lib/format"
import { icpLabel } from "@/lib/seed/icps"
import { personaLabel } from "@/lib/seed/personas"
import { ORG_STATUS_META } from "@/lib/status"
import type { OrgDetail } from "@/lib/types"
import { cn } from "@/lib/utils"

import { EMAIL_CLASS_LABEL, provenanceLabel, SOURCE_TYPE_LABEL, VERIFY_META } from "../_lib/contact-meta"

type LoadState = { kind: "loading" } | { kind: "error"; message: string } | { kind: "ready"; data: OrgDetail | null }

const REQUEUE_STAGES = [
  { stage: "crawl", label: "Crawl" },
  { stage: "qualify", label: "Qualification" },
  { stage: "social", label: "Social check" },
  { stage: "people", label: "People search" },
  { stage: "email", label: "Email verification" },
] as const

/** Side sheet with an org's pipeline story inside one campaign. Fetches on open. */
export function OrgSheet({ campaignId, orgId, onOpenChange }: { campaignId: string; orgId: string | null; onOpenChange: (open: boolean) => void }) {
  const [state, setState] = useState<LoadState>({ kind: "loading" })
  const [reload, setReload] = useState(0)

  useEffect(() => {
    if (!orgId) return
    let cancelled = false
    // eslint-disable-next-line react-hooks/set-state-in-effect -- reset to the loading skeleton when the org changes.
    setState({ kind: "loading" })
    getOrgAction(orgId, { campaignId }).then((res) => {
      if (cancelled) return
      setState(res.ok ? { kind: "ready", data: res.data } : { kind: "error", message: res.error })
    })
    return () => {
      cancelled = true
    }
  }, [orgId, campaignId, reload])

  const refetch = useCallback(() => setReload((n) => n + 1), [])

  return (
    <Sheet open={Boolean(orgId)} onOpenChange={onOpenChange}>
      <SheetContent className="w-full gap-0 p-0 sm:max-w-xl">
        {state.kind === "loading" && <SheetSkeleton />}
        {state.kind === "error" && (
          <>
            <SheetHeader className="border-b p-5">
              <SheetTitle>Organization</SheetTitle>
              <SheetDescription className="sr-only">The organization failed to load.</SheetDescription>
            </SheetHeader>
            <div className="p-5">
              <ErrorState title="Couldn't load this organization" description={state.message} onRetry={refetch} />
            </div>
          </>
        )}
        {state.kind === "ready" &&
          (state.data ? (
            <OrgSheetBody detail={state.data} campaignId={campaignId} onRequeued={refetch} />
          ) : (
            <>
              <SheetHeader className="border-b p-5">
                <SheetTitle>Organization not found</SheetTitle>
                <SheetDescription className="sr-only">This organization no longer exists.</SheetDescription>
              </SheetHeader>
              <div className="p-5">
                <EmptyState icon={Building2} size="sm" title="This org no longer exists" description="It may have been merged into another record." />
              </div>
            </>
          ))}
      </SheetContent>
    </Sheet>
  )
}

function SheetSkeleton() {
  return (
    <div className="flex flex-col gap-6 p-5" aria-hidden>
      <SheetHeader className="p-0">
        <SheetTitle className="sr-only">Loading organization</SheetTitle>
        <SheetDescription className="sr-only">Fetching pipeline details.</SheetDescription>
        <Skeleton className="h-6 w-3/4" />
        <Skeleton className="h-4 w-1/2" />
      </SheetHeader>
      <div className="flex gap-2">
        <Skeleton className="h-6 w-24 rounded-full" />
        <Skeleton className="h-6 w-20 rounded-full" />
      </div>
      {Array.from({ length: 3 }).map((_, i) => (
        <div key={i} className="flex flex-col gap-2">
          <Skeleton className="h-4 w-32" />
          <Skeleton className="h-20 w-full" />
        </div>
      ))}
    </div>
  )
}

function Section({ title, count, children, actions }: { title: string; count?: number; children: React.ReactNode; actions?: React.ReactNode }) {
  return (
    <section className="flex flex-col gap-3 border-b px-5 py-5 last:border-b-0">
      <div className="flex items-center justify-between gap-2">
        <h3 className="text-section-title">
          {title}
          {count !== undefined && <span className="ml-1.5 text-sm font-normal text-muted-foreground tabular-nums">{formatNumber(count)}</span>}
        </h3>
        {actions}
      </div>
      {children}
    </section>
  )
}

function OrgSheetBody({ detail, campaignId, onRequeued }: { detail: OrgDetail; campaignId: string; onRequeued: () => void }) {
  const { org, campaign_org: co, verdict, timeline, people, contacts, socials, costs } = detail
  const lang = countryLang(org.country, org.script)
  const [pending, startTransition] = useTransition()
  const peopleById = Object.fromEntries(people.map((p) => [p.id, p]))

  function requeue(stage: (typeof REQUEUE_STAGES)[number]["stage"], label: string) {
    startTransition(async () => {
      const res = await requeueOrgAction(campaignId, org.id, stage)
      if (!res.ok) {
        toast.error("Not re-queued", { description: res.error })
        return
      }
      toast.success(isQueued(res.data) ? `Re-run from ${label.toLowerCase()} queued` : `Re-queued from ${label.toLowerCase()}`, {
        description: isQueued(res.data) ? WORKER_HINT : "The pipeline picks it up in the next batch.",
      })
      onRequeued()
    })
  }

  return (
    <div className="flex min-h-0 flex-1 flex-col">
      <SheetHeader className="gap-2 border-b p-5 pr-12">
        <SheetTitle lang={lang} className="text-lg leading-snug">
          {org.name_orig}
        </SheetTitle>
        <SheetDescription className="flex flex-wrap items-center gap-x-2 gap-y-1">
          {org.name_latn && org.name_latn !== org.name_orig && <span>{org.name_latn}</span>}
          {org.city && (
            <span lang={lang} className="before:mr-2 before:content-['·']">
              {org.city}
            </span>
          )}
          <CountryBadge code={org.country} />
        </SheetDescription>
        <div className="flex flex-wrap items-center gap-2 pt-1">
          {co && <StatusBadge kind="org" status={co.status} tooltip />}
          {co?.verdict && <StatusBadge kind="verdict" status={co.verdict} variant="plain" />}
          {co?.confidence != null && <span className="text-xs text-muted-foreground tabular-nums">{formatPercent(co.confidence)} confidence</span>}
          <span className="text-xs text-muted-foreground">{org.icp_types.map(icpLabel).join(", ")}</span>
        </div>
        <div className="flex flex-wrap items-center gap-2 pt-2">
          {org.website_url && (
            <Button variant="outline" size="sm" asChild>
              <a href={org.website_url} target="_blank" rel="noopener noreferrer nofollow">
                {org.website_domain ?? "Website"} <ArrowUpRight aria-hidden />
                <span className="sr-only">(opens in a new tab)</span>
              </a>
            </Button>
          )}
          <Button variant="outline" size="sm" asChild>
            <Link href={`/organizations/${org.id}?campaign=${campaignId}`}>Open full page</Link>
          </Button>
          {co && (
            <DropdownMenu>
              <DropdownMenuTrigger asChild>
                <Button variant="ghost" size="sm" disabled={pending}>
                  {pending ? <Spinner /> : <RotateCcw aria-hidden />}
                  Re-run
                </Button>
              </DropdownMenuTrigger>
              <DropdownMenuContent align="start">
                <DropdownMenuLabel className="text-xs font-normal text-muted-foreground">Re-run from stage</DropdownMenuLabel>
                {REQUEUE_STAGES.map((s) => (
                  <DropdownMenuItem key={s.stage} onSelect={() => requeue(s.stage, s.label)}>
                    {s.label}
                  </DropdownMenuItem>
                ))}
              </DropdownMenuContent>
            </DropdownMenu>
          )}
        </div>
      </SheetHeader>

      <div className="min-h-0 flex-1 overflow-y-auto">
        <Section title="Verdict and evidence" count={verdict?.evidence.length}>
          {verdict ? (
            <div className="flex flex-col gap-3">
              <dl className="grid grid-cols-2 gap-x-4 gap-y-2 text-sm sm:grid-cols-3">
                <Fact term="Verdict">
                  <StatusBadge kind="verdict" status={verdict.verdict} variant="plain" />
                </Fact>
                <Fact term="Confidence">{formatPercent(verdict.confidence)}</Fact>
                <Fact term="Evidence tier">{verdict.evidence_tier ? `Tier ${verdict.evidence_tier}` : "—"}</Fact>
                <Fact term="Last event">
                  <DateText date={verdict.last_event_date} />
                </Fact>
                <Fact term="Model">
                  <Mono truncate title={verdict.model_id ?? undefined}>
                    {verdict.model_id ?? "—"}
                  </Mono>
                </Fact>
                <Fact term="Cost">{formatSpend(verdict.cost_usd)}</Fact>
              </dl>
              {verdict.escalated && (
                <p className="inline-flex items-center gap-1.5 text-xs text-muted-foreground">
                  <Sparkles aria-hidden className="size-3.5 text-brand" /> Escalated to a stronger model
                </p>
              )}
              {verdict.rationale && <p className="text-sm text-pretty">{verdict.rationale}</p>}
              {(verdict.audience.length > 0 || verdict.event_types.length > 0) && (
                <div className="flex flex-wrap gap-1.5">
                  {[...verdict.audience, ...verdict.event_types].map((t) => (
                    <span key={t} className="rounded-md border bg-muted/40 px-1.5 py-0.5 text-xs">
                      {t.replaceAll("_", " ")}
                    </span>
                  ))}
                </div>
              )}
              {verdict.evidence.length > 0 ? (
                <ol className="flex flex-col gap-2" aria-label="Evidence quotes">
                  {[...verdict.evidence]
                    .sort((a, b) => a.rank - b.rank)
                    .map((ev) => (
                      <li key={ev.id}>
                        <EvidenceQuote evidence={ev} lang={lang} />
                      </li>
                    ))}
                </ol>
              ) : (
                <p className="text-sm text-muted-foreground">No quotes were extracted.</p>
              )}
            </div>
          ) : (
            <p className="text-sm text-muted-foreground">Not qualified yet{co ? ` — currently ${ORG_STATUS_META[co.status].label.toLowerCase()}` : ""}.</p>
          )}
        </Section>

        <Section title="Stage timeline" count={timeline.length}>
          {timeline.length ? (
            <ol className="flex flex-col" aria-label="Pipeline stages">
              {timeline.map((ev, i) => {
                const meta = ORG_STATUS_META[ev.status]
                const Icon = meta.icon
                const last = i === timeline.length - 1
                return (
                  <li key={`${ev.at}-${i}`} className="relative flex gap-3 pb-3 last:pb-0">
                    {!last && <span aria-hidden className="absolute top-6 bottom-0 left-[9px] w-px bg-border" />}
                    <Icon aria-hidden className={cn("relative mt-0.5 size-[19px] shrink-0 rounded-full bg-card p-0.5", TONE_ICON_CLASS[meta.tone])} />
                    <div className="flex min-w-0 flex-1 flex-col">
                      <div className="flex flex-wrap items-baseline justify-between gap-x-3">
                        <span className="text-sm font-medium">{ev.label}</span>
                        <RelativeTime date={ev.at} className="text-xs text-muted-foreground" />
                      </div>
                      <p className="text-xs text-muted-foreground">
                        {[ev.stage ? STAGE_LABEL[ev.stage] : null, ev.detail, ev.provider ? providerLabel(ev.provider) : null, ev.cost_usd ? formatSpend(ev.cost_usd) : null]
                          .filter(Boolean)
                          .join(" · ")}
                      </p>
                    </div>
                  </li>
                )
              })}
            </ol>
          ) : (
            <p className="text-sm text-muted-foreground">No pipeline events yet.</p>
          )}
        </Section>

        <Section title="People" count={people.length}>
          {people.length ? (
            <ul className="flex flex-col divide-y rounded-lg border">
              {people.map((p) => (
                <li key={p.id} className="flex flex-col gap-1 p-3">
                  <div className="flex flex-wrap items-baseline justify-between gap-x-3">
                    <span className="font-medium" lang={lang}>
                      {p.full_name}
                      {p.name_latn && p.name_latn !== p.full_name && <span className="ml-2 text-xs font-normal text-muted-foreground">{p.name_latn}</span>}
                    </span>
                    {p.role_tier && <span className="text-xs text-muted-foreground">Role tier {p.role_tier.slice(1)}</span>}
                  </div>
                  <p className="text-sm text-muted-foreground">
                    {p.role_raw && <span lang={lang}>{p.role_raw}</span>}
                    {p.role_raw && (p.persona_key || p.role_norm) && " · "}
                    {p.persona_key ? personaLabel(p.persona_key) : p.role_norm}
                  </p>
                  <div className="flex flex-wrap items-center gap-x-3 gap-y-1 text-xs text-muted-foreground">
                    <span>Source: {SOURCE_TYPE_LABEL[p.source_type]}</span>
                    {p.source_url && <ExternalLink href={p.source_url} className="max-w-[24ch] text-xs" />}
                    {p.linkedin_url && <ExternalLink href={p.linkedin_url} className="text-xs">LinkedIn</ExternalLink>}
                    {p.stale_flag && <span className="text-warning-soft-foreground">May be out of date</span>}
                  </div>
                </li>
              ))}
            </ul>
          ) : (
            <p className="text-sm text-muted-foreground">No named people found.</p>
          )}
        </Section>

        <Section title="Contacts" count={contacts.length}>
          {contacts.length ? (
            <ul className="flex flex-col divide-y rounded-lg border">
              {contacts.map((c) => {
                const ch = CONTACT_CHANNEL_META[c.channel]
                const ChIcon = ch.icon
                const v = VERIFY_META[c.verify_status]
                const VIcon = v.icon
                const person = c.person_id ? peopleById[c.person_id] : null
                return (
                  <li key={c.id} className="flex flex-col gap-1.5 p-3">
                    <div className="flex items-center gap-2">
                      <ChIcon aria-hidden className="size-4 shrink-0 text-muted-foreground" />
                      <span className="sr-only">{ch.label}:</span>
                      <Mono truncate title={c.value} className="min-w-0 flex-1">
                        {c.value}
                      </Mono>
                      {c.tier && <TierBadge tier={c.tier} size="sm" />}
                      <CopyButton value={c.value} label={`Copy ${ch.label.toLowerCase()}`} />
                    </div>
                    <div className="flex flex-wrap items-center gap-x-3 gap-y-1 text-xs text-muted-foreground">
                      <span className="inline-flex items-center gap-1">
                        <VIcon aria-hidden className={cn("size-3.5", TONE_ICON_CLASS[v.tone])} />
                        {v.label}
                      </span>
                      {c.email_class && <span>{EMAIL_CLASS_LABEL[c.email_class]}</span>}
                      <span>{provenanceLabel(c.provenance)}</span>
                      {person && <span lang={lang}>{person.full_name}</span>}
                      {c.source_url && <ExternalLink href={c.source_url} className="max-w-[22ch] text-xs" />}
                    </div>
                  </li>
                )
              })}
            </ul>
          ) : (
            <p className="text-sm text-muted-foreground">No contact points yet.</p>
          )}
        </Section>

        <Section title="Social profiles" count={socials.length}>
          {socials.length ? (
            <ul className="flex flex-col gap-2">
              {socials.map((s) => {
                const Icon = SOCIAL_ICON[s.platform]
                return (
                  <li key={s.id} className="flex flex-wrap items-center gap-x-3 gap-y-1 text-sm">
                    <Icon aria-hidden className="size-4 text-muted-foreground" />
                    <span className="sr-only">{SOCIAL_LABEL[s.platform]}:</span>
                    {s.url ? <ExternalLink href={s.url}>{`@${s.handle}`}</ExternalLink> : <Mono>@{s.handle}</Mono>}
                    {s.followers != null && <span className="text-xs text-muted-foreground tabular-nums">{formatNumber(s.followers, { compact: true })} followers</span>}
                    {s.last_post_at && (
                      <span className="text-xs text-muted-foreground">
                        Last post <RelativeTime date={s.last_post_at} />
                      </span>
                    )}
                  </li>
                )
              })}
            </ul>
          ) : (
            <p className="text-sm text-muted-foreground">No social profiles matched.</p>
          )}
        </Section>

        <Section title="Cost so far" actions={<span className="text-sm font-medium tabular-nums">{formatSpend(costs.reduce((s, c) => s + c.spend_usd, 0))}</span>}>
          {costs.length ? (
            <table className="w-full text-sm">
              <caption className="sr-only">Provider costs for this org</caption>
              <thead>
                <tr className="text-xs text-muted-foreground">
                  <th scope="col" className="pb-1.5 text-left font-medium">Stage</th>
                  <th scope="col" className="pb-1.5 text-left font-medium">Provider</th>
                  <th scope="col" className="pb-1.5 text-right font-medium">Calls</th>
                  <th scope="col" className="pb-1.5 text-right font-medium">Cost</th>
                </tr>
              </thead>
              <tbody>
                {costs.map((c) => (
                  <tr key={`${c.stage}-${c.provider}`} className="border-t">
                    <td className="py-1.5">{STAGE_LABEL[c.stage]}</td>
                    <td className="py-1.5">{providerLabel(c.provider)}</td>
                    <td className="py-1.5 text-right tabular-nums">{formatNumber(c.n_calls)}</td>
                    <td className="py-1.5 text-right tabular-nums">{formatSpend(c.spend_usd)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          ) : (
            <p className="inline-flex items-center gap-1.5 text-sm text-muted-foreground">
              <Coins aria-hidden className="size-4" /> No provider calls for this org yet.
            </p>
          )}
        </Section>
      </div>
    </div>
  )
}

function Fact({ term, children }: { term: string; children: React.ReactNode }) {
  return (
    <div className="flex min-w-0 flex-col gap-0.5">
      <dt className="text-label">{term}</dt>
      <dd className="min-w-0 tabular-nums">{children}</dd>
    </div>
  )
}
