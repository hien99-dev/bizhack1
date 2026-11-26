"use client"

import { CheckIcon } from "lucide-react"
import { RadioGroup as RadioGroupPrimitive, Select as SelectPrimitive } from "radix-ui"
import { Controller, useFormContext, useWatch } from "react-hook-form"

import { TierBadge } from "@/components/app/tier-badge"
import { Input } from "@/components/ui/input"
import { InputGroup, InputGroupAddon, InputGroupInput, InputGroupText } from "@/components/ui/input-group"
import { Select, SelectContent, SelectTrigger, SelectValue } from "@/components/ui/select"
import { Switch } from "@/components/ui/switch"
import { TIER_META } from "@/lib/tiers"
import { CONTACT_TIERS, type ContactTier, type UniverseEstimate } from "@/lib/types"
import { cn } from "@/lib/utils"

import { ForecastPanel, type ForecastActions } from "./forecast-panel"
import type { IcpUniverse } from "../actions"
import type { AsyncValue } from "./use-universe"
import { LEVER_OPTIONS, type WizardValues } from "./wizard-model"
import { FieldHeading, InlineError } from "./wizard-ui"

const BUDGET_PRESETS = [10, 25, 50, 100]

/** Step 5: lead target, budget, minimum tier, levers, and the live feasibility forecast. */
export function StepTarget({
  estimate,
  breakdown,
  actions,
}: {
  estimate: AsyncValue<UniverseEstimate>
  breakdown: Map<string, IcpUniverse> | undefined
  actions: ForecastActions
}) {
  const { control, register, setValue, formState } = useFormContext<WizardValues>()
  const budget = useWatch({ control, name: "budget_usd" })
  const errors = formState.errors

  return (
    <div className="flex flex-col gap-7">
      <div className="grid gap-5 @2xl:grid-cols-2">
        <div className="flex flex-col gap-2">
          <FieldHeading>
            <label htmlFor="lead_target">Lead target</label>
          </FieldHeading>
          <div className="flex flex-wrap items-center gap-2">
            <Input
              id="lead_target"
              data-step-autofocus
              type="number"
              inputMode="numeric"
              min={1}
              max={10000}
              step={1}
              className="w-32 tabular-nums"
              aria-invalid={Boolean(errors.lead_target) || undefined}
              aria-describedby="lead-target-help"
              {...register("lead_target", { valueAsNumber: true })}
            />
            <Controller
              control={control}
              name="lead_unit"
              render={({ field }) => (
                <RadioGroupPrimitive.Root
                  ref={field.ref}
                  aria-label="What counts as a lead"
                  value={field.value}
                  onValueChange={field.onChange}
                  className="inline-flex rounded-lg border bg-muted/40 p-0.5"
                >
                  {(
                    [
                      ["org", "per organisation"],
                      ["person", "per person"],
                    ] as const
                  ).map(([value, label]) => (
                    <RadioGroupPrimitive.Item
                      key={value}
                      value={value}
                      className="inline-flex h-8 items-center rounded-md px-3 text-sm font-medium text-muted-foreground transition-colors outline-none hover:text-foreground focus-visible:ring-[3px] focus-visible:ring-ring/50 data-[state=checked]:bg-background data-[state=checked]:text-foreground data-[state=checked]:shadow-xs dark:data-[state=checked]:bg-input/50"
                    >
                      {label}
                    </RadioGroupPrimitive.Item>
                  ))}
                </RadioGroupPrimitive.Root>
              )}
            />
          </div>
          <p id="lead-target-help" className="text-xs text-muted-foreground">
            The campaign stops releasing organisations once this many leads count.
          </p>
          <InlineError message={errors.lead_target?.message} />
        </div>

        <div className="flex flex-col gap-2">
          <FieldHeading>
            <label htmlFor="budget_usd">Budget</label>
          </FieldHeading>
          <div className="flex flex-wrap items-center gap-2">
            <InputGroup className="w-36">
              <InputGroupAddon>
                <InputGroupText>$</InputGroupText>
              </InputGroupAddon>
              <InputGroupInput
                id="budget_usd"
                type="number"
                inputMode="decimal"
                min={1}
                step={0.01}
                className="tabular-nums"
                aria-invalid={Boolean(errors.budget_usd) || undefined}
                aria-describedby="budget-help"
                {...register("budget_usd", { valueAsNumber: true })}
              />
              <InputGroupAddon align="inline-end">
                <InputGroupText className="text-xs">USD</InputGroupText>
              </InputGroupAddon>
            </InputGroup>
            <div className="flex items-center gap-1" role="group" aria-label="Budget presets">
              {BUDGET_PRESETS.map((p) => (
                <button
                  key={p}
                  type="button"
                  aria-pressed={budget === p}
                  onClick={() => setValue("budget_usd", p, { shouldDirty: true, shouldValidate: true, shouldTouch: true })}
                  className={cn(
                    "h-7 rounded-md border px-2 text-xs font-medium tabular-nums transition-colors outline-none focus-visible:ring-[3px] focus-visible:ring-ring/50",
                    budget === p ? "border-primary bg-brand-soft text-brand-soft-foreground" : "bg-card text-muted-foreground hover:bg-accent hover:text-foreground",
                  )}
                >
                  ${p}
                </button>
              ))}
            </div>
          </div>
          <p id="budget-help" className="text-xs text-muted-foreground">
            A hard cap on provider spend. The campaign pauses itself when it is reached.
          </p>
          <InlineError message={errors.budget_usd?.message} />
        </div>

        <Controller
          control={control}
          name="min_contact_tier"
          render={({ field }) => (
            <div className="flex flex-col gap-2">
              <FieldHeading id="min-tier-label">Minimum contact tier</FieldHeading>
              <Select value={field.value ?? "any"} onValueChange={(v) => field.onChange(v === "any" ? null : (v as ContactTier))}>
                <SelectTrigger ref={field.ref} className="w-full @2xl:w-72" aria-labelledby="min-tier-label" aria-describedby="min-tier-help">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent position="popper" className="w-[min(26rem,calc(100vw-2rem))]">
                  <TierItem value="any" label="Any tier (A1–D)" description="Every lead counts, including org-level only contacts." />
                  {CONTACT_TIERS.map((t) => (
                    <TierItem key={t} value={t} tier={t} label={`${t} or better`} description={TIER_META[t].description} />
                  ))}
                </SelectContent>
              </Select>
              <p id="min-tier-help" className="text-xs text-muted-foreground">
                Leads below this tier are kept but don’t count toward the target.
              </p>
            </div>
          )}
        />

        <div className="flex flex-col gap-2">
          <FieldHeading>
            <label htmlFor="max_cpl_usd">Max cost per lead</label>
          </FieldHeading>
          <InputGroup className="w-36">
            <InputGroupAddon>
              <InputGroupText>$</InputGroupText>
            </InputGroupAddon>
            <InputGroupInput
              id="max_cpl_usd"
              type="number"
              inputMode="decimal"
              min={0}
              step={0.01}
              placeholder="No limit"
              className="tabular-nums"
              aria-invalid={Boolean(errors.max_cpl_usd) || undefined}
              aria-describedby="max-cpl-help"
              {...register("max_cpl_usd", { setValueAs: (v: unknown) => (v === "" || v === null || v === undefined ? null : Number(v)) })}
            />
          </InputGroup>
          <p id="max-cpl-help" className="text-xs text-muted-foreground">
            Optional. Pauses the campaign if the running cost per lead goes above it.
          </p>
          <InlineError message={errors.max_cpl_usd?.message} />
        </div>
      </div>

      <div className="flex flex-col gap-2">
        <FieldHeading hint="Turn on to trade cost for more or better leads.">Levers</FieldHeading>
        <ul className="divide-y rounded-lg border bg-card">
          {LEVER_OPTIONS.map((l) => (
            <Controller
              key={l.key}
              control={control}
              name={`levers.${l.key}`}
              render={({ field }) => {
                const id = `lever-${l.key}`
                return (
                  <li className="flex items-start gap-3 px-3.5 py-3">
                    <div className="flex min-w-0 flex-1 flex-col gap-0.5">
                      <label htmlFor={id} className="cursor-pointer text-sm font-medium">
                        {l.label}
                      </label>
                      <p id={`${id}-desc`} className="text-xs text-pretty text-muted-foreground">
                        {l.description}
                      </p>
                    </div>
                    <span
                      className={cn(
                        "mt-0.5 hidden shrink-0 rounded-sm px-1.5 py-0.5 font-mono text-[11px] @md:inline",
                        l.cost === "Free" ? "bg-success-soft text-success-soft-foreground" : "bg-muted text-foreground/80",
                      )}
                    >
                      {l.cost}
                    </span>
                    <Switch
                      id={id}
                      ref={field.ref}
                      checked={Boolean(field.value)}
                      onCheckedChange={field.onChange}
                      aria-describedby={`${id}-desc`}
                      className="mt-0.5"
                    />
                  </li>
                )
              }}
            />
          ))}
        </ul>
      </div>

      <ForecastPanel estimate={estimate} breakdown={breakdown} actions={actions} />
    </div>
  )
}

function TierItem({ value, tier, label, description }: { value: string; tier?: ContactTier; label: string; description: string }) {
  return (
    <SelectPrimitive.Item
      value={value}
      className="relative flex w-full cursor-default flex-col items-start gap-0.5 rounded-sm py-2 pr-8 pl-2 text-sm outline-hidden select-none focus:bg-accent focus:text-accent-foreground data-[disabled]:pointer-events-none data-[disabled]:opacity-50"
    >
      <span className="absolute top-2.5 right-2 flex size-3.5 items-center justify-center">
        <SelectPrimitive.ItemIndicator>
          <CheckIcon className="size-4" />
        </SelectPrimitive.ItemIndicator>
      </span>
      <span className="flex items-center gap-2">
        {tier && <TierBadge tier={tier} size="sm" tooltip={false} />}
        <SelectPrimitive.ItemText>{label}</SelectPrimitive.ItemText>
      </span>
      <span className="text-xs text-muted-foreground">{description}</span>
    </SelectPrimitive.Item>
  )
}
