"use client"

import { Cpu, PencilLine, RefreshCw, RotateCcw, Sparkles, TriangleAlert } from "lucide-react"
import { useFormContext, useWatch } from "react-hook-form"

import { ErrorState } from "@/components/app/error-state"
import { TierBadge } from "@/components/app/tier-badge"
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert"
import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import { Skeleton } from "@/components/ui/skeleton"
import { Spinner } from "@/components/ui/spinner"
import { areaLabel, getCountry } from "@/lib/countries"
import { formatNumber, formatUsd } from "@/lib/format"
import { icpLabel } from "@/lib/seed/icps"
import { personaLabel } from "@/lib/seed/personas"
import type { CampaignSpecPreview } from "@/lib/types"
import { cn } from "@/lib/utils"

import { SpecPreview } from "./spec-preview"
import { languageLine, LEVER_OPTIONS, LINKEDIN_OPTIONS, suggestName, type StepSlug, type WizardValues } from "./wizard-model"
import { FieldHeading, InlineError, SummaryRow } from "./wizard-ui"

export type CompileState =
  | { status: "idle" }
  | { status: "loading"; key: string }
  | { status: "done"; key: string; spec: CampaignSpecPreview }
  | { status: "error"; key: string; error: string }

/** Step 6: name, summary of every choice (with edit links), compile and spec preview. */
export function StepReview({
  compile,
  compileStale,
  onCompile,
  onEdit,
  submitError,
}: {
  compile: CompileState
  compileStale: boolean
  onCompile: () => void
  onEdit: (slug: StepSlug) => void
  submitError: string | null
}) {
  const { control, register, setValue, formState } = useFormContext<WizardValues>()
  const v = useWatch({ control }) as WizardValues
  const pack = getCountry(v.country)
  const suggested = suggestName(v.country, v.icp_keys)
  const levers = LEVER_OPTIONS.filter((l) => v.levers?.[l.key])
  const linkedin = LINKEDIN_OPTIONS.find((o) => o.value === v.linkedin_mode)

  return (
    <div className="flex flex-col gap-6">
      <div className="flex flex-col gap-2">
        <FieldHeading hint="Shown in lists, exports and the activity feed.">
          <label htmlFor="name">Campaign name</label>
        </FieldHeading>
        <div className="flex flex-wrap items-center gap-2">
          <Input
            id="name"
            data-step-autofocus
            className="max-w-xl flex-1"
            aria-invalid={Boolean(formState.errors.name) || undefined}
            {...register("name")}
          />
          {v.name !== suggested && (
            <Button type="button" variant="ghost" size="sm" className="text-muted-foreground" onClick={() => setValue("name", suggested, { shouldDirty: true, shouldValidate: true })}>
              <RotateCcw aria-hidden />
              Use “{suggested}”
            </Button>
          )}
        </div>
        <InlineError message={formState.errors.name?.message} />
      </div>

      <div className="grid gap-3 @2xl:grid-cols-2">
        <SummaryCard title="Country & organisations" onEdit={() => onEdit("organizations")}>
          <SummaryRow label="Country">
            <span className="flex items-center gap-1.5">
              <span aria-hidden>{pack.flag}</span>
              {pack.name}
            </span>
            <span className="text-xs text-muted-foreground">{languageLine(pack)}</span>
          </SummaryRow>
          <SummaryRow label="Types">{v.icp_keys.map(icpLabel).join(", ")}</SummaryRow>
          <SummaryRow label="Areas">
            {v.areas?.length ? v.areas.map((a) => areaLabel(v.country, a)).join(", ") : `Whole country (${pack.name})`}
          </SummaryRow>
          <SummaryRow label="Max places">{v.max_places ? `${formatNumber(v.max_places)} per Maps run` : "No cap (discovery budget applies)"}</SummaryRow>
        </SummaryCard>
        <SummaryCard title="Condition" onEdit={() => onEdit("condition")}>
          <SummaryRow label="Qualifies when">“{v.condition_text}”</SummaryRow>
          <SummaryRow label="Recency">Evidence from the last {v.recency_months} months</SummaryRow>
        </SummaryCard>
        <SummaryCard title="People" onEdit={() => onEdit("people")}>
          <SummaryRow label="Personas">{v.personas.map((p) => personaLabel(p)).join(", ")}</SummaryRow>
          <SummaryRow label="Per org">{v.max_people_per_org === 1 ? "1 person" : `Up to ${v.max_people_per_org} people`}</SummaryRow>
          <SummaryRow label="LinkedIn">{linkedin?.label}</SummaryRow>
        </SummaryCard>
        <SummaryCard title="Target & budget" onEdit={() => onEdit("target")}>
          <SummaryRow label="Target">
            {formatNumber(v.lead_target)} leads {v.lead_unit === "person" ? "(every person counts)" : "(one per organisation)"}
          </SummaryRow>
          <SummaryRow label="Budget">
            {formatUsd(v.budget_usd)}
            {v.max_cpl_usd ? <span className="text-muted-foreground"> · max {formatUsd(v.max_cpl_usd)} per lead</span> : null}
          </SummaryRow>
          <SummaryRow label="Min tier">
            {v.min_contact_tier ? <TierBadge tier={v.min_contact_tier} showLabel size="sm" /> : "Any tier"}
          </SummaryRow>
          <SummaryRow label="Levers">{levers.length ? levers.map((l) => l.label).join(", ") : "None"}</SummaryRow>
        </SummaryCard>
      </div>

      <section aria-labelledby="compile-title" className="flex flex-col gap-4 rounded-lg border bg-card p-4">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div className="flex flex-col gap-0.5">
            <h3 id="compile-title" className="flex items-center gap-2 text-sm font-semibold">
              <Cpu aria-hidden className="size-4 text-brand" />
              Compiled spec
            </h3>
            <p className="text-sm text-muted-foreground">
              Turns your choices into NACE codes and map categories, a keyword lexicon in local scripts, persona titles and a qualification rubric. About {formatUsd(0.38)}, billed when you save.
            </p>
          </div>
          {compile.status !== "loading" && (
            <Button type="button" variant={compile.status === "done" && !compileStale ? "outline" : "default"} onClick={onCompile}>
              {compile.status === "done" ? <RefreshCw aria-hidden /> : <Sparkles aria-hidden />}
              {compile.status === "done" ? "Recompile" : "Compile spec"}
            </Button>
          )}
        </div>

        {compile.status === "done" && compileStale && (
          <Alert className="border-warning/40 bg-warning-soft/60 text-warning-soft-foreground">
            <TriangleAlert aria-hidden />
            <AlertTitle>Inputs changed since this compile</AlertTitle>
            <AlertDescription className="text-warning-soft-foreground/90">Recompile to review the spec for your current choices before approving.</AlertDescription>
          </Alert>
        )}

        {compile.status === "idle" && (
          <div className="flex items-center gap-3 rounded-md border border-dashed p-4 text-sm text-muted-foreground">
            <Sparkles aria-hidden className="size-4 shrink-0" />
            Compile to preview the spec. You can still save a draft without it; the draft is compiled on save.
          </div>
        )}
        {compile.status === "loading" && <CompileSkeleton />}
        {compile.status === "error" && (
          <ErrorState title="Compile failed" description={compile.error} onRetry={onCompile} retryLabel="Compile again" />
        )}
        {compile.status === "done" && (
          <div className={cn(compileStale && "opacity-60")}>
            <SpecPreview spec={compile.spec} country={v.country} />
          </div>
        )}
      </section>

      {submitError && <ErrorState title="Couldn't save the campaign" description={submitError} />}
    </div>
  )
}

function SummaryCard({ title, onEdit, children }: { title: string; onEdit: () => void; children: React.ReactNode }) {
  return (
    <section aria-label={title} className="flex flex-col rounded-lg border bg-card px-4 pt-3 pb-1">
      <div className="flex items-center justify-between">
        <h3 className="text-sm font-semibold">{title}</h3>
        <Button type="button" variant="ghost" size="xs" onClick={onEdit} className="text-muted-foreground" aria-label={`Edit ${title.toLowerCase()}`}>
          <PencilLine aria-hidden />
          Edit
        </Button>
      </div>
      <dl className="divide-y">{children}</dl>
    </section>
  )
}

function CompileSkeleton() {
  return (
    <div className="flex flex-col gap-4" role="status" aria-live="polite">
      <p className="flex items-center gap-2 text-sm text-muted-foreground">
        <Spinner />
        Compiling: mapping organisation types, building the lexicon, drafting the rubric…
      </p>
      <div className="grid gap-3 @xl:grid-cols-4" aria-hidden>
        {Array.from({ length: 4 }).map((_, i) => (
          <Skeleton key={i} className="h-16" />
        ))}
      </div>
      <Skeleton className="h-8 w-80 max-w-full" aria-hidden />
      <div className="flex flex-col gap-2" aria-hidden>
        <Skeleton className="h-24 w-full" />
        <Skeleton className="h-24 w-full" />
      </div>
    </div>
  )
}
