"use client"

import { zodResolver } from "@hookform/resolvers/zod"
import { useMemo } from "react"
import { useForm, useWatch } from "react-hook-form"
import { z } from "zod"

import { SaveBar } from "@/components/settings/save-bar"
import { FormRow } from "@/components/settings/settings-ui"
import { useOptimisticSave } from "@/components/settings/use-optimistic-save"
import { Form, FormControl, FormField } from "@/components/ui/form"
import { Input } from "@/components/ui/input"
import { InputGroup, InputGroupAddon, InputGroupInput } from "@/components/ui/input-group"
import { RadioGroup, RadioGroupItem } from "@/components/ui/radio-group"
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select"
import { updateAppSettingsAction } from "@/lib/data/actions"
import { COUNTRIES } from "@/lib/countries"
import { COUNTRY_CODES, LINKEDIN_MODES, type AppSettings, type CountryCode, type LinkedInMode } from "@/lib/types"
import { cn } from "@/lib/utils"

/* -------------------------------------------------------------------------------------------- */
/* Form model                                                                                    */
/* -------------------------------------------------------------------------------------------- */

const percent = (min: number, msg: string) =>
  z
    .string()
    .trim()
    .refine((v) => /^\d{1,3}(\.\d)?$/.test(v), "Use a percentage like 5 or 92.5")
    .refine((v) => Number(v) >= min && Number(v) <= 100, msg)

const formSchema = z.object({
  workspace_name: z.string().trim().min(1, "Give the workspace a name").max(80, "Keep it under 80 characters"),
  default_country: z.enum(COUNTRY_CODES),
  default_linkedin_mode: z.enum(LINKEDIN_MODES),
  default_recency_months: z
    .string()
    .trim()
    .refine((v) => /^\d{1,2}$/.test(v), "Whole months only")
    .refine((v) => Number(v) >= 1 && Number(v) <= 60, "Between 1 and 60 months"),
  qa_sample_rate: percent(0, "Between 0% and 100%"),
  qa_min_precision: percent(0, "Between 0% and 100%"),
})
type FormValues = z.infer<typeof formSchema>

const pct = (ratio: number) => String(Math.round(ratio * 1000) / 10)

function toValues(s: AppSettings): FormValues {
  return {
    workspace_name: s.workspace_name,
    default_country: s.default_country,
    default_linkedin_mode: s.default_linkedin_mode,
    default_recency_months: String(s.default_recency_months),
    qa_sample_rate: pct(s.qa_sample_rate),
    qa_min_precision: pct(s.qa_min_precision),
  }
}

function toPatch(v: FormValues, base: FormValues | undefined): Partial<AppSettings> {
  const patch: Partial<AppSettings> = {}
  const changed = <K extends keyof FormValues>(k: K) => !base || base[k] !== v[k]
  if (changed("workspace_name")) patch.workspace_name = v.workspace_name.trim()
  if (changed("default_country")) patch.default_country = v.default_country
  if (changed("default_linkedin_mode")) patch.default_linkedin_mode = v.default_linkedin_mode
  if (!base || Number(base.default_recency_months) !== Number(v.default_recency_months)) patch.default_recency_months = Number(v.default_recency_months)
  if (!base || Number(base.qa_sample_rate) !== Number(v.qa_sample_rate)) patch.qa_sample_rate = Number(v.qa_sample_rate) / 100
  if (!base || Number(base.qa_min_precision) !== Number(v.qa_min_precision)) patch.qa_min_precision = Number(v.qa_min_precision) / 100
  return patch
}

const LINKEDIN_OPTIONS: { value: LinkedInMode; title: string; description: string }[] = [
  { value: "xray", title: "X-ray", description: "Google X-ray search plus a manual queue. Cheapest; no LinkedIn account needed." },
  { value: "apify", title: "Apify", description: "Profile search by name. About $0.004 per search plus $0.002 per profile." },
  { value: "off", title: "Off", description: "Skip LinkedIn. People come from websites and registries only." },
]

/* -------------------------------------------------------------------------------------------- */
/* Component                                                                                     */
/* -------------------------------------------------------------------------------------------- */

export function GeneralSettingsForm({ settings }: { settings: AppSettings }) {
  const values = useMemo(() => toValues(settings), [settings])
  const form = useForm<FormValues>({
    resolver: zodResolver(formSchema),
    defaultValues: values,
    values,
    resetOptions: { keepDirtyValues: true },
    mode: "onTouched",
  })
  const { saving, save } = useOptimisticSave(form)
  const draft = useWatch({ control: form.control }) as FormValues
  const defaults = form.formState.defaultValues as FormValues | undefined
  const dirtyCount = defaults ? Object.keys(toPatch(draft, defaults)).length : 0

  function submit() {
    void form.handleSubmit(onSubmit)()
  }

  function onSubmit(v: FormValues) {
    const patch = toPatch(v, defaults)
    void save({
      draft: v,
      tasks: [{ key: "settings", label: "Workspace settings", run: () => updateAppSettingsAction(patch) }],
      success: "Settings saved",
      description: "New campaigns use the updated defaults.",
      rebuildDefaults: (prev) => prev,
      onRetry: submit,
    })
  }

  return (
    <Form {...form}>
      <form onSubmit={form.handleSubmit(onSubmit)} className="flex flex-col gap-6" noValidate>
        <Card title="Workspace" description="Shown in the sidebar and on exports.">
          <FormField
            control={form.control}
            name="workspace_name"
            render={({ field }) => (
              <FormRow label="Workspace name">
                <FormControl>
                  <Input {...field} autoComplete="organization" disabled={saving} />
                </FormControl>
              </FormRow>
            )}
          />
        </Card>

        <Card title="Campaign defaults" description="Pre-filled in the new-campaign wizard. Existing campaigns keep their own values.">
          <FormField
            control={form.control}
            name="default_country"
            render={({ field }) => (
              <FormRow label="Default country" description="The country pack selected first: languages, scripts, registries and lexicons.">
                <Select value={field.value} onValueChange={(v) => field.onChange(v as CountryCode)} disabled={saving}>
                  <FormControl>
                    <SelectTrigger className="w-full" onBlur={field.onBlur}>
                      <SelectValue>
                        <CountryOption code={field.value} />
                      </SelectValue>
                    </SelectTrigger>
                  </FormControl>
                  <SelectContent className="max-h-80">
                    {COUNTRIES.map((c) => (
                      <SelectItem key={c.code} value={c.code}>
                        <CountryOption code={c.code} />
                      </SelectItem>
                    ))}
                  </SelectContent>
                </Select>
              </FormRow>
            )}
          />
          <FormField
            control={form.control}
            name="default_linkedin_mode"
            render={({ field }) => (
              <FormRow label="Default LinkedIn mode" description="How the people step searches LinkedIn. Each campaign can override it.">
                <FormControl>
                  <RadioGroup value={field.value} onValueChange={(v) => field.onChange(v as LinkedInMode)} aria-label="Default LinkedIn mode" className="gap-2" disabled={saving}>
                    {LINKEDIN_OPTIONS.map((o) => (
                      <label
                        key={o.value}
                        className={cn(
                          "flex cursor-pointer items-start gap-3 rounded-lg border p-3 transition-colors hover:bg-accent/50",
                          "has-[[data-state=checked]]:border-primary has-[[data-state=checked]]:bg-brand-soft/50",
                          "has-[:focus-visible]:ring-[3px] has-[:focus-visible]:ring-ring/50",
                        )}
                      >
                        <RadioGroupItem value={o.value} className="mt-0.5" />
                        <span className="flex flex-col gap-0.5">
                          <span className="text-sm font-medium">{o.title}</span>
                          <span className="text-xs text-muted-foreground">{o.description}</span>
                        </span>
                      </label>
                    ))}
                  </RadioGroup>
                </FormControl>
              </FormRow>
            )}
          />
          <FormField
            control={form.control}
            name="default_recency_months"
            render={({ field }) => (
              <FormRow label="Recency window" description="A YES verdict needs dated evidence from within this window.">
                <InputGroup className="max-w-40">
                  <FormControl>
                    <InputGroupInput {...field} inputMode="numeric" autoComplete="off" className="tabular-nums" disabled={saving} />
                  </FormControl>
                  <InputGroupAddon align="inline-end">months</InputGroupAddon>
                </InputGroup>
              </FormRow>
            )}
          />
        </Card>

        <Card title="Quality assurance" description="Human review of a sample of leads before they count toward a target.">
          <FormField
            control={form.control}
            name="qa_sample_rate"
            render={({ field }) => (
              <FormRow label="QA sample rate" description="Share of leads sent to review, plus every escalated YES verdict.">
                <InputGroup className="max-w-32">
                  <FormControl>
                    <InputGroupInput {...field} inputMode="decimal" autoComplete="off" className="tabular-nums" disabled={saving} />
                  </FormControl>
                  <InputGroupAddon align="inline-end">%</InputGroupAddon>
                </InputGroup>
              </FormRow>
            )}
          />
          <FormField
            control={form.control}
            name="qa_min_precision"
            render={({ field }) => (
              <FormRow label="Minimum precision" description="Pause a campaign when reviewed precision drops below this.">
                <InputGroup className="max-w-32">
                  <FormControl>
                    <InputGroupInput {...field} inputMode="decimal" autoComplete="off" className="tabular-nums" disabled={saving} />
                  </FormControl>
                  <InputGroupAddon align="inline-end">%</InputGroupAddon>
                </InputGroup>
              </FormRow>
            )}
          />
        </Card>

        <SaveBar dirtyCount={dirtyCount} saving={saving} onDiscard={() => form.reset()} onSave={submit} />
      </form>
    </Form>
  )
}

function CountryOption({ code }: { code: CountryCode }) {
  const c = COUNTRIES.find((x) => x.code === code)
  if (!c) return <>{code}</>
  return (
    <span className="flex min-w-0 items-center gap-2">
      <span aria-hidden>{c.flag}</span>
      <span className="truncate">{c.name}</span>
      <span className="truncate text-muted-foreground" lang={c.languages[0]?.code}>
        {c.name_local}
      </span>
      {c.pack_status === "draft" && <span className="text-xs text-muted-foreground">· draft pack</span>}
    </span>
  )
}

function Card({ title, description, children }: { title: string; description?: string; children: React.ReactNode }) {
  const id = `general-${title.toLowerCase().replaceAll(" ", "-")}`
  return (
    <section aria-labelledby={id} className="flex flex-col gap-4 rounded-xl border bg-card p-5">
      <div className="flex flex-col gap-0.5">
        <h2 id={id} className="text-section-title">
          {title}
        </h2>
        {description && <p className="text-sm text-muted-foreground">{description}</p>}
      </div>
      <div className="flex flex-col">{children}</div>
    </section>
  )
}
