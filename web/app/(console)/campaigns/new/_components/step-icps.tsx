"use client"

import { Search, X } from "lucide-react"
import { useState } from "react"
import { useFormContext, useWatch } from "react-hook-form"

import { Button } from "@/components/ui/button"
import { Checkbox } from "@/components/ui/checkbox"
import { InputGroup, InputGroupAddon, InputGroupButton, InputGroupInput } from "@/components/ui/input-group"
import { Skeleton } from "@/components/ui/skeleton"
import { getCountry } from "@/lib/countries"
import { formatNumber } from "@/lib/format"
import { matchesQuery } from "@/lib/translit"
import type { IcpDef, IcpKey, UniverseEstimate } from "@/lib/types"
import { cn } from "@/lib/utils"

import type { IcpUniverse } from "../actions"
import { UniversePanel } from "./universe-panel"
import type { AsyncValue } from "./use-universe"
import { ICP_GROUPS, icpGroup, type WizardValues } from "./wizard-model"
import { InlineError } from "./wizard-ui"

const MAX_ICPS = 8

/** Step 2: searchable, grouped multi-select of organisation types with live universe counts. */
export function StepIcps({
  icps,
  breakdown,
  estimate,
}: {
  icps: IcpDef[]
  breakdown: AsyncValue<Map<IcpKey, IcpUniverse>>
  estimate: AsyncValue<UniverseEstimate>
}) {
  const { control, setValue, formState } = useFormContext<WizardValues>()
  const selected = useWatch({ control, name: "icp_keys" })
  const country = useWatch({ control, name: "country" })
  const [query, setQuery] = useState("")
  const error = formState.errors.icp_keys?.message ?? formState.errors.icp_keys?.root?.message

  const set = new Set(selected)
  const atMax = selected.length >= MAX_ICPS
  const update = (next: IcpKey[]) =>
    setValue("icp_keys", next, { shouldDirty: true, shouldValidate: formState.isSubmitted || Boolean(formState.errors.icp_keys), shouldTouch: true })
  const toggle = (key: IcpKey, on: boolean) => {
    if (on && !set.has(key) && !atMax) update([...selected, key])
    if (!on) update(selected.filter((k) => k !== key))
  }

  const q = query.trim()
  const visible = icps.filter((i) => !q || matchesQuery([i.short_label, i.label, i.key, ...i.name_terms, ...i.nace], q))
  const pack = getCountry(country)

  return (
    <div className="flex flex-col gap-5">
      <UniversePanel estimate={estimate} countryName={pack.name} empty={selected.length === 0} />

      <div className="flex flex-col gap-3">
        <div className="flex flex-wrap items-center gap-2">
          <InputGroup className="w-full @lg:w-80">
            <InputGroupAddon>
              <Search aria-hidden />
            </InputGroupAddon>
            <InputGroupInput
              data-step-autofocus
              type="search"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === "Escape" && query) {
                  e.preventDefault()
                  e.stopPropagation()
                  setQuery("")
                }
              }}
              placeholder="Search types, e.g. library, вртић, NACE 91"
              aria-label="Search organisation types"
              className="[&::-webkit-search-cancel-button]:hidden"
            />
            {query && (
              <InputGroupAddon align="inline-end">
                <InputGroupButton size="icon-xs" aria-label="Clear search" onClick={() => setQuery("")}>
                  <X aria-hidden />
                </InputGroupButton>
              </InputGroupAddon>
            )}
          </InputGroup>
          <p className="text-xs text-muted-foreground tabular-nums" aria-live="polite">
            {selected.length} of {MAX_ICPS} max selected
          </p>
          {selected.length > 0 && (
            <Button type="button" variant="ghost" size="sm" className="ml-auto h-8 text-muted-foreground" onClick={() => update([])}>
              Clear selection
            </Button>
          )}
        </div>
        <InlineError message={error} />
      </div>

      {visible.length === 0 ? (
        <div className="rounded-lg border border-dashed p-8 text-center text-sm text-muted-foreground">
          No organisation types match “{q}”.{" "}
          <button type="button" className="font-medium text-brand underline-offset-4 hover:underline" onClick={() => setQuery("")}>
            Clear search
          </button>
        </div>
      ) : (
        <div className="flex flex-col gap-6">
          {ICP_GROUPS.map((g) => {
            const items = visible.filter((i) => icpGroup(i) === g.key)
            if (items.length === 0) return null
            const groupKeys = items.map((i) => i.key)
            const allOn = groupKeys.every((k) => set.has(k))
            return (
              <div key={g.key} role="group" aria-labelledby={`icp-group-${g.key}`} className="flex flex-col gap-2.5">
                <div className="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1">
                  <h3 id={`icp-group-${g.key}`} className="text-sm font-medium">
                    {g.title}
                  </h3>
                  <span className="mr-auto text-xs text-muted-foreground">{g.description}</span>
                  <Button
                    type="button"
                    variant="link"
                    size="sm"
                    className="h-auto px-0 text-xs text-brand"
                    disabled={!allOn && selected.length + groupKeys.filter((k) => !set.has(k)).length > MAX_ICPS}
                    onClick={() => update(allOn ? selected.filter((k) => !groupKeys.includes(k)) : [...selected, ...groupKeys.filter((k) => !set.has(k))])}
                  >
                    {allOn ? "Clear group" : "Select all"}
                  </Button>
                </div>
                <div className="grid gap-2 @lg:grid-cols-2">
                  {items.map((icp) => (
                    <IcpOption
                      key={icp.key}
                      icp={icp}
                      checked={set.has(icp.key)}
                      disabled={atMax && !set.has(icp.key)}
                      onCheckedChange={(on) => toggle(icp.key, on)}
                      universe={breakdown.data?.get(icp.key)}
                      loading={breakdown.loading}
                    />
                  ))}
                </div>
              </div>
            )
          })}
        </div>
      )}
      {breakdown.error && (
        <p className="text-xs text-muted-foreground">
          Per-type counts are unavailable ({breakdown.error}).{" "}
          <button type="button" onClick={breakdown.retry} className="font-medium text-brand underline-offset-4 hover:underline">
            Retry
          </button>
        </p>
      )}
    </div>
  )
}

function IcpOption({
  icp,
  checked,
  disabled,
  onCheckedChange,
  universe,
  loading,
}: {
  icp: IcpDef
  checked: boolean
  disabled: boolean
  onCheckedChange: (on: boolean) => void
  universe: IcpUniverse | undefined
  loading: boolean
}) {
  const id = `icp-${icp.key}`
  return (
    <label
      htmlFor={id}
      data-state={checked ? "checked" : "unchecked"}
      className={cn(
        "flex cursor-pointer items-start gap-3 rounded-lg border bg-card p-3 transition-[border-color,background-color] hover:border-foreground/20 hover:bg-accent/40",
        "has-[:focus-visible]:border-ring has-[:focus-visible]:ring-[3px] has-[:focus-visible]:ring-ring/50",
        "data-[state=checked]:border-primary data-[state=checked]:bg-brand-soft/50",
        disabled && "cursor-not-allowed opacity-60 hover:border-border hover:bg-card",
      )}
      title={disabled ? `You can pick up to ${MAX_ICPS} types` : undefined}
    >
      <Checkbox id={id} checked={checked} disabled={disabled} onCheckedChange={(v) => onCheckedChange(v === true)} className="mt-0.5" aria-describedby={`${id}-desc`} />
      <span className="flex min-w-0 flex-1 flex-col gap-0.5">
        <span className="flex items-baseline justify-between gap-2">
          <span className="truncate text-sm font-medium">{icp.short_label}</span>
          {universe ? (
            <span className="shrink-0 text-xs text-muted-foreground tabular-nums">≈ {formatNumber(universe.count)}</span>
          ) : loading ? (
            <Skeleton className="h-3.5 w-10 shrink-0" />
          ) : null}
        </span>
        <span id={`${id}-desc`} className="line-clamp-1 text-xs text-muted-foreground" title={icp.label}>
          {icp.label}
        </span>
        <span className="mt-1 flex flex-wrap items-center gap-1">
          {icp.nace.map((n) => (
            <span key={n} className="rounded-sm bg-muted px-1 font-mono text-[10.5px] text-muted-foreground">
              NACE {n}
            </span>
          ))}
          {icp.icp_class === "mixed" && <span className="rounded-sm border px-1 text-[10.5px] text-muted-foreground">Public + private</span>}
        </span>
      </span>
    </label>
  )
}
