"use client"

import { Check, FlaskConical, ShieldCheck } from "lucide-react"
import { RadioGroup as RadioGroupPrimitive } from "radix-ui"
import { Controller, useFormContext } from "react-hook-form"

import { countryLang } from "@/lib/countries"
import type { CountryPack } from "@/lib/types"
import { cn } from "@/lib/utils"

import { languageLine, type WizardValues } from "./wizard-model"
import { InlineError, selectableCard } from "./wizard-ui"

/** Step 1: one country pack (radio cards; arrow keys move, Enter continues). */
export function StepCountry({ countries }: { countries: CountryPack[] }) {
  const { control } = useFormContext<WizardValues>()
  return (
    <Controller
      control={control}
      name="country"
      render={({ field, fieldState }) => (
        <div className="flex flex-col gap-3">
          <RadioGroupPrimitive.Root
            ref={field.ref}
            value={field.value}
            onValueChange={(v) => field.onChange(v)}
            aria-label="Country pack"
            aria-invalid={fieldState.invalid || undefined}
            className="grid gap-2.5 @md:grid-cols-2 @3xl:grid-cols-3"
          >
            {countries.map((c) => (
              <RadioGroupPrimitive.Item
                key={c.code}
                value={c.code}
                aria-label={`${c.name}: ${languageLine(c)}, ${c.pack_status === "seeded" ? "reviewed" : "draft"} pack`}
                data-step-autofocus={field.value === c.code ? "" : undefined}
                className={cn(selectableCard, "items-start gap-3 p-3.5")}
              >
                <span aria-hidden className="mt-0.5 text-2xl leading-none">
                  {c.flag}
                </span>
                <span className="flex min-w-0 flex-1 flex-col gap-0.5">
                  <span className="text-sm font-semibold text-balance">
                    {c.name} <span className="ml-1 font-mono text-[11px] font-normal text-muted-foreground">{c.code}</span>
                  </span>
                  <span lang={countryLang(c.code, c.primary_script)} className="truncate text-xs text-muted-foreground">
                    {c.name_local}
                  </span>
                  <span className="mt-1.5 text-xs text-foreground/80">{languageLine(c)}</span>
                  <span className="mt-1.5 flex flex-wrap items-center gap-x-1.5 gap-y-0.5 text-[11px] text-muted-foreground">
                    {c.pack_status === "seeded" ? (
                      <span className="inline-flex items-center gap-1 whitespace-nowrap">
                        <ShieldCheck aria-hidden className="size-3.5 text-success" />
                        Reviewed pack
                      </span>
                    ) : (
                      <span className="inline-flex items-center gap-1 whitespace-nowrap" title="Lexicon and job titles are drafted by the compile step. Review them before approving.">
                        <FlaskConical aria-hidden className="size-3.5 text-warning" />
                        Draft pack
                      </span>
                    )}
                    <span aria-hidden>·</span>
                    <span className="whitespace-nowrap">
                      {c.registries.length} {c.registries.length === 1 ? "registry" : "registries"}
                    </span>
                  </span>
                </span>
                <span
                  aria-hidden
                  className="flex size-5 shrink-0 items-center justify-center rounded-full border border-input transition-colors group-data-[state=checked]/card:border-primary group-data-[state=checked]/card:bg-primary group-data-[state=checked]/card:text-primary-foreground"
                >
                  <RadioGroupPrimitive.Indicator forceMount className="data-[state=unchecked]:hidden">
                    <Check className="size-3.5" />
                  </RadioGroupPrimitive.Indicator>
                </span>
              </RadioGroupPrimitive.Item>
            ))}
          </RadioGroupPrimitive.Root>
          <InlineError message={fieldState.error?.message} />
        </div>
      )}
    />
  )
}
