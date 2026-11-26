import { CircleAlert, CircleCheck, FileCode2, History, Lightbulb } from "lucide-react"
import type { Metadata } from "next"
import Link from "next/link"

import { EmptyState } from "@/components/app/empty-state"
import { DateText, RelativeTime } from "@/components/app/format"
import { Mono } from "@/components/app/mono"
import { SectionCard } from "@/components/app/section-card"
import { StatusBadge } from "@/components/app/status-badge"
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert"
import { countryLang } from "@/lib/countries"
import { getDataSource, loadCampaign } from "@/lib/data"
import { formatNumber, formatPercent, formatUsd } from "@/lib/format"
import { ICPS, icpLabel } from "@/lib/seed/icps"
import { detectScript } from "@/lib/translit"
import type { CampaignSpec, CountryCode, IcpKey, LexiconTerms, ModelRoute, PersonaKey, Verdict } from "@/lib/types"
import { cn } from "@/lib/utils"

import { one, type SearchParams } from "../_lib/params"

export const metadata: Metadata = { title: "Campaign spec" }

const SCRIPT_LABEL = { Cyrl: "Cyrillic", Latn: "Latin", Grek: "Greek", mixed: "Mixed" } as const
const ROLE_LABEL: Record<keyof LexiconTerms, { label: string; hint: string }> = {
  aud: { label: "Audience", hint: "Who the activity is for" },
  act: { label: "Activity", hint: "What happens" },
  strong: { label: "Strong phrases", hint: "Phrases that pass the prefilter on their own" },
  neg: { label: "Negative", hint: "Collision terms that don't count" },
}
const ICP_CLASS_LABEL = { public: "Public institution", ngo_club: "NGO / club", private: "Private business", mixed: "Public and private" } as const
const ROLE_TIER_LABEL = { T1: "Decision-maker", T2: "Influencer", T3: "Staff" } as const

export default async function CampaignSpecPage({ params, searchParams }: { params: Promise<{ id: string }>; searchParams: SearchParams }) {
  const [{ id }, sp] = await Promise.all([params, searchParams])
  const ds = getDataSource()
  const requested = Number(one(sp.v))
  const [campaign, spec, models] = await Promise.all([
    loadCampaign(id),
    ds.getCampaignSpec(id, Number.isInteger(requested) && requested > 0 ? requested : undefined),
    ds.listModelRoutes().catch(() => [] as ModelRoute[]),
  ])
  if (!campaign) return null
  if (!spec) {
    return (
      <EmptyState
        icon={FileCode2}
        title={requested ? `Spec v${requested} doesn't exist` : "No spec compiled yet"}
        description="The compiled spec (ICP mapping, lexicon, rubric and personas) appears once the campaign is compiled."
        action={
          requested ? (
            <Link href={`/campaigns/${id}/spec`} className="text-sm font-medium text-brand underline-offset-4 hover:underline">
              View the latest spec
            </Link>
          ) : undefined
        }
      />
    )
  }
  const latest = campaign.current_spec_version ?? spec.version
  const versions = (
    await Promise.all(Array.from({ length: Math.max(latest, spec.version) }, (_, i) => (i + 1 === spec.version ? Promise.resolve(spec) : ds.getCampaignSpec(id, i + 1))))
  ).filter((v): v is CampaignSpec => v !== null)
  const country = campaign.country

  return (
    <div className="flex flex-col gap-4">
      <h2 className="sr-only">Compiled spec v{spec.version}</h2>
      {spec.version !== latest && (
        <Alert>
          <History aria-hidden />
          <AlertTitle>You&apos;re viewing spec v{spec.version}</AlertTitle>
          <AlertDescription>
            <span>
              The run uses v{latest}.{" "}
              <Link href={`/campaigns/${id}/spec`} className="font-medium text-brand underline-offset-4 hover:underline">
                View the current spec
              </Link>
            </span>
          </AlertDescription>
        </Alert>
      )}
      <div className="grid gap-4 lg:grid-cols-3">
        <div className="flex min-w-0 flex-col gap-4 lg:col-span-2">
          <RubricCard spec={spec} country={country} />
          <LexiconCard spec={spec} country={country} />
          <IcpCard spec={spec} country={country} />
          <PersonaCard spec={spec} country={country} />
          <ModelsCard models={models} />
          <SignalsCard spec={spec} country={country} />
        </div>
        <aside className="flex min-w-0 flex-col gap-4" aria-label="Spec versions and feasibility">
          <VersionsCard id={id} versions={versions} current={spec.version} latest={latest} />
          <FeasibilityCard spec={spec} />
        </aside>
      </div>
    </div>
  )
}

/* Pieces ------------------------------------------------------------------------------------ */

function Chip({ children, lang, mono, className, title }: { children: React.ReactNode; lang?: string; mono?: boolean; className?: string; title?: string }) {
  return (
    <span lang={lang} title={title} className={cn("inline-flex items-center rounded-md border bg-muted/40 px-1.5 py-0.5 text-xs", mono && "font-mono text-[11px]", className)}>
      {children}
    </span>
  )
}

function Term({ term, lang }: { term: string; lang?: string }) {
  const anchored = term.endsWith("$")
  const text = anchored ? term.slice(0, -1) : term
  return (
    <Chip lang={lang} title={anchored ? `“${text}” as a whole word ending` : undefined}>
      {text}
      {anchored && (
        <span aria-label="word ending" className="ml-0.5 font-mono text-muted-foreground">
          $
        </span>
      )}
    </Chip>
  )
}

function langFor(country: CountryCode, text: string): string | undefined {
  const s = detectScript(text)
  if (s === "Grek") return "el"
  return s ? countryLang(country, s === "mixed" ? null : s) : undefined
}

function RubricCard({ spec, country }: { spec: CampaignSpec; country: CountryCode }) {
  const r = spec.rubric
  const lists: { title: string; verdict: Verdict; items: string[] }[] = [
    { title: "Yes requires", verdict: "yes", items: r.yes_requires },
    { title: "No requires", verdict: "no", items: r.no_requires },
    { title: "Uncertain when", verdict: "uncertain", items: r.uncertain_when },
  ]
  return (
    <SectionCard title="Qualification rubric" description="What the LLM must see, verbatim, before it may say yes.">
      <div className="flex flex-col gap-5">
        <blockquote className="border-l-2 border-brand/50 pl-3 text-[15px] leading-6 text-pretty">
          {r.condition_text}
          <span className="mt-1 block text-sm text-muted-foreground">Evidence must be from the last {r.recency_months} months.</span>
        </blockquote>
        <div className="grid gap-4 md:grid-cols-3">
          {lists.map((l) => (
            <div key={l.title} className="flex flex-col gap-2">
              <h4 className="flex items-center gap-2 text-sm font-medium">
                <StatusBadge kind="verdict" status={l.verdict} variant="plain" size="sm" />
                <span className="text-muted-foreground">{l.title.split(" ").slice(1).join(" ")}</span>
              </h4>
              <ul className="flex list-disc flex-col gap-1.5 pl-4 text-sm text-pretty marker:text-muted-foreground">
                {l.items.map((it) => (
                  <li key={it}>{it}</li>
                ))}
              </ul>
            </div>
          ))}
        </div>
        {r.examples.length > 0 && (
          <div className="flex flex-col gap-2">
            <h4 className="text-label">Worked examples</h4>
            <ul className="flex flex-col gap-2">
              {r.examples.map((ex, i) => (
                <li key={i} className="grid gap-2 rounded-lg border p-3 md:grid-cols-[auto_minmax(0,1fr)_minmax(0,1fr)] md:items-start md:gap-4">
                  <StatusBadge kind="verdict" status={ex.label} size="sm" />
                  <p lang={langFor(country, ex.text)} className="text-sm text-pretty">
                    “{ex.text}”
                  </p>
                  <p lang="en" className="text-sm text-pretty text-muted-foreground md:border-l md:pl-4">
                    <span className="sr-only">English: </span>
                    {ex.text_en}
                  </p>
                </li>
              ))}
            </ul>
          </div>
        )}
      </div>
    </SectionCard>
  )
}

function LexiconCard({ spec, country }: { spec: CampaignSpec; country: CountryCode }) {
  const lx = spec.lexicon
  const shown = (Object.keys(ROLE_LABEL) as (keyof LexiconTerms)[]).reduce((s, k) => s + lx.terms[k].length, 0)
  return (
    <SectionCard
      title="Prefilter lexicon"
      description={
        <>
          <Mono>{lx.key}</Mono> v{lx.version} · terms within a {lx.window_tokens}-token window · showing {formatNumber(shown)} of {formatNumber(lx.term_count)} terms
        </>
      }
    >
      <div className="flex flex-col gap-4">
        <p className="text-sm text-pretty text-muted-foreground">{lx.description}</p>
        <div className="flex flex-wrap items-center gap-1.5">
          <span className="text-label mr-1">Groups</span>
          {lx.groups.map((g) => (
            <Chip key={g} mono>
              {g}
            </Chip>
          ))}
        </div>
        <div className="flex flex-col divide-y rounded-lg border">
          {(Object.keys(ROLE_LABEL) as (keyof LexiconTerms)[]).map((role) => {
            const byScript = new Map<string, string[]>()
            for (const t of lx.terms[role]) {
              const s = detectScript(t.replace(/\$$/, "")) ?? "Latn"
              byScript.set(s, [...(byScript.get(s) ?? []), t])
            }
            const order = ["Cyrl", "Grek", "Latn", "mixed"].filter((s) => byScript.has(s))
            return (
              <div key={role} className="grid gap-3 p-3 md:grid-cols-[9rem_minmax(0,1fr)]">
                <div className="flex flex-col">
                  <span className="text-sm font-medium">{ROLE_LABEL[role].label}</span>
                  <span className="text-xs text-muted-foreground">{ROLE_LABEL[role].hint}</span>
                </div>
                <div className="flex flex-col gap-2">
                  {order.length === 0 && <span className="text-sm text-muted-foreground">No terms</span>}
                  {order.map((s) => (
                    <div key={s} className="flex flex-wrap items-center gap-1">
                      <span className="w-16 shrink-0 text-xs text-muted-foreground">{SCRIPT_LABEL[s as keyof typeof SCRIPT_LABEL]}</span>
                      {byScript.get(s)!.map((t) => (
                        <Term key={t} term={t} lang={s === "Grek" ? "el" : s === "Cyrl" ? countryLang(country, "Cyrl") : undefined} />
                      ))}
                    </div>
                  ))}
                </div>
              </div>
            )
          })}
        </div>
      </div>
    </SectionCard>
  )
}

function IcpCard({ spec, country }: { spec: CampaignSpec; country: CountryCode }) {
  const entries = Object.entries(spec.icp_mapping) as [IcpKey, NonNullable<CampaignSpec["icp_mapping"][IcpKey]>][]
  return (
    <SectionCard title="Organization types" description="How each type is found: activity codes, map tags, categories and name terms.">
      <div className="flex flex-col divide-y rounded-lg border">
        {entries.map(([key, m]) => {
          const categories = [...new Set([...m.dataforseo_categories, ...m.overture_categories])]
          return (
            <div key={key} className="flex flex-col gap-2.5 p-3">
              <div className="flex flex-wrap items-baseline justify-between gap-2">
                <span className="text-sm font-medium">{m.label}</span>
                <span className="text-xs text-muted-foreground">{ICP_CLASS_LABEL[ICPS.find((i) => i.key === key)?.icp_class ?? "mixed"]}</span>
              </div>
              <dl className="grid gap-x-4 gap-y-2 text-sm md:grid-cols-[8rem_minmax(0,1fr)]">
                <Row term="NACE">
                  {m.nace.map((n) => (
                    <Chip key={n} mono>
                      {n}
                    </Chip>
                  ))}
                </Row>
                <Row term="OSM tags">
                  {m.osm_tags.map((t) => (
                    <Chip key={t} mono>
                      {t}
                    </Chip>
                  ))}
                </Row>
                <Row term="Map categories">
                  {categories.map((t) => (
                    <Chip key={t} mono>
                      {t}
                    </Chip>
                  ))}
                </Row>
                <Row term="Name terms">
                  {m.name_terms.map((t) => (
                    <Chip key={t} lang={langFor(country, t)}>
                      {t}
                    </Chip>
                  ))}
                </Row>
                {m.registry_selectors.length > 0 && (
                  <Row term="Registries">
                    <ul className="flex flex-col gap-0.5 text-sm">
                      {m.registry_selectors.map((r) => (
                        <li key={r}>{r}</li>
                      ))}
                    </ul>
                  </Row>
                )}
              </dl>
            </div>
          )
        })}
      </div>
    </SectionCard>
  )
}

function Row({ term, children }: { term: string; children: React.ReactNode }) {
  return (
    <>
      <dt className="text-muted-foreground">{term}</dt>
      <dd className="flex min-w-0 flex-wrap gap-1">{children}</dd>
    </>
  )
}

function PersonaCard({ spec, country }: { spec: CampaignSpec; country: CountryCode }) {
  const entries = Object.entries(spec.persona_map) as [PersonaKey, NonNullable<CampaignSpec["persona_map"][PersonaKey]>][]
  return (
    <SectionCard title="Target personas" description="Job titles the people search matches, in the local language.">
      {entries.length === 0 ? (
        <p className="text-sm text-muted-foreground">No personas in this spec.</p>
      ) : (
        <ul className="flex flex-col divide-y rounded-lg border">
          {entries.map(([key, p]) => (
            <li key={key} className="grid gap-2 p-3 md:grid-cols-[12rem_minmax(0,1fr)]">
              <div className="flex flex-col">
                <span className="text-sm font-medium">{p.label}</span>
                <span className="text-xs text-muted-foreground">
                  {p.tier} · {ROLE_TIER_LABEL[p.tier]}
                </span>
              </div>
              <div className="flex flex-wrap gap-1">
                {p.titles.map((t) => (
                  <Chip key={t} lang={langFor(country, t)}>
                    {t}
                  </Chip>
                ))}
              </div>
            </li>
          ))}
        </ul>
      )}
    </SectionCard>
  )
}

function ModelsCard({ models }: { models: ModelRoute[] }) {
  const sorted = [...models].sort((a, b) => a.purpose.localeCompare(b.purpose) || a.rank - b.rank)
  return (
    <SectionCard
      title="Model routes"
      description="LLM routing used by compile, qualification and people extraction (workspace-wide)."
      actions={
        <Link href="/settings/models" className="text-sm font-medium text-brand underline-offset-4 hover:underline">
          Edit in settings
        </Link>
      }
      contentClassName="px-0"
    >
      {sorted.length === 0 ? (
        <p className="px-5 text-sm text-muted-foreground">Model routes are unavailable.</p>
      ) : (
        <div className="overflow-x-auto" role="region" aria-label="Model routes" tabIndex={0}>
          <table className="w-full min-w-[720px] text-sm">
            <caption className="sr-only">Model routes by purpose and fallback rank</caption>
            <thead>
              <tr className="border-y bg-muted/40 text-xs text-muted-foreground">
                <th scope="col" className="h-9 px-5 text-left font-medium">Purpose</th>
                <th scope="col" className="h-9 px-3 text-left font-medium">Model</th>
                <th scope="col" className="h-9 px-3 text-left font-medium">Reasoning</th>
                <th scope="col" className="h-9 px-3 text-right font-medium whitespace-nowrap">Input / M tok</th>
                <th scope="col" className="h-9 px-3 text-right font-medium whitespace-nowrap">Output / M tok</th>
                <th scope="col" className="h-9 px-5 text-left font-medium">Prompt</th>
              </tr>
            </thead>
            <tbody>
              {sorted.map((m) => (
                <tr key={m.id} className={cn("border-b last:border-b-0", !m.enabled && "text-muted-foreground")}>
                  <td className="h-10 px-5 whitespace-nowrap">
                    <span className="font-medium">{m.purpose.replaceAll("_", " ")}</span>
                    <span className="ml-2 text-xs text-muted-foreground">{m.rank === 0 ? "primary" : `fallback ${m.rank}`}</span>
                  </td>
                  <td className="h-10 px-3 whitespace-nowrap">
                    <Mono>{m.model_id}</Mono>
                    <span className="ml-2 text-xs text-muted-foreground">{m.endpoint.replace("_", " ")}</span>
                    {!m.enabled && <span className="ml-2 text-xs">(disabled)</span>}
                  </td>
                  <td className="h-10 px-3 capitalize">{m.reasoning}</td>
                  <td className="h-10 px-3 text-right whitespace-nowrap tabular-nums">{m.price_in_per_mtok != null ? formatUsd(m.price_in_per_mtok) : "—"}</td>
                  <td className="h-10 px-3 text-right whitespace-nowrap tabular-nums">{m.price_out_per_mtok != null ? formatUsd(m.price_out_per_mtok) : "—"}</td>
                  <td className="h-10 px-5">
                    <Mono>{m.prompt_version ?? "—"}</Mono>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </SectionCard>
  )
}

function SignalsCard({ spec, country }: { spec: CampaignSpec; country: CountryCode }) {
  const priors = Object.entries(spec.prior_weights)
  return (
    <SectionCard title="Signal queries and priors" description="Search queries that rescue orgs without a usable website, and per-type prior weights.">
      <div className="grid gap-4 md:grid-cols-[minmax(0,2fr)_minmax(0,1fr)]">
        <ul className="flex flex-col gap-1.5">
          {spec.signal_queries.map((q) => (
            <li key={q} lang={langFor(country, q)} className="rounded-md border bg-muted/30 px-2 py-1 font-mono text-xs break-all">
              {q}
            </li>
          ))}
        </ul>
        <dl className="flex flex-col gap-1.5 text-sm">
          {priors.map(([k, v]) => (
            <div key={k} className="flex items-baseline justify-between gap-3">
              <dt className="text-muted-foreground">{icpLabel(k as IcpKey)}</dt>
              <dd className="tabular-nums">{formatNumber(v, { maximumFractionDigits: 2 })}</dd>
            </div>
          ))}
        </dl>
      </div>
    </SectionCard>
  )
}

function VersionsCard({ id, versions, current, latest }: { id: string; versions: CampaignSpec[]; current: number; latest: number }) {
  return (
    <SectionCard title="Version history" description={`${versions.length} compiled ${versions.length === 1 ? "version" : "versions"}`}>
      <ol className="flex flex-col gap-1" aria-label="Spec versions">
        {[...versions].reverse().map((v) => {
          const active = v.version === current
          return (
            <li key={v.version}>
              <Link
                href={v.version === latest ? `/campaigns/${id}/spec` : `/campaigns/${id}/spec?v=${v.version}`}
                aria-current={active ? "page" : undefined}
                className={cn(
                  "flex flex-col gap-0.5 rounded-md border border-transparent px-3 py-2 outline-none hover:bg-accent focus-visible:ring-[3px] focus-visible:ring-ring/50",
                  active && "border-border bg-muted/50",
                )}
              >
                <span className="flex items-center justify-between gap-2">
                  <span className="text-sm font-medium">
                    v{v.version}
                    {v.version === latest && <span className="ml-2 text-xs font-normal text-muted-foreground">current</span>}
                  </span>
                  {v.approved_at ? (
                    <span className="inline-flex items-center gap-1 text-xs text-success-soft-foreground">
                      <CircleCheck aria-hidden className="size-3.5" /> Approved
                    </span>
                  ) : (
                    <span className="text-xs text-muted-foreground">Not approved</span>
                  )}
                </span>
                <span className="text-xs text-muted-foreground">
                  Compiled <RelativeTime date={v.created_at} tooltip={false} />
                  {v.compiled_by && (
                    <>
                      {" "}
                      by <Mono className="text-[11px]">{v.compiled_by.replace(/^openrouter:/, "")}</Mono>
                    </>
                  )}
                </span>
                {v.approved_at && (
                  <span className="text-xs text-muted-foreground">
                    Approved {v.approved_by ? `by ${v.approved_by} ` : ""}on <DateText date={v.approved_at} />
                  </span>
                )}
              </Link>
            </li>
          )
        })}
      </ol>
    </SectionCard>
  )
}

function FeasibilityCard({ spec }: { spec: CampaignSpec }) {
  const f = spec.feasibility
  const range = (r: { low: number; high: number }, fmt: (n: number) => string) => `${fmt(r.low)}–${fmt(r.high)}`
  const rows: { term: string; value: string }[] = [
    { term: "Universe", value: `${formatNumber(f.universe_size)} orgs` },
    { term: "With a website", value: formatPercent(f.with_website_share) },
    { term: "Expected to qualify", value: range(f.est_qualified_rate, (n) => formatPercent(n)) },
    { term: "Max leads", value: range(f.est_max_leads, (n) => formatNumber(n)) },
    { term: "Estimated cost", value: range(f.est_cost_usd, (n) => formatUsd(n)) },
    { term: "Cost per lead", value: range(f.est_cost_per_lead_usd, (n) => formatUsd(n, { precision: "unit" })) },
  ]
  return (
    <SectionCard title="Feasibility at compile time" description="Estimates the spec was approved against.">
      <div className="flex flex-col gap-4">
        <p className={cn("inline-flex items-center gap-1.5 text-sm font-medium", f.lead_target_feasible ? "text-success-soft-foreground" : "text-warning-soft-foreground")}>
          {f.lead_target_feasible ? <CircleCheck aria-hidden className="size-4" /> : <CircleAlert aria-hidden className="size-4" />}
          {f.lead_target_feasible ? "Lead target looks reachable" : "Lead target may not be reachable"}
        </p>
        <dl className="grid grid-cols-[minmax(0,1fr)_auto] gap-x-4 gap-y-2 text-sm">
          {rows.map((r) => (
            <div key={r.term} className="contents">
              <dt className="text-muted-foreground">{r.term}</dt>
              <dd className="text-right font-medium tabular-nums">{r.value}</dd>
            </div>
          ))}
        </dl>
        {f.warnings.length > 0 && (
          <ul className="flex flex-col gap-2" aria-label="Warnings">
            {f.warnings.map((w) => (
              <li key={w} className="flex gap-2 rounded-md bg-warning-soft px-3 py-2 text-sm text-warning-soft-foreground">
                <CircleAlert aria-hidden className="mt-0.5 size-4 shrink-0" />
                <span>{w}</span>
              </li>
            ))}
          </ul>
        )}
        {f.expansions.length > 0 && (
          <div className="flex flex-col gap-1.5">
            <h4 className="text-label inline-flex items-center gap-1">
              <Lightbulb aria-hidden className="size-3.5" /> Ways to widen the universe
            </h4>
            <ul className="flex list-disc flex-col gap-1 pl-4 text-sm marker:text-muted-foreground">
              {f.expansions.map((e) => (
                <li key={e}>{e}</li>
              ))}
            </ul>
          </div>
        )}
      </div>
    </SectionCard>
  )
}
