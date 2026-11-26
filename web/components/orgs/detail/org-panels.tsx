import { ArrowUpRight, CircleAlert, FileText, Globe, MessageSquareQuote, Users } from "lucide-react"
import Link from "next/link"

import { CONTACT_CHANNEL_META, LinkedInIcon, SOCIAL_ICON, SOCIAL_LABEL } from "@/components/app/brand-icons"
import { CopyButton } from "@/components/app/copy-button"
import { EmptyState } from "@/components/app/empty-state"
import { EvidenceQuote } from "@/components/app/evidence-quote"
import { ExternalLink } from "@/components/app/external-link"
import { DateText, Money, Num } from "@/components/app/format"
import { Mono } from "@/components/app/mono"
import { RelativeTime } from "@/components/app/relative-time"
import { SectionCard } from "@/components/app/section-card"
import { StatusBadge, TONE_ICON_CLASS } from "@/components/app/status-badge"
import { TierBadge } from "@/components/app/tier-badge"
import { EMAIL_CLASS_LABEL, PERSON_SOURCE_LABEL, provenanceLabel, VerifyStatusLabel } from "@/components/leads/contact-meta"
import { langFor } from "@/components/leads/lang"
import type { OrgVerdictEntry } from "@/components/orgs/server"
import { deriveSources, ICP_CLASS_LABEL, identifierMeta, identifierUrl, SOURCE_META } from "@/components/orgs/sources"
import { Badge } from "@/components/ui/badge"
import { STAGE_LABEL } from "@/lib/chart"
import { countryLang, getCountry } from "@/lib/countries"
import { formatNumber, formatPercent, pluralize } from "@/lib/format"
import { icpLabel } from "@/lib/seed/icps"
import { personaLabel } from "@/lib/seed/personas"
import { ORG_STATUS_META } from "@/lib/status"
import type { ContactPoint, OrgDetail, PageKind, StageEvent } from "@/lib/types"
import { cn } from "@/lib/utils"

/** Server-rendered panels of /organizations/[id]. */

const PAGE_KIND_LABEL: Record<PageKind, string> = {
  home: "Home",
  events: "Events",
  about: "About",
  contact: "Contact",
  team: "Team",
  pdf_plan: "PDF plan",
  other: "Other",
}

const SCRIPT_LABEL = { Cyrl: "Cyrillic", Latn: "Latin", Grek: "Greek", mixed: "Mixed" } as const

function Dl({ items }: { items: [string, React.ReactNode][] }) {
  return (
    <dl className="grid grid-cols-[9rem_1fr] gap-x-4 gap-y-2.5 text-sm">
      {items.map(([k, v]) => (
        <div key={k} className="contents">
          <dt className="text-muted-foreground">{k}</dt>
          <dd className="min-w-0">{v}</dd>
        </div>
      ))}
    </dl>
  )
}

/* -------------------------------------------------------------------------------------------- */
/* Overview                                                                                      */
/* -------------------------------------------------------------------------------------------- */

export function OverviewPanel({ detail }: { detail: OrgDetail }) {
  const { org, campaign_org: co, timeline, contacts, socials, leads, costs, memberships } = detail
  const lang = countryLang(org.country, org.script)
  const totalCost = costs.reduce((s, c) => s + c.spend_usd, 0)
  const people = new Map(detail.people.map((p) => [p.id, p]))
  return (
    <div className="grid gap-4 lg:grid-cols-3">
      <div className="flex min-w-0 flex-col gap-4 lg:col-span-2">
        <SectionCard title="Pipeline timeline" description={co ? `In ${co.campaign_name}` : "Not part of any campaign yet"}>
          {timeline.length === 0 ? (
            <p className="text-sm text-muted-foreground">No pipeline events yet.</p>
          ) : (
            <StageTimeline events={timeline} />
          )}
        </SectionCard>

        <SectionCard
          title="Leads"
          description={leads.length ? `${pluralize(leads.length, "lead")} at this organization` : undefined}
          contentClassName={leads.length ? "px-0" : undefined}
        >
          {leads.length === 0 ? (
            <p className="text-sm text-muted-foreground">No leads yet — leads appear when a qualified org has a usable contact.</p>
          ) : (
            <ul className="flex flex-col divide-y border-y">
              {leads.map((l) => (
                <li key={l.lead_id}>
                  <Link
                    href={`/leads?lead=${l.lead_id}`}
                    className="flex items-center gap-3 px-5 py-2.5 text-sm outline-none hover:bg-accent focus-visible:ring-[3px] focus-visible:ring-ring/50 focus-visible:ring-inset"
                  >
                    <TierBadge tier={l.tier} size="sm" tooltip={false} />
                    <span className="flex min-w-0 flex-1 flex-col">
                      <span className="truncate font-medium" lang={langFor(l.country, l.person_name)}>
                        {l.person_name ?? "Org-level contact"}
                      </span>
                      <span className="truncate text-xs text-muted-foreground" lang={langFor(l.country, l.person_role_raw)}>
                        {[l.person_role_raw, l.campaign_name].filter(Boolean).join(" · ")}
                      </span>
                    </span>
                    {l.contact_value && <Mono className="hidden max-w-[22ch] truncate text-muted-foreground sm:block">{l.contact_value}</Mono>}
                    <StatusBadge kind="qa" status={l.qa_status} variant="plain" size="sm" />
                    <ArrowUpRight aria-hidden className="size-4 shrink-0 text-muted-foreground" />
                  </Link>
                </li>
              ))}
            </ul>
          )}
        </SectionCard>

        <SectionCard title="Cost" description={co ? `Provider spend for this org in ${co.campaign_name}` : undefined} contentClassName={costs.length ? "px-0" : undefined}>
          {costs.length === 0 ? (
            <p className="text-sm text-muted-foreground">No provider calls recorded.</p>
          ) : (
            <table className="w-full text-sm">
              <caption className="sr-only">Provider spend by stage</caption>
              <thead className="border-y bg-muted/40 text-xs text-muted-foreground">
                <tr>
                  <th scope="col" className="px-5 py-2 text-left font-medium">
                    Stage
                  </th>
                  <th scope="col" className="px-3 py-2 text-left font-medium">
                    Provider
                  </th>
                  <th scope="col" className="px-3 py-2 text-right font-medium">
                    Calls
                  </th>
                  <th scope="col" className="px-5 py-2 text-right font-medium">
                    Spend
                  </th>
                </tr>
              </thead>
              <tbody>
                {costs.map((c) => (
                  <tr key={`${c.stage}-${c.provider}`} className="border-b">
                    <td className="px-5 py-2">{STAGE_LABEL[c.stage] ?? c.stage}</td>
                    <td className="px-3 py-2">
                      <Mono>{c.provider}</Mono>
                    </td>
                    <td className="px-3 py-2 text-right tabular-nums">{formatNumber(c.n_calls)}</td>
                    <td className="px-5 py-2 text-right">
                      <Money value={c.spend_usd} precision="unit" />
                    </td>
                  </tr>
                ))}
              </tbody>
              <tfoot>
                <tr className="font-medium">
                  <td colSpan={3} className="px-5 pt-2">
                    Total
                  </td>
                  <td className="px-5 pt-2 text-right">
                    <Money value={totalCost} precision="unit" />
                  </td>
                </tr>
              </tfoot>
            </table>
          )}
        </SectionCard>
      </div>

      <div className="flex min-w-0 flex-col gap-4">
        <SectionCard title="Contacts" description={contacts.length ? pluralize(contacts.length, "contact point") : undefined}>
          {contacts.length === 0 ? (
            <p className="text-sm text-muted-foreground">None found yet.</p>
          ) : (
            <ul className="flex flex-col gap-3">
              {contacts.map((c) => (
                <ContactRow key={c.id} contact={c} orgDomain={org.website_domain} personName={c.person_id ? (people.get(c.person_id)?.full_name ?? null) : null} lang={lang} />
              ))}
            </ul>
          )}
        </SectionCard>

        <SectionCard title="Social profiles">
          {socials.length === 0 ? (
            <p className="text-sm text-muted-foreground">No Facebook or Instagram profile matched.</p>
          ) : (
            <ul className="flex flex-col gap-3">
              {socials.map((s) => {
                const Icon = SOCIAL_ICON[s.platform]
                return (
                  <li key={s.id} className="flex flex-col gap-1 text-sm">
                    <span className="flex min-w-0 items-center gap-2">
                      <Icon className="size-4 shrink-0 text-muted-foreground" />
                      {s.url ? (
                        <ExternalLink href={s.url}>
                          <Mono>@{s.handle}</Mono>
                        </ExternalLink>
                      ) : (
                        <Mono>@{s.handle}</Mono>
                      )}
                      <span className="sr-only">on {SOCIAL_LABEL[s.platform]}</span>
                    </span>
                    <span className="flex flex-wrap gap-x-3 pl-6 text-xs text-muted-foreground">
                      {s.followers !== null && (
                        <span>
                          <Num value={s.followers} compact /> followers
                        </span>
                      )}
                      {s.last_post_at && (
                        <span>
                          last post <RelativeTime date={s.last_post_at} />
                        </span>
                      )}
                      {s.match_method && (
                        <span>
                          matched by {s.match_method.replace(/_/g, " ")}
                          {s.match_score !== null && ` (${formatPercent(s.match_score)})`}
                        </span>
                      )}
                    </span>
                  </li>
                )
              })}
            </ul>
          )}
        </SectionCard>

        <SectionCard title="Location">
          <Dl
            items={[
              ["Address", org.address ? <span lang={lang}>{org.address}</span> : "—"],
              ["City", org.city ? <span lang={lang}>{org.city}</span> : "—"],
              ["Municipality", org.municipality ? <span lang={lang}>{org.municipality}</span> : "—"],
              [
                "Coordinates",
                org.lat !== null && org.lng !== null ? (
                  <span className="flex flex-wrap items-center gap-1">
                    <Mono>
                      {org.lat.toFixed(5)}, {org.lng.toFixed(5)}
                    </Mono>
                    <CopyButton value={`${org.lat}, ${org.lng}`} label="Copy coordinates" />
                    <ExternalLink href={`https://www.openstreetmap.org/?mlat=${org.lat}&mlon=${org.lng}#map=17/${org.lat}/${org.lng}`} className="text-xs">
                      Map
                    </ExternalLink>
                  </span>
                ) : (
                  "—"
                ),
              ],
              ["Phone", org.phones_e164.length ? <span className="flex flex-col">{org.phones_e164.map((p) => <Mono key={p}>{p}</Mono>)}</span> : "—"],
            ]}
          />
        </SectionCard>

        <SectionCard title="Details">
          <Dl
            items={[
              ["Type", org.icp_types.map(icpLabel).join(", ") || "—"],
              ["Class", org.icp_class ? ICP_CLASS_LABEL[org.icp_class] : "—"],
              ["Legal form", org.legal_form ? <span lang={lang}>{org.legal_form}</span> : "—"],
              ["NACE", org.nace.length ? <span className="flex flex-wrap gap-1">{org.nace.map((n) => <Mono key={n}>{n}</Mono>)}</span> : "—"],
              ["Script", org.script ? SCRIPT_LABEL[org.script] : "—"],
              ["Kind", org.org_kind === "location" ? "Location (branch)" : "Legal entity"],
              ["Lifecycle", <span key="l" className="capitalize">{org.status}</span>],
              ["First seen", <RelativeTime key="f" date={org.first_seen} />],
              ["Refreshed", <RelativeTime key="r" date={org.refreshed_at} />],
            ]}
          />
        </SectionCard>

        <SectionCard title="Campaigns" description={memberships.length ? pluralize(memberships.length, "membership") : undefined}>
          {memberships.length === 0 ? (
            <p className="text-sm text-muted-foreground">Not part of any campaign.</p>
          ) : (
            <ul className="flex flex-col gap-2">
              {memberships.map((m) => (
                <li key={m.id}>
                  <Link
                    href={`/organizations/${org.id}?campaign=${m.campaign_id}`}
                    aria-current={co?.id === m.id ? "true" : undefined}
                    className={cn(
                      "flex flex-col gap-1 rounded-lg border px-3 py-2 text-sm outline-none hover:bg-accent focus-visible:ring-[3px] focus-visible:ring-ring/50",
                      co?.id === m.id && "border-brand/40 bg-brand-soft/40",
                    )}
                  >
                    <span className="truncate font-medium">{m.campaign_name}</span>
                    <span className="flex flex-wrap items-center gap-2">
                      <StatusBadge kind="org" status={m.status} variant="plain" size="sm" />
                      {m.verdict && <StatusBadge kind="verdict" status={m.verdict} size="sm" />}
                      <Money value={m.cost_usd} precision="unit" className="ml-auto text-xs text-muted-foreground" />
                    </span>
                  </Link>
                </li>
              ))}
            </ul>
          )}
        </SectionCard>
      </div>
    </div>
  )
}

export function StageTimeline({ events }: { events: StageEvent[] }) {
  return (
    <ol className="relative flex flex-col">
      {events.map((e, i) => {
        const meta = ORG_STATUS_META[e.status]
        const Icon = meta.icon
        const last = i === events.length - 1
        return (
          <li key={`${e.at}-${i}`} className="relative flex gap-3 pb-4 last:pb-0">
            {!last && <span aria-hidden className="absolute top-7 bottom-0 left-[13px] w-px bg-border" />}
            <span className={cn("relative z-10 flex size-7 shrink-0 items-center justify-center rounded-full border bg-card", last && "border-brand/40")}>
              <Icon aria-hidden className={cn("size-3.5", TONE_ICON_CLASS[meta.tone], meta.spinning && last && "motion-safe:animate-spin")} />
            </span>
            <div className="flex min-w-0 flex-1 flex-col gap-0.5 pt-0.5">
              <div className="flex flex-wrap items-baseline justify-between gap-x-3">
                <span className="text-sm font-medium">{e.label}</span>
                <RelativeTime date={e.at} className="text-xs text-muted-foreground" />
              </div>
              <div className="flex flex-wrap items-center gap-x-3 gap-y-0.5 text-xs text-muted-foreground">
                <span className="sr-only">Status: {meta.label}.</span>
                {e.detail && <span className="min-w-0 break-words">{e.detail}</span>}
                {e.provider && <Mono className="text-xs">{e.provider}</Mono>}
                {e.cost_usd !== undefined && <Money value={e.cost_usd} precision="unit" />}
              </div>
            </div>
          </li>
        )
      })}
    </ol>
  )
}

function ContactRow({ contact: c, orgDomain, personName, lang }: { contact: ContactPoint; orgDomain: string | null; personName: string | null; lang: string }) {
  const meta = CONTACT_CHANNEL_META[c.channel]
  const Icon = meta.icon
  const isLink = c.channel === "linkedin" || c.channel === "form" || c.channel === "fb_inbox" || c.channel === "ig_dm"
  return (
    <li className="flex flex-col gap-1">
      <span className="flex min-w-0 items-center gap-2">
        <Icon aria-hidden className="size-4 shrink-0 text-muted-foreground" />
        <span className="sr-only">{meta.label}:</span>
        {isLink ? (
          <ExternalLink href={c.value} className="text-sm">
            {meta.label}
          </ExternalLink>
        ) : (
          <Mono truncate title={c.value}>
            {c.value}
          </Mono>
        )}
        {!isLink && <CopyButton value={c.value} label={c.channel === "email" ? "Copy email" : "Copy phone number"} />}
        {c.tier && <TierBadge tier={c.tier} size="sm" className="ml-auto" />}
      </span>
      <span className="flex flex-wrap items-center gap-x-2 gap-y-0.5 pl-6 text-xs text-muted-foreground">
        {c.channel === "email" && <VerifyStatusLabel status={c.verify_status} compact />}
        {c.email_class && <span>{EMAIL_CLASS_LABEL[c.email_class]}</span>}
        {personName && (
          <span lang={lang} className="truncate">
            {personName}
          </span>
        )}
        <span>{provenanceLabel(c.provenance, { sourceUrl: c.source_url, orgDomain })}</span>
      </span>
    </li>
  )
}

/* -------------------------------------------------------------------------------------------- */
/* Evidence                                                                                      */
/* -------------------------------------------------------------------------------------------- */

export function EvidencePanel({ detail, verdicts }: { detail: OrgDetail; verdicts: OrgVerdictEntry[] }) {
  const lang = countryLang(detail.org.country, detail.org.script)
  if (verdicts.length === 0) {
    const status = detail.campaign_org?.status
    return (
      <EmptyState
        icon={MessageSquareQuote}
        title="Not qualified yet"
        description={
          status
            ? `This org is “${ORG_STATUS_META[status].label.toLowerCase()}” in ${detail.campaign_org?.campaign_name}. Evidence appears after LLM qualification.`
            : "Add the org to a campaign to qualify it against a condition."
        }
      />
    )
  }
  return (
    <div className="flex flex-col gap-4">
      {verdicts.map(({ verdict: v, campaigns }) => (
        <SectionCard
          key={v.id}
          title={
            <span className="flex flex-wrap items-center gap-2">
              <StatusBadge kind="verdict" status={v.verdict} />
              <span className="text-pretty">{campaigns[0]?.condition_text ?? v.condition_key}</span>
            </span>
          }
          description={
            <span className="flex flex-wrap items-center gap-x-3 gap-y-1">
              <Mono className="text-xs">{v.condition_key}</Mono>
              {campaigns.map((c) => (
                <Link key={c.id} href={`/campaigns/${c.id}`} className="rounded-sm text-brand underline-offset-4 outline-none hover:underline focus-visible:ring-[3px] focus-visible:ring-ring/50">
                  {c.name}
                </Link>
              ))}
            </span>
          }
          actions={v.confidence !== null ? <span className="text-sm text-muted-foreground tabular-nums">{formatPercent(v.confidence)} confidence</span> : undefined}
        >
          <div className="flex flex-col gap-3">
            {v.rationale && <p className="text-sm text-pretty">{v.rationale}</p>}
            <div className="flex flex-wrap items-center gap-1.5">
              {v.evidence_tier && (
                <Badge variant="outline" className="rounded-sm">
                  Evidence tier {v.evidence_tier}
                </Badge>
              )}
              {v.audience.map((a) => (
                <Badge key={`a-${a}`} variant="secondary" className="rounded-sm font-normal">
                  {a.replace(/_/g, " ")}
                </Badge>
              ))}
              {v.event_types.map((t) => (
                <Badge key={`e-${t}`} variant="outline" className="rounded-sm font-normal">
                  {t.replace(/_/g, " ")}
                </Badge>
              ))}
              {v.escalated && (
                <Badge variant="outline" className="rounded-sm">
                  Escalated to a stronger model
                </Badge>
              )}
            </div>
            {v.evidence.length === 0 ? (
              <p className="flex items-center gap-1.5 text-sm text-muted-foreground">
                <CircleAlert aria-hidden className="size-4" />
                No quotes — the model found no relevant text.
              </p>
            ) : (
              <div className="flex flex-col gap-2">
                {[...v.evidence].sort((a, b) => a.rank - b.rank).map((e) => (
                  <EvidenceQuote key={e.id} evidence={e} lang={lang} />
                ))}
              </div>
            )}
            <p className="flex flex-wrap gap-x-4 gap-y-1 text-xs text-muted-foreground">
              {v.last_event_date && (
                <span>
                  Last event <DateText date={v.last_event_date} />
                </span>
              )}
              {v.coverage_months !== null && <span>Covers {formatNumber(v.coverage_months, { maximumFractionDigits: 1 })} months</span>}
              {v.model_id && (
                <span>
                  Model <Mono className="text-xs">{v.model_id}</Mono>
                </span>
              )}
              <span>
                Prompt <Mono className="text-xs">{v.prompt_version}</Mono>
              </span>
              {v.tokens_in !== null && (
                <span className="tabular-nums">
                  {formatNumber(v.tokens_in)} → {formatNumber(v.tokens_out)} tokens
                </span>
              )}
              <span>
                <Money value={v.cost_usd} precision="unit" />
              </span>
              <RelativeTime date={v.created_at} />
            </p>
          </div>
        </SectionCard>
      ))}
    </div>
  )
}

/* -------------------------------------------------------------------------------------------- */
/* Pages crawled                                                                                 */
/* -------------------------------------------------------------------------------------------- */

export function PagesPanel({ detail }: { detail: OrgDetail }) {
  const pages = [...detail.pages].sort((a, b) => b.fetched_at.localeCompare(a.fetched_at))
  if (pages.length === 0) {
    return (
      <EmptyState
        icon={FileText}
        title="No pages crawled"
        description={detail.org.has_own_domain ? "The website hasn't been fetched yet." : "This org has no own website — evidence comes from social profiles and registries."}
      />
    )
  }
  return (
    <div className="overflow-auto rounded-xl border bg-card" style={{ maxHeight: "calc(100svh - 18rem)" }} role="region" aria-label="Pages crawled" tabIndex={0}>
      <table className="w-full min-w-[760px] border-separate border-spacing-0 text-sm">
        <caption className="sr-only">Pages crawled for this organization</caption>
        <thead>
          <tr className="text-xs text-muted-foreground">
            {["URL", "Kind", "HTTP", "Language", "Render", "Text", "Fetched"].map((h, i) => (
              <th key={h} scope="col" className={cn("sticky top-0 z-10 h-10 border-b bg-muted px-3 text-left font-medium first:pl-4 last:pr-4", (i === 2 || i === 5) && "text-right")}>
                {h}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {pages.map((p) => {
            const ok = p.http_status !== null && p.http_status < 400
            return (
              <tr key={p.id} className="hover:bg-muted/40">
                <td className="max-w-[340px] border-b py-2 pr-3 pl-4">
                  <ExternalLink href={p.url_canonical} className="max-w-full text-sm" />
                </td>
                <td className="border-b px-3 py-2">
                  <Badge variant="outline" className="rounded-sm font-normal">
                    {PAGE_KIND_LABEL[p.kind]}
                  </Badge>
                </td>
                <td className="border-b px-3 py-2 text-right">
                  <span className={cn("inline-flex items-center gap-1 tabular-nums", !ok && "text-danger-soft-foreground")}>
                    {!ok && <CircleAlert aria-hidden className="size-3.5" />}
                    {p.http_status ?? "—"}
                  </span>
                </td>
                <td className="border-b px-3 py-2 whitespace-nowrap">
                  {p.lang ? <Mono>{p.lang}</Mono> : "—"}
                  {p.script && <span className="ml-1.5 text-xs text-muted-foreground">{SCRIPT_LABEL[p.script]}</span>}
                </td>
                <td className="border-b px-3 py-2">
                  <Mono className="text-muted-foreground">{p.render_mode}</Mono>
                </td>
                <td className="border-b px-3 py-2 text-right whitespace-nowrap tabular-nums">{p.text_len !== null ? `${formatNumber(p.text_len)} chars` : "—"}</td>
                <td className="border-b py-2 pr-4 pl-3 whitespace-nowrap">
                  <RelativeTime date={p.fetched_at} className="text-muted-foreground" />
                </td>
              </tr>
            )
          })}
        </tbody>
      </table>
    </div>
  )
}

/* -------------------------------------------------------------------------------------------- */
/* People                                                                                        */
/* -------------------------------------------------------------------------------------------- */

export function PeoplePanel({ detail }: { detail: OrgDetail }) {
  const { people, contacts, org } = detail
  if (people.length === 0) {
    return <EmptyState icon={Users} title="No people found" description="Decision-makers are looked up after an org qualifies (website team pages, registries, LinkedIn)." />
  }
  return (
    <div className="overflow-auto rounded-xl border bg-card" style={{ maxHeight: "calc(100svh - 18rem)" }} role="region" aria-label="People" tabIndex={0}>
      <table className="w-full min-w-[880px] border-separate border-spacing-0 text-sm">
        <caption className="sr-only">People at this organization</caption>
        <thead>
          <tr className="text-xs text-muted-foreground">
            {["Name", "Role", "Contacts", "Found via", "LinkedIn", "Last confirmed"].map((h) => (
              <th key={h} scope="col" className="sticky top-0 z-10 h-10 border-b bg-muted px-3 text-left font-medium first:pl-4 last:pr-4">
                {h}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {people.map((p) => {
            const mine = contacts.filter((c) => c.person_id === p.id)
            return (
              <tr key={p.id} className="align-top hover:bg-muted/40">
                <td className="border-b py-2.5 pr-3 pl-4">
                  <span className="block font-medium" lang={langFor(org.country, p.full_name)}>
                    {p.full_name}
                  </span>
                  {p.name_latn && p.name_latn !== p.full_name && <span className="block text-xs text-muted-foreground">{p.name_latn}</span>}
                </td>
                <td className="border-b px-3 py-2.5">
                  {p.role_raw && (
                    <span className="block" lang={langFor(org.country, p.role_raw)}>
                      {p.role_raw}
                    </span>
                  )}
                  <span className="mt-0.5 flex flex-wrap items-center gap-1">
                    {p.persona_key && (
                      <Badge variant="outline" className="h-4 rounded-sm px-1 text-[10px] text-muted-foreground">
                        {personaLabel(p.persona_key)}
                      </Badge>
                    )}
                    {p.role_tier && (
                      <Badge variant="secondary" className="h-4 rounded-sm px-1 text-[10px]" title="Role tier: T1 decides, T2 influences, T3 other staff">
                        {p.role_tier}
                      </Badge>
                    )}
                  </span>
                </td>
                <td className="border-b px-3 py-2.5">
                  {mine.length === 0 ? (
                    <span className="text-muted-foreground">—</span>
                  ) : (
                    <ul className="flex flex-col gap-1">
                      {mine.map((c) => (
                        <li key={c.id} className="flex min-w-0 items-center gap-1.5">
                          {c.tier && <TierBadge tier={c.tier} size="sm" tooltip={false} />}
                          <Mono truncate title={c.value} className="max-w-[24ch]">
                            {c.channel === "linkedin" ? "LinkedIn" : c.value}
                          </Mono>
                          {c.channel === "email" && <VerifyStatusLabel status={c.verify_status} compact tooltip={false} />}
                        </li>
                      ))}
                    </ul>
                  )}
                </td>
                <td className="border-b px-3 py-2.5">
                  <span className="block">{PERSON_SOURCE_LABEL[p.source_type]}</span>
                  {p.source_url && <ExternalLink href={p.source_url} className="max-w-[26ch] text-xs" />}
                </td>
                <td className="border-b px-3 py-2.5">
                  {p.linkedin_url ? (
                    <a
                      href={p.linkedin_url}
                      target="_blank"
                      rel="noopener noreferrer nofollow"
                      className="inline-flex size-7 items-center justify-center rounded-md text-muted-foreground outline-none hover:bg-accent hover:text-foreground focus-visible:ring-[3px] focus-visible:ring-ring/50"
                    >
                      <LinkedInIcon />
                      <span className="sr-only">LinkedIn profile of {p.full_name} (opens in a new tab)</span>
                    </a>
                  ) : (
                    <span className="text-muted-foreground">—</span>
                  )}
                </td>
                <td className="border-b py-2.5 pr-4 pl-3 whitespace-nowrap">
                  <RelativeTime date={p.last_confirmed ?? p.first_seen} className="text-muted-foreground" />
                  {p.stale_flag && (
                    <span className="mt-0.5 flex items-center gap-1 text-xs text-warning-soft-foreground">
                      <CircleAlert aria-hidden className="size-3.5" />
                      May be stale
                    </span>
                  )}
                </td>
              </tr>
            )
          })}
        </tbody>
      </table>
    </div>
  )
}

/* -------------------------------------------------------------------------------------------- */
/* Sources (provenance)                                                                          */
/* -------------------------------------------------------------------------------------------- */

export function SourcesPanel({ detail }: { detail: OrgDetail }) {
  const { org, identifiers, socials, people, contacts, pages } = detail
  const country = getCountry(org.country)
  const sources = deriveSources(identifiers, { hasOwnDomain: org.has_own_domain, socials })
  const lastFetch = pages.map((p) => p.fetched_at).sort().at(-1)
  const personSources = countBy(people.map((p) => PERSON_SOURCE_LABEL[p.source_type]))
  const contactSources = countBy(contacts.map((c) => provenanceLabel(c.provenance, { sourceUrl: c.source_url, orgDomain: org.website_domain })))

  return (
    <div className="grid gap-4 lg:grid-cols-2">
      <SectionCard title="Discovered via" description="Where this record came from before any crawling">
        <div className="flex flex-col gap-4">
          <div className="flex flex-wrap gap-1.5">
            {sources.map((s) => {
              const meta = SOURCE_META[s]
              const Icon = meta.icon
              return (
                <span key={s} className="inline-flex items-center gap-1.5 rounded-md border px-2 py-1 text-xs font-medium">
                  <Icon aria-hidden className="size-3.5 text-muted-foreground" />
                  {meta.label}
                  <span className="font-normal text-muted-foreground">· {meta.description}</span>
                </span>
              )
            })}
          </div>
          {identifiers.length === 0 ? (
            <p className="text-sm text-muted-foreground">No external identifiers recorded.</p>
          ) : (
            <ul className="flex flex-col divide-y rounded-lg border">
              {identifiers.map((id) => {
                const meta = identifierMeta(id.scheme)
                const url = identifierUrl(id)
                const SrcIcon = SOURCE_META[meta.source].icon
                return (
                  <li key={`${id.scheme}-${id.value}`} className="flex items-center gap-3 px-3 py-2">
                    <SrcIcon aria-hidden className="size-4 shrink-0 text-muted-foreground" />
                    <span className="flex min-w-0 flex-1 flex-col">
                      <span className="text-sm font-medium">{meta.label}</span>
                      <span className="text-xs text-muted-foreground">{meta.description}</span>
                    </span>
                    <Mono>{id.value}</Mono>
                    <CopyButton value={id.value} label={`Copy ${meta.label}`} />
                    {url && (
                      <ExternalLink href={url} showIcon className="text-xs">
                        <span className="sr-only">Open {meta.label}</span>
                      </ExternalLink>
                    )}
                  </li>
                )
              })}
            </ul>
          )}
          <p className="text-xs text-muted-foreground">
            {country.flag} {country.name} registries: {country.registries.join(" · ")}
          </p>
        </div>
      </SectionCard>

      <SectionCard title="Website & social" description="Channels crawled for evidence">
        <Dl
          items={[
            [
              "Website",
              org.website_url ? (
                <span className="flex flex-col gap-0.5">
                  <ExternalLink href={org.website_url} />
                  <span className="text-xs text-muted-foreground">{org.has_own_domain ? "Own domain" : "Hosted on a third-party platform"}</span>
                </span>
              ) : (
                <span className="text-muted-foreground">No website</span>
              ),
            ],
            [
              "Pages crawled",
              <span key="p" className="flex items-center gap-1.5">
                <Globe aria-hidden className="size-3.5 text-muted-foreground" />
                {pluralize(pages.length, "page")}
                {lastFetch && (
                  <span className="text-muted-foreground">
                    · last <RelativeTime date={lastFetch} />
                  </span>
                )}
              </span>,
            ],
            ...socials.map(
              (s): [string, React.ReactNode] => [
                SOCIAL_LABEL[s.platform],
                <span key={s.id} className="flex flex-col gap-0.5">
                  {s.url ? (
                    <ExternalLink href={s.url}>
                      <Mono>@{s.handle}</Mono>
                    </ExternalLink>
                  ) : (
                    <Mono>@{s.handle}</Mono>
                  )}
                  <span className="text-xs text-muted-foreground">
                    {s.match_method ? `Matched by ${s.match_method.replace(/_/g, " ")}` : "Match method unknown"}
                    {s.match_score !== null && ` · ${formatPercent(s.match_score)} match`}
                    {s.fetched_at && (
                      <>
                        {" "}
                        · fetched <RelativeTime date={s.fetched_at} />
                      </>
                    )}
                  </span>
                </span>,
              ],
            ),
          ]}
        />
      </SectionCard>

      <SectionCard title="People & contacts" description="Provenance of every person and contact point">
        {people.length === 0 && contacts.length === 0 ? (
          <p className="text-sm text-muted-foreground">Nothing found yet.</p>
        ) : (
          <div className="grid gap-4 sm:grid-cols-2">
            <ProvenanceList title="People found via" entries={personSources} />
            <ProvenanceList title="Contacts from" entries={contactSources} />
          </div>
        )}
      </SectionCard>

      <SectionCard title="Record">
        <Dl
          items={[
            ["Org ID", <span key="id" className="flex items-center gap-1"><Mono truncate>{org.id}</Mono><CopyButton value={org.id} label="Copy org ID" /></span>],
            ["First seen", <DateText key="f" date={org.first_seen} withTime />],
            ["Refreshed", <DateText key="r" date={org.refreshed_at} withTime />],
            ["Last updated", <RelativeTime key="u" date={org.updated_at} />],
          ]}
        />
      </SectionCard>
    </div>
  )
}

function countBy(values: string[]): [string, number][] {
  const m = new Map<string, number>()
  for (const v of values) m.set(v, (m.get(v) ?? 0) + 1)
  return [...m.entries()].sort((a, b) => b[1] - a[1])
}

function ProvenanceList({ title, entries }: { title: string; entries: [string, number][] }) {
  return (
    <div className="flex flex-col gap-2">
      <h3 className="text-label">{title}</h3>
      {entries.length === 0 ? (
        <p className="text-sm text-muted-foreground">—</p>
      ) : (
        <ul className="flex flex-col gap-1.5 text-sm">
          {entries.map(([label, n]) => (
            <li key={label} className="flex items-center justify-between gap-3">
              <span className="min-w-0 truncate">{label}</span>
              <span className="text-muted-foreground tabular-nums">{formatNumber(n)}</span>
            </li>
          ))}
        </ul>
      )}
    </div>
  )
}
