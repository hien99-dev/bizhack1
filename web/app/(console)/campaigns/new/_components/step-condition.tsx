"use client"

import { CalendarClock, FileSearch, Quote, Sparkles } from "lucide-react"
import { RadioGroup as RadioGroupPrimitive } from "radix-ui"
import { Controller, useFormContext, useWatch } from "react-hook-form"

import { KeyboardShortcut } from "@/components/app/keyboard-shortcut"
import { Textarea } from "@/components/ui/textarea"
import { cn } from "@/lib/utils"

import { CONDITION_TEMPLATES, EXAMPLE_EVIDENCE, RECENCY_OPTIONS, type WizardValues } from "./wizard-model"
import { FieldHeading, InlineError, selectableCard } from "./wizard-ui"

const MAX_CHARS = 600

/** Step 3: the natural-language condition, recency window and what counts as evidence. */
export function StepCondition() {
  const { control, register, setValue, formState } = useFormContext<WizardValues>()
  const text = useWatch({ control, name: "condition_text" }) ?? ""
  const country = useWatch({ control, name: "country" })
  const recency = useWatch({ control, name: "recency_months" })
  const example = EXAMPLE_EVIDENCE[country]
  const error = formState.errors.condition_text?.message

  return (
    <div className="flex flex-col gap-6">
      <div className="flex flex-col gap-2">
        <FieldHeading id="condition-label" hint="Plain language. One sentence is enough.">
          <label htmlFor="condition_text">Qualifies when the organisation…</label>
        </FieldHeading>
        <div className="flex flex-wrap items-center gap-1.5" role="group" aria-label="Condition templates">
          <span className="mr-1 flex items-center gap-1 text-xs text-muted-foreground">
            <Sparkles aria-hidden className="size-3.5" />
            Templates
          </span>
          {CONDITION_TEMPLATES.map((t) => {
            const active = text.trim().toLowerCase() === t.toLowerCase()
            return (
              <button
                key={t}
                type="button"
                aria-pressed={active}
                // Keep focus (and the caret) in the textarea: no blur validation, no layout shift mid-click.
                onMouseDown={(e) => e.preventDefault()}
                onClick={() => setValue("condition_text", t, { shouldDirty: true, shouldValidate: Boolean(error), shouldTouch: true })}
                className={cn(
                  "inline-flex h-7 items-center rounded-full border px-2.5 text-xs font-medium transition-colors outline-none focus-visible:ring-[3px] focus-visible:ring-ring/50",
                  active ? "border-primary bg-brand-soft text-brand-soft-foreground" : "bg-card text-foreground/80 hover:bg-accent hover:text-foreground",
                )}
              >
                {t}
              </button>
            )
          })}
        </div>
        <div className="relative">
          <Textarea
            id="condition_text"
            data-step-autofocus
            rows={4}
            maxLength={MAX_CHARS}
            placeholder="e.g. Runs events or activities for kids or families"
            aria-invalid={Boolean(error) || undefined}
            aria-describedby="condition-help condition-count"
            className="min-h-28 resize-y pb-8 text-[15px] leading-6 md:text-[15px]"
            {...register("condition_text")}
          />
          <div className="pointer-events-none absolute inset-x-3 bottom-2 flex items-center justify-between text-[11px] text-muted-foreground">
            <span className="flex items-center gap-1">
              <KeyboardShortcut keys="mod+enter" /> to continue
            </span>
            <span id="condition-count" className={cn("tabular-nums", text.length > MAX_CHARS * 0.9 && "text-warning-soft-foreground")}>
              {text.length} / {MAX_CHARS}
            </span>
          </div>
        </div>
        <InlineError message={error} />
      </div>

      <Controller
        control={control}
        name="recency_months"
        render={({ field }) => (
          <div className="flex flex-col gap-2">
            <FieldHeading id="recency-label" hint="Evidence must be dated inside this window (or upcoming).">
              Recency window
            </FieldHeading>
            <RadioGroupPrimitive.Root
              ref={field.ref}
              aria-labelledby="recency-label"
              value={String(field.value)}
              onValueChange={(v) => field.onChange(Number(v))}
              className="grid gap-2 @md:grid-cols-3"
            >
              {RECENCY_OPTIONS.map((o) => (
                <RadioGroupPrimitive.Item key={o.months} value={String(o.months)} className={cn(selectableCard, "items-center gap-3 px-3 py-2.5")}>
                  <CalendarClock aria-hidden className="size-4 shrink-0 text-muted-foreground group-data-[state=checked]/card:text-brand" />
                  <span className="flex flex-col">
                    <span className="text-sm font-medium">{o.label}</span>
                    <span className="text-xs text-muted-foreground">{o.hint}</span>
                  </span>
                </RadioGroupPrimitive.Item>
              ))}
            </RadioGroupPrimitive.Root>
          </div>
        )}
      />

      <div id="condition-help" className="grid gap-4 rounded-lg border bg-muted/30 p-4 @2xl:grid-cols-[1fr_1.1fr]">
        <div className="flex flex-col gap-2">
          <h3 className="flex items-center gap-1.5 text-sm font-medium">
            <FileSearch aria-hidden className="size-4 text-brand" />
            What counts as evidence
          </h3>
          <ul className="flex list-disc flex-col gap-1 pl-5 text-sm text-muted-foreground marker:text-muted-foreground/60">
            <li>A verbatim quote from the organisation’s own website, Facebook or Instagram, an event listing or a registry entry.</li>
            <li>Dated within the last {recency} months, or an upcoming date.</li>
            <li>The organisation runs or hosts the activity itself, not just lists or sponsors it.</li>
            <li>Every quote is checked against the source text and kept in the original language with an English translation.</li>
          </ul>
        </div>
        <figure className="flex flex-col gap-2 rounded-md border bg-card p-3">
          <figcaption className="flex items-center gap-1.5 text-xs text-muted-foreground">
            <Quote aria-hidden className="size-3.5" />
            Example of a qualifying quote (fictional)
          </figcaption>
          <blockquote lang={example.lang} className="border-l-2 border-brand/50 pl-3 text-[15px] leading-6 text-pretty">
            “{example.orig}”
          </blockquote>
          <p lang="en" className="pl-3 text-sm text-muted-foreground">
            <span className="sr-only">English translation: </span>
            {example.en}
          </p>
        </figure>
      </div>
    </div>
  )
}
