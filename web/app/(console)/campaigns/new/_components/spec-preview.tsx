"use client"

import { Info, TriangleAlert } from "lucide-react"

import { StatusBadge } from "@/components/app/status-badge"
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs"
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip"
import { formatNumber, formatPercent, formatUsd } from "@/lib/format"
import { detectScript } from "@/lib/translit"
import type { CampaignSpecPreview, CountryCode, IcpKey, LexiconTerms, PersonaKey } from "@/lib/types"
import { cn } from "@/lib/utils"

import { SCRIPT_NAME } from "./wizard-model"

type Script = keyof typeof SCRIPT_NAME

const ROLES: { key: keyof LexiconTerms; label: string; description: string; chip: string }[] = [
  { key: "strong", label: "STRONG", description: "Strong phrase: one hit is enough for a strong prefilter signal.", chip: "border-transparent bg-brand-soft text-brand-soft-foreground" },
  { key: "aud", label: "AUD", description: "Audience term (children, families). Needs an ACT term within 25 tokens.", chip: "border-transparent bg-secondary text-secondary-foreground" },
  { key: "act", label: "ACT", description: "Activity term (workshop, show, camp). Needs an AUD term within 25 tokens.", chip: "bg-card text-foreground" },
  { key: "neg", label: "NEG", description: "Negative / collision term: ignored as evidence (kids' menu, child benefit…).", chip: "border-transparent bg-danger-soft text-danger-soft-foreground" },
]

function scriptLang(script: Script, country: CountryCode): string | undefined {
  if (script === "Grek") return "el"
  if (script === "Cyrl") return country === "MK" ? "mk" : country === "BG" ? "bg" : "sr-Cyrl"
  return undefined
}

function textLang(text: string, country: CountryCode): string | undefined {
  const s = detectScript(text)
  if (s === "Cyrl" || s === "Grek") return scriptLang(s, country)
  return undefined
}

/** Compiled spec preview: feasibility, ICP mapping, lexicon by script, persona titles, rubric. */
export function SpecPreview({ spec, country }: { spec: CampaignSpecPreview; country: CountryCode }) {
  const f = spec.feasibility
  return (
    <div className="flex flex-col gap-5">
      <dl className="grid gap-3 @xl:grid-cols-4">
        <Fact label="Universe" value={`≈ ${formatNumber(f.universe_size)} orgs`} hint={`${formatPercent(f.with_website_share)} with a website`} />
        <Fact label="Max leads" value={`${formatNumber(f.est_max_leads.low)}–${formatNumber(f.est_max_leads.high)}`} hint={f.lead_target_feasible ? "Target is feasible" : "Target may not be reached"} warn={!f.lead_target_feasible} />
        <Fact label="Estimated spend" value={`${formatUsd(f.est_cost_usd.low)}–${formatUsd(f.est_cost_usd.high)}`} hint={`compile ≈ ${formatUsd(spec.est_compile_cost_usd)}`} />
        <Fact
          label="Cost per lead"
          value={`${formatUsd(f.est_cost_per_lead_usd.low, { precision: "unit" })}–${formatUsd(f.est_cost_per_lead_usd.high, { precision: "unit" })}`}
          hint="server estimate"
        />
      </dl>
      {f.warnings.length > 0 && (
        <ul className="flex flex-col gap-1.5 rounded-md border border-warning/40 bg-warning-soft/60 p-3">
          {f.warnings.map((w) => (
            <li key={w} className="flex items-start gap-2 text-sm text-warning-soft-foreground">
              <TriangleAlert aria-hidden className="mt-0.5 size-4 shrink-0" />
              {w}
            </li>
          ))}
        </ul>
      )}

      <Tabs defaultValue="lexicon" className="gap-4">
        <TabsList variant="line" className="w-full justify-start gap-4 border-b px-0">
          <TabsTrigger value="lexicon" className="flex-none px-0">
            Lexicon <Count n={spec.lexicon.term_count} />
          </TabsTrigger>
          <TabsTrigger value="icp" className="flex-none px-0">
            ICP mapping <Count n={Object.keys(spec.icp_mapping).length} />
          </TabsTrigger>
          <TabsTrigger value="personas" className="flex-none px-0">
            Personas <Count n={Object.keys(spec.persona_map).length} />
          </TabsTrigger>
          <TabsTrigger value="rubric" className="flex-none px-0">
            Rubric
          </TabsTrigger>
        </TabsList>
        <TabsContent value="lexicon">
          <LexiconPreview spec={spec} country={country} />
        </TabsContent>
        <TabsContent value="icp">
          <IcpMapping spec={spec} country={country} />
        </TabsContent>
        <TabsContent value="personas">
          <PersonaMap spec={spec} country={country} />
        </TabsContent>
        <TabsContent value="rubric">
          <Rubric spec={spec} country={country} />
        </TabsContent>
      </Tabs>
      <p className="text-xs text-muted-foreground">
        Compiled by <span className="font-mono">{spec.compiled_by ?? "unknown"}</span>. Saving stores this as spec v1; nothing runs until it is approved.
      </p>
    </div>
  )
}

function Count({ n }: { n: number }) {
  return <span className="rounded-full bg-muted px-1.5 text-[11px] font-medium text-muted-foreground tabular-nums">{formatNumber(n)}</span>
}

function Fact({ label, value, hint, warn }: { label: string; value: string; hint: string; warn?: boolean }) {
  return (
    <div className="rounded-md border p-3">
      <dt className="text-[11px] font-medium text-muted-foreground">{label}</dt>
      <dd className="flex flex-col">
        <span className="text-base font-semibold tracking-tight tabular-nums">{value}</span>
        <span className={cn("text-[11px] text-muted-foreground", warn && "text-warning-soft-foreground")}>{hint}</span>
      </dd>
    </div>
  )
}

function LexiconPreview({ spec, country }: { spec: CampaignSpecPreview; country: CountryCode }) {
  const lex = spec.lexicon
  const byScript = new Map<Script, LexiconTerms>()
  for (const role of ROLES) {
    for (const term of lex.terms[role.key]) {
      const s = detectScript(term)
      const script: Script = s === "Cyrl" || s === "Grek" ? s : "Latn"
      if (!byScript.has(script)) byScript.set(script, { strong: [], aud: [], act: [], neg: [] })
      byScript.get(script)![role.key].push(term)
    }
  }
  const order: Script[] = ["Latn", "Cyrl", "Grek"]
  return (
    <div className="flex flex-col gap-4">
      <div className="flex flex-wrap items-center gap-x-4 gap-y-1 text-xs text-muted-foreground">
        <span>
          <span className="font-mono text-foreground/80">
            {lex.key}@v{lex.version}
          </span>
        </span>
        <span>Window {lex.window_tokens} tokens</span>
        <span className="flex flex-wrap items-center gap-1">
          Groups
          {lex.groups.map((g) => (
            <span key={g} className="rounded-sm bg-muted px-1 font-mono text-[11px] text-foreground/80">
              {g}
            </span>
          ))}
        </span>
        <span className="flex items-center gap-1">
          <Info aria-hidden className="size-3.5" />A trailing <span className="font-mono">$</span> means whole-word match.
        </span>
      </div>
      {order
        .filter((s) => byScript.has(s))
        .map((script) => {
          const terms = byScript.get(script)!
          const lang = scriptLang(script, country)
          return (
            <section key={script} aria-label={`${SCRIPT_NAME[script]} terms`} className="rounded-lg border">
              <h4 className="flex items-center justify-between border-b px-3 py-2 text-sm font-medium">
                {SCRIPT_NAME[script]}
                <span className="text-xs font-normal text-muted-foreground tabular-nums">
                  {formatNumber(ROLES.reduce((s, r) => s + terms[r.key].length, 0))} terms
                </span>
              </h4>
              <dl className="divide-y">
                {ROLES.filter((r) => terms[r.key].length > 0).map((r) => (
                  <div key={r.key} className="grid gap-2 px-3 py-2.5 @lg:grid-cols-[5.5rem_1fr]">
                    <dt>
                      <Tooltip>
                        <TooltipTrigger asChild>
                          <span tabIndex={0} className="inline-flex rounded-sm font-mono text-[11px] font-semibold tracking-wide text-muted-foreground underline decoration-dotted underline-offset-4 outline-none focus-visible:ring-[3px] focus-visible:ring-ring/50">
                            {r.label}
                          </span>
                        </TooltipTrigger>
                        <TooltipContent className="max-w-64">{r.description}</TooltipContent>
                      </Tooltip>
                    </dt>
                    <dd lang={lang} className="flex flex-wrap gap-1">
                      {terms[r.key].map((t) => (
                        <span key={t} className={cn("inline-flex h-6 items-center rounded-md border px-1.5 text-xs", r.chip)}>
                          {r.key === "neg" && (
                            <span aria-hidden className="mr-1 font-mono">
                              −
                            </span>
                          )}
                          {t}
                        </span>
                      ))}
                    </dd>
                  </div>
                ))}
              </dl>
            </section>
          )
        })}
    </div>
  )
}

function IcpMapping({ spec, country }: { spec: CampaignSpecPreview; country: CountryCode }) {
  const entries = Object.entries(spec.icp_mapping) as [IcpKey, NonNullable<CampaignSpecPreview["icp_mapping"][IcpKey]>][]
  return (
    <div className="flex flex-col gap-3">
      {entries.map(([key, m]) => (
        <section key={key} aria-label={m.label} className="rounded-lg border">
          <h4 className="border-b px-3 py-2 text-sm font-medium">{m.label}</h4>
          <dl className="divide-y text-sm">
            <MapRow label="NACE">
              {m.nace.map((n) => (
                <Chip key={n} mono>
                  {n}
                </Chip>
              ))}
            </MapRow>
            <MapRow label="Maps categories">
              {[...new Set([...m.dataforseo_categories, ...m.overture_categories])].map((c) => (
                <Chip key={c} mono>
                  {c}
                </Chip>
              ))}
            </MapRow>
            <MapRow label="OSM tags">
              {m.osm_tags.map((t) => (
                <Chip key={t} mono>
                  {t}
                </Chip>
              ))}
            </MapRow>
            {m.name_terms.length > 0 && (
              <MapRow label="Name terms">
                {m.name_terms.map((t) => (
                  <Chip key={t} lang={textLang(t, country)}>
                    {t}
                  </Chip>
                ))}
              </MapRow>
            )}
            {m.registry_selectors.length > 0 && (
              <MapRow label="Registries">
                <ul className="flex flex-col gap-0.5 text-xs text-muted-foreground">
                  {m.registry_selectors.map((r) => (
                    <li key={r}>{r}</li>
                  ))}
                </ul>
              </MapRow>
            )}
          </dl>
        </section>
      ))}
    </div>
  )
}

function MapRow({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div className="grid gap-1.5 px-3 py-2 @lg:grid-cols-[8rem_1fr]">
      <dt className="text-xs text-muted-foreground">{label}</dt>
      <dd className="flex min-w-0 flex-wrap gap-1">{children}</dd>
    </div>
  )
}

function Chip({ children, mono, lang }: { children: React.ReactNode; mono?: boolean; lang?: string }) {
  return (
    <span lang={lang} className={cn("inline-flex h-6 items-center rounded-md border bg-muted/40 px-1.5 text-xs", mono && "font-mono text-[11.5px]")}>
      {children}
    </span>
  )
}

function PersonaMap({ spec, country }: { spec: CampaignSpecPreview; country: CountryCode }) {
  const entries = Object.entries(spec.persona_map) as [PersonaKey, NonNullable<CampaignSpecPreview["persona_map"][PersonaKey]>][]
  return (
    <dl className="divide-y rounded-lg border">
      {entries.map(([key, p]) => (
        <div key={key} className="grid gap-2 px-3 py-2.5 @lg:grid-cols-[12rem_1fr]">
          <dt className="flex items-center gap-2 text-sm font-medium">
            {p.label}
            <span className={cn("rounded-sm px-1 font-mono text-[10.5px]", p.tier === "T1" ? "bg-brand-soft text-brand-soft-foreground" : "bg-muted text-muted-foreground")}>{p.tier}</span>
          </dt>
          <dd className="flex flex-wrap gap-1">
            {p.titles.map((t) => (
              <Chip key={t} lang={textLang(t, country)}>
                {t}
              </Chip>
            ))}
          </dd>
        </div>
      ))}
    </dl>
  )
}

function Rubric({ spec, country }: { spec: CampaignSpecPreview; country: CountryCode }) {
  const r = spec.rubric
  const cols = [
    { verdict: "yes" as const, title: "YES requires", items: r.yes_requires },
    { verdict: "no" as const, title: "NO requires", items: r.no_requires },
    { verdict: "uncertain" as const, title: "UNCERTAIN when", items: r.uncertain_when },
  ]
  return (
    <div className="flex flex-col gap-4">
      <p className="text-sm">
        <span className="text-muted-foreground">Condition:</span> “{r.condition_text}”{" "}
        <span className="text-muted-foreground">· evidence within {r.recency_months} months</span>
      </p>
      <div className="grid gap-3 @2xl:grid-cols-3">
        {cols.map((c) => (
          <section key={c.verdict} aria-label={c.title} className="flex flex-col gap-2 rounded-lg border p-3">
            <h4 className="flex items-center gap-2 text-sm font-medium">
              <StatusBadge kind="verdict" status={c.verdict} size="sm" />
              <span className="sr-only">{c.title}</span>
              <span aria-hidden className="text-xs font-normal text-muted-foreground">
                {c.title.split(" ").slice(1).join(" ")}
              </span>
            </h4>
            <ul className="flex list-disc flex-col gap-1 pl-4 text-sm text-muted-foreground">
              {c.items.map((i) => (
                <li key={i}>{i}</li>
              ))}
            </ul>
          </section>
        ))}
      </div>
      <div className="flex flex-col gap-2">
        <h4 className="text-sm font-medium">Few-shot examples</h4>
        <ul className="flex flex-col gap-2">
          {r.examples.map((x) => (
            <li key={x.text} className="grid gap-2 rounded-lg border p-3 @2xl:grid-cols-[6rem_1fr_1fr] @2xl:items-start">
              <StatusBadge kind="verdict" status={x.label} size="sm" />
              <blockquote lang={textLang(x.text, country) ?? "hr"} className="border-l-2 border-brand/50 pl-3 text-sm">
                “{x.text}”
              </blockquote>
              <p lang="en" className="text-sm text-muted-foreground @2xl:border-l @2xl:pl-3">
                <span className="sr-only">English translation: </span>
                {x.text_en}
              </p>
            </li>
          ))}
        </ul>
      </div>
    </div>
  )
}
