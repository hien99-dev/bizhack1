"use client"

import { zodResolver } from "@hookform/resolvers/zod"
import { CircleSlash, RotateCcw, TriangleAlert } from "lucide-react"
import { useMemo, useOptimistic, useState, useTransition } from "react"
import { useForm, useWatch, type Control } from "react-hook-form"
import { toast } from "sonner"
import { z } from "zod"

import { ConfirmDialog } from "@/components/app/confirm-dialog"
import { Money, Num } from "@/components/app/format"
import { TruncatedText } from "@/components/app/truncated-text"
import { HealthBadge } from "@/components/settings/health-badge"
import {
  adapterMeta,
  CAPABILITY_GROUPS,
  chainKey,
  chainTitle,
  PLANNED_ADAPTERS,
  RESIDENCY_LABEL,
  TOS_META,
  unitPrice,
  type CapabilityGroup,
} from "@/components/settings/provider-meta"
import { RankControls, rankKeyHandler } from "@/components/settings/route-controls"
import { SaveBar } from "@/components/settings/save-bar"
import { InfoTip, MetaChip } from "@/components/settings/settings-ui"
import { useOptimisticSave, type SaveTask } from "@/components/settings/use-optimistic-save"
import { Button } from "@/components/ui/button"
import { Form, FormControl, FormField, FormItem, FormMessage } from "@/components/ui/form"
import { InputGroup, InputGroupAddon, InputGroupInput } from "@/components/ui/input-group"
import { Switch } from "@/components/ui/switch"
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table"
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip"
import { updateProviderRouteAction } from "@/lib/data/actions"
import { formatUsd, pluralize } from "@/lib/format"
import type { CircuitState, ProviderRoute, ProviderRoutePatch, SpendByProvider } from "@/lib/types"
import { cn } from "@/lib/utils"

/* -------------------------------------------------------------------------------------------- */
/* Form model                                                                                    */
/* -------------------------------------------------------------------------------------------- */

const capSchema = z
  .string()
  .trim()
  .refine((v) => v === "" || /^\d{1,5}(\.\d{1,2})?$/.test(v), "Use an amount like 5 or 2.50")
  .refine((v) => v === "" || Number(v) <= 10_000, "At most $10,000 per day")

const formSchema = z.object({
  routes: z.array(
    z.object({
      id: z.string(),
      enabled: z.boolean(),
      rank: z.number().int().min(0).max(100),
      daily_cap: capSchema,
    }),
  ),
})
type FormValues = z.infer<typeof formSchema>
type RowValues = FormValues["routes"][number]

function toValues(routes: ProviderRoute[]): FormValues {
  return {
    routes: routes.map((r) => ({
      id: r.id,
      enabled: r.enabled,
      rank: r.rank,
      daily_cap: r.daily_cap_usd === null ? "" : String(r.daily_cap_usd),
    })),
  }
}

function capValue(s: string): number | null {
  const t = s.trim()
  return t === "" ? null : Number(t)
}

function diffRow(base: RowValues | undefined, cur: RowValues): ProviderRoutePatch | null {
  if (!base) return null
  const patch: ProviderRoutePatch = {}
  if (base.enabled !== cur.enabled) patch.enabled = cur.enabled
  if (base.rank !== cur.rank) patch.rank = cur.rank
  if (capValue(base.daily_cap) !== capValue(cur.daily_cap)) patch.daily_cap_usd = capValue(cur.daily_cap)
  return Object.keys(patch).length ? patch : null
}

/* -------------------------------------------------------------------------------------------- */
/* Component                                                                                     */
/* -------------------------------------------------------------------------------------------- */

interface Chain {
  key: string
  title: string
  description?: string
  optional?: boolean
  /** Indexes into the routes array, sorted by draft rank. */
  rows: number[]
}

export function ProviderRoutesForm({ routes: routesProp, usage }: { routes: ProviderRoute[]; usage: SpendByProvider[] | null }) {
  // Stable order (by id) so form indexes never shift when a save re-sorts the server's list.
  const routes = useMemo(() => [...routesProp].sort((a, b) => a.id.localeCompare(b.id)), [routesProp])
  const values = useMemo(() => toValues(routes), [routes])
  const form = useForm<FormValues>({
    resolver: zodResolver(formSchema),
    defaultValues: values,
    values,
    resetOptions: { keepDirtyValues: true },
    mode: "onTouched",
  })
  const { saving, save } = useOptimisticSave(form)
  const draft = useWatch({ control: form.control, name: "routes" }) ?? values.routes
  const defaults = form.formState.defaultValues?.routes as RowValues[] | undefined
  const [announcement, setAnnouncement] = useState("")

  const usageByProvider = useMemo(() => new Map((usage ?? []).map((u) => [u.provider, u])), [usage])
  const routesPerProvider = useMemo(() => {
    const m = new Map<string, number>()
    for (const r of routes) m.set(r.provider, (m.get(r.provider) ?? 0) + 1)
    return m
  }, [routes])

  const changes = draft
    .map((row, i) => ({ i, patch: diffRow(defaults?.[i], row) }))
    .filter((c): c is { i: number; patch: ProviderRoutePatch } => c.patch !== null)

  /* Group routes → chains, ordered by draft rank. */
  const groups = useMemo(() => {
    const byChain = new Map<string, number[]>()
    routes.forEach((r, i) => {
      const k = chainKey(r)
      byChain.set(k, [...(byChain.get(k) ?? []), i])
    })
    return CAPABILITY_GROUPS.map((g) => {
      const chains: Chain[] = []
      for (const cap of g.capabilities) {
        const keys = [...byChain.keys()].filter((k) => k.startsWith(`${cap}|`)).sort()
        for (const k of keys) {
          const first = routes[byChain.get(k)![0]]
          const t = chainTitle(first)
          chains.push({ key: k, title: t.title, description: t.description, optional: t.optional, rows: byChain.get(k)! })
        }
      }
      return { group: g, chains }
    })
  }, [routes])

  const sortedRows = (rows: number[]) => [...rows].sort((a, b) => (draft[a]?.rank ?? 0) - (draft[b]?.rank ?? 0) || a - b)

  function move(chain: Chain, index: number, delta: -1 | 1) {
    const order = sortedRows(chain.rows)
    const pos = order.indexOf(index)
    const to = pos + delta
    if (pos < 0 || to < 0 || to >= order.length) return
    ;[order[pos], order[to]] = [order[to], order[pos]]
    order.forEach((idx, rank) => {
      if (form.getValues(`routes.${idx}.rank`) !== rank) form.setValue(`routes.${idx}.rank`, rank, { shouldDirty: true })
    })
    setAnnouncement(`${adapterMeta(routes[index]).label} moved to position ${to + 1} of ${order.length}.`)
  }

  function submit() {
    void form.handleSubmit(onSubmit)()
  }

  function onSubmit(v: FormValues) {
    const tasks: SaveTask[] = []
    v.routes.forEach((row, i) => {
      const patch = diffRow(defaults?.[i], row)
      if (!patch) return
      const r = routes[i]
      tasks.push({ key: r.id, label: adapterMeta(r).label, run: () => updateProviderRouteAction(r.id, patch) })
    })
    void save({
      draft: v,
      tasks,
      success: tasks.length === 1 ? `${tasks[0].label} updated` : `Saved ${pluralize(tasks.length, "route change")}`,
      description: "Applies to the next provider call.",
      rebuildDefaults: (prev, d, ok) => ({ routes: d.routes.map((row, i) => (ok.has(row.id) ? row : prev.routes[i])) }),
      onRetry: submit,
    })
  }

  return (
    <Form {...form}>
      <form onSubmit={form.handleSubmit(onSubmit)} className="flex flex-col gap-6" noValidate>
        <p className="sr-only" aria-live="polite">
          {announcement}
        </p>
        <nav aria-label="Capabilities" className="-mt-2 flex flex-wrap gap-1.5">
          {groups.map(({ group, chains }) => {
            const n = chains.reduce((s, c) => s + c.rows.length, 0)
            return (
              <a
                key={group.key}
                href={`#cap-${group.key}`}
                className="inline-flex h-7 items-center gap-1.5 rounded-full border px-2.5 text-xs font-medium text-muted-foreground transition-colors outline-none hover:bg-accent hover:text-foreground focus-visible:ring-[3px] focus-visible:ring-ring/50"
              >
                <group.icon aria-hidden className="size-3.5" />
                {group.title}
                <span className="tabular-nums">{n}</span>
              </a>
            )
          })}
        </nav>

        {groups.map(({ group, chains }) => (
          <CapabilitySection
            key={group.key}
            group={group}
            chains={chains}
            routes={routes}
            draft={draft}
            sortedRows={sortedRows}
            onMove={move}
            usageByProvider={usageByProvider}
            usageAvailable={usage !== null}
            routesPerProvider={routesPerProvider}
            control={form.control}
            disabled={saving}
          />
        ))}

        <SaveBar dirtyCount={changes.length} saving={saving} onDiscard={() => form.reset()} onSave={submit} />
      </form>
    </Form>
  )
}

/* -------------------------------------------------------------------------------------------- */
/* Capability section                                                                            */
/* -------------------------------------------------------------------------------------------- */

function CapabilitySection({
  group,
  chains,
  routes,
  draft,
  sortedRows,
  onMove,
  usageByProvider,
  usageAvailable,
  routesPerProvider,
  control,
  disabled,
}: {
  group: CapabilityGroup
  chains: Chain[]
  routes: ProviderRoute[]
  draft: RowValues[]
  sortedRows: (rows: number[]) => number[]
  onMove: (chain: Chain, index: number, delta: -1 | 1) => void
  usageByProvider: Map<string, SpendByProvider>
  usageAvailable: boolean
  routesPerProvider: Map<string, number>
  control: Control<FormValues>
  disabled: boolean
}) {
  const Icon = group.icon
  const total = chains.reduce((s, c) => s + c.rows.length, 0)
  const enabled = chains.reduce((s, c) => s + c.rows.filter((i) => draft[i]?.enabled).length, 0)
  const headingId = `cap-${group.key}-title`

  return (
    <section id={`cap-${group.key}`} aria-labelledby={headingId} className="scroll-mt-16 overflow-hidden rounded-xl border bg-card">
      <header className="flex flex-wrap items-start justify-between gap-3 border-b px-5 py-4">
        <div className="flex min-w-0 gap-3">
          <span className="mt-0.5 flex size-8 shrink-0 items-center justify-center rounded-lg bg-muted text-muted-foreground">
            <Icon aria-hidden className="size-4" />
          </span>
          <div className="flex min-w-0 flex-col gap-0.5">
            <h2 id={headingId} className="text-section-title">
              {group.title}
            </h2>
            <p className="text-sm text-pretty text-muted-foreground">{group.description}</p>
          </div>
        </div>
        <span className="text-xs text-muted-foreground tabular-nums">
          {enabled} of {total} enabled
        </span>
      </header>

      {chains.length === 0 ? (
        <div className="flex items-center gap-2 px-5 py-6 text-sm text-muted-foreground">
          <CircleSlash aria-hidden className="size-4" />
          No routes for this capability yet. The pipeline uses its YAML defaults.
        </div>
      ) : (
        <Table className="min-w-[920px] table-fixed">
          <colgroup>
            <col className="w-[92px]" />
            <col />
            <col className="w-[150px]" />
            <col className="w-[132px]" />
            <col className="w-[128px]" />
            <col className="w-[132px]" />
            <col className="w-[72px]" />
          </colgroup>
          <TableHeader className="bg-muted/40">
            <TableRow className="hover:bg-transparent">
              <TableHead className="pl-5 text-xs">Order</TableHead>
              <TableHead className="text-xs">Adapter</TableHead>
              <TableHead className="text-xs">Unit price</TableHead>
              <TableHead className="text-xs">Health</TableHead>
              <TableHead className="text-xs">
                <span className="inline-flex items-center gap-1">
                  Last 24 h
                  <InfoTip label="About last 24 h">Calls and spend per provider from the cost ledger. Adapters of the same provider share these numbers.</InfoTip>
                </span>
              </TableHead>
              <TableHead className="text-xs">
                <span className="inline-flex items-center gap-1">
                  Daily cap
                  <InfoTip label="About daily caps">The gateway stops calling this adapter for the day once its spend reaches the cap, then falls back. Leave empty for no cap.</InfoTip>
                </span>
              </TableHead>
              <TableHead className="pr-5 text-right text-xs">On</TableHead>
            </TableRow>
          </TableHeader>
          {chains.map((chain) => {
            const order = sortedRows(chain.rows)
            const anyEnabled = order.some((i) => draft[i]?.enabled)
            const planned = (PLANNED_ADAPTERS[chain.key] ?? []).filter((p) => !routes.some((r) => r.adapter === p.adapter && chainKey(r) === chain.key))
            const primary = order.find((i) => draft[i]?.enabled)
            const primaryOpen = primary !== undefined && routes[primary].circuit_state === "open"
            return (
              <TableBody key={chain.key} className="border-t first:border-t-0">
                <TableRow className="bg-muted/20 hover:bg-muted/20">
                  <TableHead scope="rowgroup" colSpan={7} className="h-auto py-2 pl-5 text-left font-normal whitespace-normal">
                    <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
                      <span className="text-sm font-medium text-foreground">{chain.title}</span>
                      {chain.description && <span className="text-xs text-muted-foreground">{chain.description}</span>}
                      {!anyEnabled && chain.optional && (
                        <span className="inline-flex items-center gap-1 text-xs font-medium text-muted-foreground">
                          <CircleSlash aria-hidden className="size-3.5" />
                          Off. Enable an adapter before a campaign turns this lever on.
                        </span>
                      )}
                      {!anyEnabled && !chain.optional && (
                        <span className="inline-flex items-center gap-1 text-xs font-medium text-danger-soft-foreground">
                          <TriangleAlert aria-hidden className="size-3.5 text-danger" />
                          No enabled adapter. Calls for this step will fail.
                        </span>
                      )}
                      {anyEnabled && primaryOpen && (
                        <span className="inline-flex items-center gap-1 text-xs font-medium text-warning-soft-foreground">
                          <TriangleAlert aria-hidden className="size-3.5 text-warning" />
                          Primary circuit is open. Calls fall back to the next adapter.
                        </span>
                      )}
                    </div>
                  </TableHead>
                </TableRow>
                {order.map((idx, pos) => (
                  <RouteRow
                    key={routes[idx].id}
                    route={routes[idx]}
                    index={idx}
                    position={pos}
                    count={order.length}
                    enabled={draft[idx]?.enabled ?? routes[idx].enabled}
                    onMove={(d) => onMove(chain, idx, d)}
                    usage={usageByProvider.get(routes[idx].provider) ?? null}
                    usageAvailable={usageAvailable}
                    sharedWith={(routesPerProvider.get(routes[idx].provider) ?? 1) - 1}
                    control={control}
                    disabled={disabled}
                  />
                ))}
                {planned.map((p) => (
                  <TableRow key={p.adapter} className="text-muted-foreground hover:bg-transparent">
                    <TableCell className="pl-5">
                      <span className="inline-flex size-6 items-center justify-center rounded-md border border-dashed text-xs" aria-label="Not ranked">
                        –
                      </span>
                    </TableCell>
                    <TableCell className="whitespace-normal">
                      <div className="flex flex-col">
                        <span className="text-sm">{p.label}</span>
                        <span className="text-xs">{p.note}</span>
                      </div>
                    </TableCell>
                    <TableCell className="text-xs">{p.price ?? "—"}</TableCell>
                    <TableCell colSpan={4} className="pr-5">
                      <MetaChip tooltip="Named in the plan's fallback order but not in the route table yet. It appears here with controls once a route exists.">
                        Not routed
                      </MetaChip>
                    </TableCell>
                  </TableRow>
                ))}
              </TableBody>
            )
          })}
        </Table>
      )}
    </section>
  )
}

/* -------------------------------------------------------------------------------------------- */
/* Row                                                                                           */
/* -------------------------------------------------------------------------------------------- */

function RouteRow({
  route,
  index,
  position,
  count,
  enabled,
  onMove,
  usage,
  usageAvailable,
  sharedWith,
  control,
  disabled,
}: {
  route: ProviderRoute
  index: number
  position: number
  count: number
  enabled: boolean
  onMove: (delta: -1 | 1) => void
  usage: SpendByProvider | null
  usageAvailable: boolean
  sharedWith: number
  control: Control<FormValues>
  disabled: boolean
}) {
  const meta = adapterMeta(route)
  const price = unitPrice(route)

  return (
    <TableRow onKeyDown={rankKeyHandler(onMove)} className={cn("group/row", !enabled && "bg-muted/10")} data-state={enabled ? undefined : "disabled"}>
      <TableCell className="pl-5 align-middle">
        <RankControls index={position} count={count} name={meta.label} onMove={onMove} disabled={disabled} />
      </TableCell>

      <TableCell className="whitespace-normal">
        <div className={cn("flex min-w-0 flex-col gap-1", !enabled && "opacity-60")}>
          <div className="flex min-w-0 flex-wrap items-center gap-x-2 gap-y-1">
            <span className="truncate font-medium">{meta.label}</span>
            {!enabled && <MetaChip>Disabled</MetaChip>}
          </div>
          {meta.description && <TruncatedText text={meta.description} className="text-xs text-muted-foreground" />}
          <div className="flex flex-wrap items-center gap-1">
            <span className="text-mono-sm mr-1 text-xs text-muted-foreground">{route.adapter}</span>
            {route.residency && (
              <MetaChip tooltip={`Data is processed in ${RESIDENCY_LABEL[route.residency] === "Mixed" ? "several regions" : `the ${RESIDENCY_LABEL[route.residency]}`}.`}>
                {RESIDENCY_LABEL[route.residency]}
              </MetaChip>
            )}
            {route.tos_class && (
              <MetaChip tone={route.tos_class === "scraping_grey" ? "warning" : "outline"} tooltip={TOS_META[route.tos_class].description}>
                {TOS_META[route.tos_class].label}
              </MetaChip>
            )}
            {route.pii_allowed && <MetaChip tooltip="Person names and contact details may be sent to this provider.">PII</MetaChip>}
          </div>
        </div>
      </TableCell>

      <TableCell className="whitespace-normal">
        <PriceCell price={price} />
      </TableCell>

      <TableCell>
        <CircuitCell route={route} />
      </TableCell>

      <TableCell className="whitespace-normal">
        {!usageAvailable ? (
          <span className="text-xs text-muted-foreground">Unavailable</span>
        ) : usage ? (
          <div className="flex flex-col text-sm">
            <Money value={usage.spend_usd} />
            <span className="inline-flex items-center gap-1 text-xs text-muted-foreground">
              <Num value={usage.n_calls} /> {usage.n_calls === 1 ? "call" : "calls"}
              {usage.n_errors > 0 && (
                <span className="inline-flex items-center gap-0.5 text-danger-soft-foreground">
                  · <TriangleAlert aria-hidden className="size-3 text-danger" />
                  {usage.n_errors} failed
                </span>
              )}
              {sharedWith > 0 && (
                <Tooltip>
                  <TooltipTrigger asChild>
                    <span tabIndex={0} className="cursor-help rounded-sm underline decoration-dotted underline-offset-2 outline-none focus-visible:ring-[3px] focus-visible:ring-ring/50">
                      · shared
                    </span>
                  </TooltipTrigger>
                  <TooltipContent>
                    Provider total, shared with {sharedWith} other {route.provider} {sharedWith === 1 ? "route" : "routes"}.
                  </TooltipContent>
                </Tooltip>
              )}
            </span>
          </div>
        ) : (
          <span className="text-xs text-muted-foreground">No calls</span>
        )}
      </TableCell>

      <TableCell className="align-middle whitespace-normal">
        <FormField
          control={control}
          name={`routes.${index}.daily_cap`}
          render={({ field }) => (
            <FormItem className="gap-1">
              <InputGroup className="h-8 w-[112px]">
                <InputGroupAddon className="pl-2.5 text-xs">$</InputGroupAddon>
                <FormControl>
                  <InputGroupInput
                    {...field}
                    inputMode="decimal"
                    autoComplete="off"
                    placeholder="No cap"
                    aria-label={`Daily cap for ${meta.label}, in US dollars`}
                    className="h-8 text-sm tabular-nums"
                    disabled={disabled}
                  />
                </FormControl>
              </InputGroup>
              <FormMessage className="text-xs" />
            </FormItem>
          )}
        />
      </TableCell>

      <TableCell className="pr-5 text-right">
        <FormField
          control={control}
          name={`routes.${index}.enabled`}
          render={({ field }) => (
            <FormItem className="inline-flex justify-end">
              <FormControl>
                <Switch checked={field.value} onCheckedChange={field.onChange} onBlur={field.onBlur} aria-label={`Enable ${meta.label}`} disabled={disabled} />
              </FormControl>
            </FormItem>
          )}
        />
      </TableCell>
    </TableRow>
  )
}

function PriceCell({ price }: { price: ReturnType<typeof unitPrice> }) {
  if (price.via) {
    return (
      <div className="flex flex-col">
        <span className="text-sm">Via {price.via}</span>
        <span className="text-xs text-muted-foreground">Billed as {price.via} queries</span>
      </div>
    )
  }
  if (price.perUnit === null || price.perUnit === 0) {
    return (
      <div className="flex flex-col">
        <span className="text-sm">Free</span>
        <span className="text-xs text-muted-foreground">{price.perUnit === 0 ? "Official API" : "Self-hosted or open data"}</span>
      </div>
    )
  }
  // Vendor per-1k prices, and sub-cent unit prices that 4 decimals would round away, read per 1k.
  const per1k = price.per1k === true || price.perUnit < 0.0005
  const plural = price.unit.endsWith("s") ? price.unit : /[^aeiou]y$/.test(price.unit) ? `${price.unit.slice(0, -1)}ies` : `${price.unit}s`
  return (
    <div className="flex flex-col">
      <span className="text-sm tabular-nums">
        {per1k ? formatUsd(price.perUnit * 1000) : formatUsd(price.perUnit, { precision: "unit" })}
        <span className="text-muted-foreground"> / {per1k ? `1k ${plural}` : price.unit}</span>
      </span>
      {price.maxRunUsd !== undefined && <span className="text-xs text-muted-foreground tabular-nums">Max {formatUsd(price.maxRunUsd)} per run</span>}
      {price.note && <TruncatedText text={price.note} className="text-xs text-muted-foreground" />}
    </div>
  )
}

/** Health badge plus a "Reset" action for tripped circuits (optimistic, confirmed). */
function CircuitCell({ route }: { route: ProviderRoute }) {
  const [state, setOptimisticState] = useOptimistic<CircuitState>(route.circuit_state)
  const [, startTransition] = useTransition()
  const label = adapterMeta(route).label

  function reset() {
    startTransition(async () => {
      setOptimisticState("closed")
      const res = await updateProviderRouteAction(route.id, { circuit_state: "closed" })
      if (res.ok) toast.success(`Circuit closed for ${label}`, { description: "Calls go to this adapter again." })
      else toast.error(`Couldn't reset ${label}`, { description: res.error })
    })
  }

  return (
    <div className="flex flex-col items-start gap-1">
      <HealthBadge state={state} until={route.circuit_until} />
      {state !== "closed" && (
        <ConfirmDialog
          title={`Close the circuit for ${label}?`}
          description="Calls go to this adapter again right away. If it is still failing, the circuit trips again and calls fall back."
          confirmLabel="Close circuit"
          onConfirm={reset}
          trigger={
            <Button type="button" variant="link" size="xs" className="h-5 px-0 text-xs">
              <RotateCcw aria-hidden />
              Reset
            </Button>
          }
        />
      )}
    </div>
  )
}
