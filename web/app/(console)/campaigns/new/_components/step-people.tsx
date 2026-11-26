"use client"

import { Check, ChevronDown, Sparkles } from "lucide-react"
import { RadioGroup as RadioGroupPrimitive } from "radix-ui"
import { useState } from "react"
import { Controller, useFormContext, useWatch } from "react-hook-form"

import { Button } from "@/components/ui/button"
import { Checkbox } from "@/components/ui/checkbox"
import { getCountry } from "@/lib/countries"
import type { PersonaDef, PersonaKey } from "@/lib/types"
import { cn } from "@/lib/utils"

import { LINKEDIN_OPTIONS, pairTitles, PERSONA_GROUPS, personaTitlesFor, suggestedPersonas, type WizardValues } from "./wizard-model"
import { FieldHeading, InlineError, selectableCard } from "./wizard-ui"

const MAX_PERSONAS = 8

/** Step 4: personas (with localised titles), people per org and LinkedIn mode. */
export function StepPeople({ personas }: { personas: PersonaDef[] }) {
  const { control, setValue, formState } = useFormContext<WizardValues>()
  const selected = useWatch({ control, name: "personas" })
  const country = useWatch({ control, name: "country" })
  const icps = useWatch({ control, name: "icp_keys" })
  const [showAll, setShowAll] = useState(false)
  const pack = getCountry(country)
  const set = new Set(selected)
  const suggested = new Set(suggestedPersonas(icps))
  const missingSuggested = [...suggested].filter((k) => !set.has(k))
  const error = formState.errors.personas?.message ?? formState.errors.personas?.root?.message

  const byKey = new Map(personas.map((p) => [p.key, p]))
  const hasTitles = (p: PersonaDef) => personaTitlesFor(p, country).length > 0
  // Personas with no local titles for this pack are tucked away unless selected or suggested.
  const isPrimary = (p: PersonaDef) => hasTitles(p) || set.has(p.key) || suggested.has(p.key)
  const hiddenCount = personas.filter((p) => !isPrimary(p)).length

  const update = (next: PersonaKey[]) =>
    setValue("personas", next, { shouldDirty: true, shouldTouch: true, shouldValidate: Boolean(formState.errors.personas) || formState.isSubmitted })
  const toggle = (key: PersonaKey, on: boolean) => {
    if (on && !set.has(key) && selected.length < MAX_PERSONAS) update([...selected, key])
    if (!on) update(selected.filter((k) => k !== key))
  }

  return (
    <div className="flex flex-col gap-7">
      <div className="flex flex-col gap-3">
        <FieldHeading hint={`${selected.length} selected · titles from the ${pack.name} pack`}>Target personas</FieldHeading>
        {missingSuggested.length > 0 && (
          <div className="flex flex-wrap items-center gap-2 rounded-md border border-dashed px-3 py-2 text-sm">
            <Sparkles aria-hidden className="size-4 text-brand" />
            <span className="text-muted-foreground">
              Suggested for your organisation types:{" "}
              <span className="text-foreground">{missingSuggested.map((k) => byKey.get(k)?.label ?? k).join(", ")}</span>
            </span>
            <Button
              type="button"
              variant="outline"
              size="xs"
              className="ml-auto"
              onClick={() => update([...selected, ...missingSuggested].slice(0, MAX_PERSONAS))}
            >
              Add suggested
            </Button>
          </div>
        )}
        <InlineError message={error} />
        <div className="flex flex-col gap-5">
          {PERSONA_GROUPS.map((g) => {
            const items = g.keys
              .map((k) => byKey.get(k))
              .filter((p): p is PersonaDef => Boolean(p))
              .filter((p) => showAll || isPrimary(p))
            if (items.length === 0) return null
            const headingId = `persona-group-${g.title.toLowerCase().replace(/[^a-z0-9]+/g, "-")}`
            return (
              <div key={g.title} role="group" aria-labelledby={headingId} className="flex flex-col gap-2">
                <div className="flex flex-wrap items-baseline gap-x-3">
                  <h4 id={headingId} className="text-xs font-medium tracking-wide text-muted-foreground uppercase">
                    {g.title}
                  </h4>
                  <span className="text-xs text-muted-foreground">{g.description}</span>
                </div>
                <div className="grid gap-2 @lg:grid-cols-2">
                  {items.map((p) => (
                    <PersonaOption
                      key={p.key}
                      persona={p}
                      titles={personaTitlesFor(p, country)}
                      lang={pack.languages[0]?.code ?? "und"}
                      checked={set.has(p.key)}
                      suggested={suggested.has(p.key)}
                      disabled={!set.has(p.key) && selected.length >= MAX_PERSONAS}
                      onCheckedChange={(on) => toggle(p.key, on)}
                    />
                  ))}
                </div>
              </div>
            )
          })}
        </div>
        {hiddenCount > 0 && (
          <Button type="button" variant="ghost" size="sm" className="self-start text-muted-foreground" onClick={() => setShowAll((v) => !v)} aria-expanded={showAll}>
            <ChevronDown aria-hidden className={cn("transition-transform", showAll && "rotate-180")} />
            {showAll ? "Show fewer personas" : `Show ${hiddenCount} more without local titles yet`}
          </Button>
        )}
      </div>

      <Controller
        control={control}
        name="max_people_per_org"
        render={({ field }) => (
          <div className="flex flex-col gap-2">
            <FieldHeading id="max-people-label" hint="The head first, then personas in the order above.">
              People per organisation
            </FieldHeading>
            <RadioGroupPrimitive.Root
              ref={field.ref}
              aria-labelledby="max-people-label"
              value={String(field.value)}
              onValueChange={(v) => field.onChange(Number(v))}
              className="inline-flex w-fit rounded-lg border bg-muted/40 p-0.5"
            >
              {[1, 2, 3].map((n) => (
                <RadioGroupPrimitive.Item
                  key={n}
                  value={String(n)}
                  className="inline-flex h-8 min-w-24 items-center justify-center rounded-md px-3 text-sm font-medium text-muted-foreground transition-colors outline-none hover:text-foreground focus-visible:ring-[3px] focus-visible:ring-ring/50 data-[state=checked]:bg-background data-[state=checked]:text-foreground data-[state=checked]:shadow-xs dark:data-[state=checked]:bg-input/50"
                >
                  {n === 1 ? "1 person" : `Up to ${n}`}
                </RadioGroupPrimitive.Item>
              ))}
            </RadioGroupPrimitive.Root>
          </div>
        )}
      />

      <Controller
        control={control}
        name="linkedin_mode"
        render={({ field }) => (
          <div className="flex flex-col gap-2">
            <FieldHeading id="linkedin-label" hint="Used only for qualified organisations.">
              LinkedIn
            </FieldHeading>
            <RadioGroupPrimitive.Root
              ref={field.ref}
              aria-labelledby="linkedin-label"
              value={field.value}
              onValueChange={field.onChange}
              className="grid gap-2 @2xl:grid-cols-3"
            >
              {LINKEDIN_OPTIONS.map((o) => (
                <RadioGroupPrimitive.Item key={o.value} value={o.value} className={cn(selectableCard, "flex-col items-start gap-1 p-3")}>
                  <span className="flex w-full items-center justify-between gap-2">
                    <span className="text-sm font-medium">{o.label}</span>
                    <span
                      aria-hidden
                      className="flex size-4 shrink-0 items-center justify-center rounded-full border border-input group-data-[state=checked]/card:border-primary group-data-[state=checked]/card:bg-primary group-data-[state=checked]/card:text-primary-foreground"
                    >
                      <Check className="size-3 opacity-0 group-data-[state=checked]/card:opacity-100" />
                    </span>
                  </span>
                  <span className="text-xs text-pretty text-muted-foreground">{o.description}</span>
                  <span className="mt-1 rounded-sm bg-muted px-1.5 py-0.5 font-mono text-[11px] text-foreground/80">{o.cost}</span>
                </RadioGroupPrimitive.Item>
              ))}
            </RadioGroupPrimitive.Root>
          </div>
        )}
      />
    </div>
  )
}

function PersonaOption({
  persona,
  titles,
  lang,
  checked,
  suggested,
  disabled,
  onCheckedChange,
}: {
  persona: PersonaDef
  titles: string[]
  lang: string
  checked: boolean
  suggested: boolean
  disabled: boolean
  onCheckedChange: (on: boolean) => void
}) {
  const id = `persona-${persona.key}`
  const paired = pairTitles(titles)
  const shown = paired.slice(0, 3)
  const more = paired.length - shown.length
  return (
    <label
      htmlFor={id}
      data-state={checked ? "checked" : "unchecked"}
      className={cn(
        "flex cursor-pointer items-start gap-3 rounded-lg border bg-card p-3 transition-[border-color,background-color] hover:border-foreground/20 hover:bg-accent/40",
        "has-[:focus-visible]:border-ring has-[:focus-visible]:ring-[3px] has-[:focus-visible]:ring-ring/50",
        "data-[state=checked]:border-primary data-[state=checked]:bg-brand-soft/50",
        disabled && "cursor-not-allowed opacity-60",
      )}
    >
      <Checkbox id={id} checked={checked} disabled={disabled} onCheckedChange={(v) => onCheckedChange(v === true)} className="mt-0.5" aria-describedby={`${id}-titles`} />
      <span className="flex min-w-0 flex-1 flex-col gap-0.5">
        <span className="flex flex-wrap items-center gap-1.5">
          <span className="text-sm font-medium">{persona.label}</span>
          <span
            className={cn(
              "rounded-sm px-1 font-mono text-[10.5px]",
              persona.tier === "T1" ? "bg-brand-soft text-brand-soft-foreground" : "bg-muted text-muted-foreground",
            )}
            title={persona.tier === "T1" ? "Tier 1: decision-maker" : persona.tier === "T2" ? "Tier 2: specialist" : "Tier 3: other staff"}
          >
            {persona.tier}
          </span>
          {suggested && (
            <span className="inline-flex items-center gap-0.5 rounded-sm border border-brand/30 px-1 text-[10.5px] text-brand">
              <Sparkles aria-hidden className="size-2.5" />
              Suggested
            </span>
          )}
        </span>
        <span id={`${id}-titles`} className="text-xs text-muted-foreground">
          {shown.length ? (
            <>
              <span lang={lang}>{shown.join(" · ")}</span>
              {more > 0 && <span className="tabular-nums"> · +{more}</span>}
            </>
          ) : (
            <span className="italic">No local titles yet; the compile step drafts them</span>
          )}
        </span>
      </span>
    </label>
  )
}
