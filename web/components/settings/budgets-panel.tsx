"use client"

import { zodResolver } from "@hookform/resolvers/zod"
import { OctagonX, TriangleAlert, Wallet } from "lucide-react"
import Link from "next/link"
import { useMemo } from "react"
import { useForm, useWatch } from "react-hook-form"
import { z } from "zod"

import { EmptyState } from "@/components/app/empty-state"
import { StatusBadge } from "@/components/app/status-badge"
import { BudgetMeter, meterTone } from "@/components/settings/budget-meter"
import { SaveBar } from "@/components/settings/save-bar"
import { FormRow, MetaChip, SettingsRow } from "@/components/settings/settings-ui"
import { useOptimisticSave } from "@/components/settings/use-optimistic-save"
import { Form, FormControl, FormField } from "@/components/ui/form"
import { InputGroup, InputGroupAddon, InputGroupInput } from "@/components/ui/input-group"
import { ToggleGroup, ToggleGroupItem } from "@/components/ui/toggle-group"
import { updateAppSettingsAction } from "@/lib/data/actions"
import { formatPercent, formatUsd } from "@/lib/format"
import type { AppSettings, SpendOverview } from "@/lib/types"
import { cn } from "@/lib/utils"

/* -------------------------------------------------------------------------------------------- */
/* Form model                                                                                    */
/* -------------------------------------------------------------------------------------------- */

const money = (max: number) =>
  z
    .string()
    .trim()
    .min(1, "Enter an amount")
    .refine((v) => /^\d{1,7}(\.\d{1,2})?$/.test(v), "Use an amount like 150 or 99.50")
    .refine((v) => Number(v) <= max, `At most ${formatUsd(max, { precision: "whole" })}`)

const formSchema = z.object({
  monthly_budget: money(1_000_000),
  alert_pct: z
    .string()
    .trim()
    .refine((v) => /^\d{1,3}$/.test(v), "Use a whole percentage")
    .refine((v) => Number(v) >= 10 && Number(v) <= 100, "Between 10% and 100%"),
  default_campaign_budget: z.string().trim(),
})
type FormValues = z.infer<typeof formSchema>

const PRESETS = ["50", "75", "80", "90"]

/** Optional setting the data layer may add (see interface notes); null when unsupported. */
function defaultCampaignBudget(s: AppSettings): number | null {
  const v = (s as AppSettings & { default_campaign_budget_usd?: unknown }).default_campaign_budget_usd
  return typeof v === "number" ? v : null
}

function toValues(s: AppSettings): FormValues {
  const def = defaultCampaignBudget(s)
  return {
    monthly_budget: String(s.monthly_budget_usd),
    alert_pct: String(Math.round(s.budget_alert_threshold * 100)),
    default_campaign_budget: def === null ? "" : String(def),
  }
}

/* -------------------------------------------------------------------------------------------- */
/* Panel                                                                                         */
/* -------------------------------------------------------------------------------------------- */

export interface BudgetMonth {
  /** "November 2026" */
  label: string
  /** "Dec 1" */
  resetsOn: string
  daysLeft: number
}

export function BudgetsPanel({
  settings,
  month,
  mtd,
  projected,
  dailyRate,
  campaigns,
}: {
  settings: AppSettings
  month: BudgetMonth
  mtd: number
  /** Month-end projection at the current daily rate; null when it can't be computed. */
  projected: number | null
  /** Month-to-date spend per elapsed day. */
  dailyRate: number | null
  campaigns: SpendOverview["by_campaign"]
}) {
  const values = useMemo(() => toValues(settings), [settings])
  const supportsDefaultBudget = defaultCampaignBudget(settings) !== null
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

  // Live preview: the meter and campaign list follow the draft (when it parses).
  const budget = Number.isFinite(Number(draft.monthly_budget)) && draft.monthly_budget !== "" ? Number(draft.monthly_budget) : settings.monthly_budget_usd
  const pct = Number(draft.alert_pct)
  const threshold = Number.isFinite(pct) && pct >= 10 && pct <= 100 ? pct / 100 : settings.budget_alert_threshold

  function buildPatch(v: FormValues, base: FormValues | undefined): Partial<AppSettings> {
    const patch: Partial<AppSettings> & { default_campaign_budget_usd?: number } = {}
    if (!base || Number(base.monthly_budget) !== Number(v.monthly_budget)) patch.monthly_budget_usd = Number(v.monthly_budget)
    if (!base || Number(base.alert_pct) !== Number(v.alert_pct)) patch.budget_alert_threshold = Number(v.alert_pct) / 100
    if (supportsDefaultBudget && v.default_campaign_budget !== "" && (!base || Number(base.default_campaign_budget) !== Number(v.default_campaign_budget))) {
      patch.default_campaign_budget_usd = Number(v.default_campaign_budget)
    }
    return patch
  }

  const dirtyCount = defaults ? Object.keys(buildPatch(draft, defaults)).length : 0

  function submit() {
    void form.handleSubmit(onSubmit)()
  }

  function onSubmit(v: FormValues) {
    const patch = buildPatch(v, defaults)
    void save({
      draft: v,
      tasks: [{ key: "settings", label: "Budgets", run: () => updateAppSettingsAction(patch) }],
      success: "Budget settings saved",
      description: "Alerts use the new limits from now on.",
      rebuildDefaults: (prev) => prev,
      onRetry: submit,
    })
  }

  const ratio = budget > 0 ? mtd / budget : 0
  const tone = meterTone(ratio, threshold)
  const sorted = [...campaigns].sort((a, b) => (b.budget_usd > 0 ? b.spend_usd / b.budget_usd : 0) - (a.budget_usd > 0 ? a.spend_usd / a.budget_usd : 0))

  return (
    <Form {...form}>
      <form onSubmit={form.handleSubmit(onSubmit)} className="flex flex-col gap-6" noValidate>
        {/* Month to date ------------------------------------------------------------------- */}
        <section aria-labelledby="mtd-title" className="flex flex-col gap-5 rounded-xl border bg-card p-5">
          <div className="flex flex-wrap items-start justify-between gap-3">
            <div className="flex flex-col gap-1">
              <h2 id="mtd-title" className="text-label">
                Month to date · {month.label}
              </h2>
              <p className="flex flex-wrap items-baseline gap-x-2">
                <span className="text-3xl font-semibold tracking-tight">{formatUsd(mtd)}</span>
                <span className="text-sm text-muted-foreground">of {formatUsd(budget)} monthly budget</span>
              </p>
            </div>
            <span className="text-xs text-muted-foreground">
              Resets {month.resetsOn} · {month.daysLeft} {month.daysLeft === 1 ? "day" : "days"} left
            </span>
          </div>
          <div className="flex flex-col gap-2">
            <BudgetMeter spent={mtd} budget={budget} threshold={threshold} label="Month-to-date spend against the monthly budget" />
            <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-muted-foreground">
              <span className={cn("inline-flex items-center gap-1 font-medium", tone === "alert" && "text-warning-soft-foreground", tone === "over" && "text-danger-soft-foreground")}>
                {tone === "alert" && <TriangleAlert aria-hidden className="size-3.5 text-warning" />}
                {tone === "over" && <OctagonX aria-hidden className="size-3.5 text-danger" />}
                {formatPercent(ratio, { digits: ratio < 0.1 ? 1 : 0 })} used
                {tone === "alert" && " · past the alert threshold"}
                {tone === "over" && " · budget reached"}
              </span>
              <span className="inline-flex items-center gap-1.5">
                <span aria-hidden className="inline-block h-3 w-0.5 rounded-full bg-foreground/60" />
                Alert at {formatPercent(threshold)} ({formatUsd(budget * threshold)})
              </span>
            </div>
          </div>
          <dl className="grid gap-4 border-t pt-4 sm:grid-cols-3">
            <div className="flex flex-col gap-0.5">
              <dt className="text-label">Remaining</dt>
              <dd className="text-lg font-semibold">{formatUsd(Math.max(0, budget - mtd))}</dd>
            </div>
            <div className="flex flex-col gap-0.5">
              <dt className="text-label">Projected month-end</dt>
              <dd className="flex items-baseline gap-2 text-lg font-semibold">
                {formatUsd(projected)}
                {projected !== null && projected > budget && (
                  <span className="inline-flex items-center gap-1 text-xs font-medium text-danger-soft-foreground">
                    <TriangleAlert aria-hidden className="size-3.5 text-danger" />
                    {formatUsd(projected - budget)} over
                  </span>
                )}
              </dd>
            </div>
            <div className="flex flex-col gap-0.5">
              <dt className="text-label">Daily rate</dt>
              <dd className="text-lg font-semibold">{formatUsd(dailyRate)}</dd>
            </div>
          </dl>
        </section>

        {/* Limits form ---------------------------------------------------------------------- */}
        <section aria-labelledby="limits-title" className="flex flex-col gap-4 rounded-xl border bg-card p-5">
          <div className="flex flex-col gap-0.5">
            <h2 id="limits-title" className="text-section-title">
              Limits and alerts
            </h2>
            <p className="text-sm text-muted-foreground">Budgets are hard caps: the gateway checks them before every paid call.</p>
          </div>
          <div className="flex flex-col">
            <FormField
              control={form.control}
              name="monthly_budget"
              render={({ field }) => (
                <FormRow label="Monthly budget" description="Total vendor spend allowed across all campaigns in a calendar month.">
                  <InputGroup className="max-w-48">
                    <InputGroupAddon>$</InputGroupAddon>
                    <FormControl>
                      <InputGroupInput {...field} inputMode="decimal" autoComplete="off" className="tabular-nums" disabled={saving} />
                    </FormControl>
                    <InputGroupAddon align="inline-end">USD</InputGroupAddon>
                  </InputGroup>
                </FormRow>
              )}
            />
            <FormField
              control={form.control}
              name="alert_pct"
              render={({ field }) => (
                <FormRow
                  label="Alert threshold"
                  description="Warn when a campaign, or this month's total, reaches this share of its budget."
                  aside={`Alerts at ${formatUsd(budget * threshold)} of the monthly budget.`}
                >
                  <div className="flex flex-wrap items-center gap-2">
                    <InputGroup className="w-24">
                      <FormControl>
                        <InputGroupInput {...field} inputMode="numeric" autoComplete="off" className="tabular-nums" disabled={saving} />
                      </FormControl>
                      <InputGroupAddon align="inline-end">%</InputGroupAddon>
                    </InputGroup>
                    <ToggleGroup
                      type="single"
                      variant="outline"
                      size="sm"
                      value={PRESETS.includes(field.value) ? field.value : ""}
                      onValueChange={(v) => v && form.setValue("alert_pct", v, { shouldDirty: true, shouldValidate: true })}
                      aria-label="Threshold presets"
                      disabled={saving}
                    >
                      {PRESETS.map((p) => (
                        <ToggleGroupItem key={p} value={p} className="px-2.5 text-xs tabular-nums" aria-label={`${p} percent`}>
                          {p}%
                        </ToggleGroupItem>
                      ))}
                    </ToggleGroup>
                  </div>
                </FormRow>
              )}
            />
            {supportsDefaultBudget ? (
              <FormField
                control={form.control}
                name="default_campaign_budget"
                render={({ field }) => (
                  <FormRow label="Default campaign budget" description="Pre-fills the budget step of the campaign wizard.">
                    <InputGroup className="max-w-48">
                      <InputGroupAddon>$</InputGroupAddon>
                      <FormControl>
                        <InputGroupInput {...field} inputMode="decimal" autoComplete="off" className="tabular-nums" disabled={saving} />
                      </FormControl>
                    </InputGroup>
                  </FormRow>
                )}
              />
            ) : (
              <SettingsRow
                title={
                  <span className="inline-flex items-center gap-2">
                    Default campaign budget <MetaChip>Soon</MetaChip>
                  </span>
                }
                description="Pre-fills the budget step of the campaign wizard. Set each campaign's cap in the wizard for now."
              >
                <InputGroup className="max-w-48" data-disabled="true">
                  <InputGroupAddon>$</InputGroupAddon>
                  <InputGroupInput value="15.00" readOnly disabled aria-label="Default campaign budget (not editable yet)" className="tabular-nums" />
                </InputGroup>
              </SettingsRow>
            )}
            <SettingsRow title="Hard stop" description="At 100% a campaign stops and shows Budget blocked. Raise its budget on the campaign page to resume.">
              <p className="inline-flex items-center gap-2 text-sm">
                <StatusBadge kind="campaign" status="budget_blocked" />
                at 100% of budget
              </p>
            </SettingsRow>
          </div>
        </section>

        {/* Campaign budgets ----------------------------------------------------------------- */}
        <section aria-labelledby="campaign-budgets-title" className="flex flex-col gap-4 rounded-xl border bg-card p-5">
          <div className="flex flex-wrap items-end justify-between gap-2">
            <div className="flex flex-col gap-0.5">
              <h2 id="campaign-budgets-title" className="text-section-title">
                Campaign budgets
              </h2>
              <p className="text-sm text-muted-foreground">Spend against each campaign&apos;s cap, highest usage first.</p>
            </div>
          </div>
          {sorted.length === 0 ? (
            <EmptyState icon={Wallet} size="sm" title="No campaigns yet" description="Budgets appear here once you create a campaign." />
          ) : (
            <ul className="flex flex-col divide-y">
              {sorted.map((c) => {
                const r = c.budget_usd > 0 ? c.spend_usd / c.budget_usd : 0
                const t = meterTone(r, threshold)
                return (
                  <li key={c.campaign_id} className="grid items-center gap-x-6 gap-y-2 py-3 first:pt-0 last:pb-0 md:grid-cols-[minmax(0,1.2fr)_minmax(0,1fr)_12.5rem]">
                    <div className="flex min-w-0 items-center gap-2">
                      <Link
                        href={`/campaigns/${c.campaign_id}`}
                        className="truncate rounded-sm text-sm font-medium outline-none hover:underline focus-visible:ring-[3px] focus-visible:ring-ring/50"
                      >
                        {c.name}
                      </Link>
                      <StatusBadge kind="campaign" status={c.status} variant="plain" size="sm" />
                    </div>
                    <BudgetMeter spent={c.spend_usd} budget={c.budget_usd} threshold={threshold} size="sm" label={`${c.name} spend against budget`} />
                    <div className="flex items-center justify-between gap-2 text-sm tabular-nums md:justify-end">
                      <span className="whitespace-nowrap">
                        {formatUsd(c.spend_usd)} <span className="text-muted-foreground">/ {formatUsd(c.budget_usd)}</span>
                      </span>
                      <span
                        className={cn(
                          "inline-flex w-14 items-center justify-end gap-1 text-xs font-medium",
                          t === "ok" && "text-muted-foreground",
                          t === "alert" && "text-warning-soft-foreground",
                          t === "over" && "text-danger-soft-foreground",
                        )}
                      >
                        {t === "alert" && <TriangleAlert aria-hidden className="size-3 text-warning" />}
                        {t === "over" && <OctagonX aria-hidden className="size-3 text-danger" />}
                        {formatPercent(Math.min(r, 9.99))}
                        {t !== "ok" && <span className="sr-only">{t === "over" ? ", budget reached" : ", past the alert threshold"}</span>}
                      </span>
                    </div>
                  </li>
                )
              })}
            </ul>
          )}
        </section>

        <SaveBar dirtyCount={dirtyCount} saving={saving} onDiscard={() => form.reset()} onSave={submit} />
      </form>
    </Form>
  )
}
