"use client"

import { zodResolver } from "@hookform/resolvers/zod"
import { useForm, useWatch } from "react-hook-form"
import { toast } from "sonner"
import { z } from "zod"

import { Button } from "@/components/ui/button"
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog"
import { Field, FieldDescription, FieldError, FieldGroup, FieldLabel } from "@/components/ui/field"
import { InputGroup, InputGroupAddon, InputGroupInput, InputGroupText } from "@/components/ui/input-group"
import { Spinner } from "@/components/ui/spinner"
import { updateCampaignLimitsAction } from "@/lib/data/actions"
import { formatUsd } from "@/lib/format"

const limitsSchema = z.object({
  budget_usd: z.number({ error: "Enter a budget" }).min(0, "Budget can't be negative").max(100_000, "Budget is capped at $100,000"),
  lead_target: z.number({ error: "Enter a lead target" }).int("Use a whole number").min(1, "At least 1 lead").max(10_000, "At most 10,000 leads"),
  max_cpl_usd: z.number().positive("Must be more than $0").max(1_000, "At most $1,000").nullable(),
})
type LimitsValues = z.infer<typeof limitsSchema>

export function LimitsDialog({
  open,
  onOpenChange,
  campaignId,
  spendUsd,
  defaults,
  onSaved,
}: {
  open: boolean
  onOpenChange: (open: boolean) => void
  campaignId: string
  spendUsd: number
  defaults: LimitsValues
  /** Called after a successful save with the new values. */
  onSaved?: (v: LimitsValues) => void
}) {
  const form = useForm<LimitsValues>({ resolver: zodResolver(limitsSchema), defaultValues: defaults, values: open ? defaults : undefined })
  const { errors, isSubmitting } = form.formState

  async function onSubmit(values: LimitsValues) {
    const res = await updateCampaignLimitsAction(campaignId, values)
    if (!res.ok) {
      toast.error("Limits not saved", { description: res.error })
      return
    }
    toast.success("Limits updated", { description: `Budget ${formatUsd(values.budget_usd)} · target ${values.lead_target} leads` })
    onOpenChange(false)
    onSaved?.(values)
  }

  const budget = useWatch({ control: form.control, name: "budget_usd" })
  const belowSpend = Number.isFinite(budget) && budget <= spendUsd

  return (
    <Dialog open={open} onOpenChange={(v) => !isSubmitting && onOpenChange(v)}>
      <DialogContent className="sm:max-w-md">
        <DialogHeader>
          <DialogTitle>Budget and lead target</DialogTitle>
          <DialogDescription>
            {formatUsd(spendUsd)} spent so far. The pipeline stops releasing orgs when spend reaches the budget.
          </DialogDescription>
        </DialogHeader>
        <form id="limits-form" onSubmit={form.handleSubmit(onSubmit)} noValidate>
          <FieldGroup>
            <Field data-invalid={Boolean(errors.budget_usd) || undefined}>
              <FieldLabel htmlFor="limits-budget">Budget</FieldLabel>
              <InputGroup>
                <InputGroupAddon>
                  <InputGroupText>$</InputGroupText>
                </InputGroupAddon>
                <InputGroupInput
                  id="limits-budget"
                  type="number"
                  inputMode="decimal"
                  step="0.5"
                  min={0}
                  aria-invalid={Boolean(errors.budget_usd) || undefined}
                  aria-describedby="limits-budget-hint"
                  {...form.register("budget_usd", { valueAsNumber: true })}
                />
                <InputGroupAddon align="inline-end">
                  <InputGroupText>USD</InputGroupText>
                </InputGroupAddon>
              </InputGroup>
              <FieldDescription id="limits-budget-hint">
                {belowSpend ? "At or below current spend: the campaign stays blocked." : "Raise it above spend to resume a budget-blocked run."}
              </FieldDescription>
              <FieldError errors={[errors.budget_usd]} />
            </Field>
            <Field data-invalid={Boolean(errors.lead_target) || undefined}>
              <FieldLabel htmlFor="limits-target">Lead target</FieldLabel>
              <InputGroupInputStandalone
                id="limits-target"
                invalid={Boolean(errors.lead_target)}
                suffix="leads"
                {...form.register("lead_target", { valueAsNumber: true })}
              />
              <FieldError errors={[errors.lead_target]} />
            </Field>
            <Field data-invalid={Boolean(errors.max_cpl_usd) || undefined}>
              <FieldLabel htmlFor="limits-cpl">Max cost per lead</FieldLabel>
              <InputGroup>
                <InputGroupAddon>
                  <InputGroupText>$</InputGroupText>
                </InputGroupAddon>
                <InputGroupInput
                  id="limits-cpl"
                  type="number"
                  inputMode="decimal"
                  step="0.01"
                  min={0}
                  placeholder="No limit"
                  aria-invalid={Boolean(errors.max_cpl_usd) || undefined}
                  {...form.register("max_cpl_usd", { setValueAs: (v: string) => (v === "" || v === null ? null : Number(v)) })}
                />
              </InputGroup>
              <FieldDescription>Optional. Leave empty for no per-lead cap.</FieldDescription>
              <FieldError errors={[errors.max_cpl_usd]} />
            </Field>
          </FieldGroup>
        </form>
        <DialogFooter>
          <Button variant="outline" onClick={() => onOpenChange(false)} disabled={isSubmitting}>
            Cancel
          </Button>
          <Button type="submit" form="limits-form" disabled={isSubmitting}>
            {isSubmitting && <Spinner />}
            Save limits
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}

function InputGroupInputStandalone({ invalid, suffix, ...props }: React.ComponentProps<"input"> & { invalid?: boolean; suffix: string }) {
  return (
    <InputGroup>
      <InputGroupInput type="number" inputMode="numeric" step="1" min={1} aria-invalid={invalid || undefined} {...props} />
      <InputGroupAddon align="inline-end">
        <InputGroupText>{suffix}</InputGroupText>
      </InputGroupAddon>
    </InputGroup>
  )
}
