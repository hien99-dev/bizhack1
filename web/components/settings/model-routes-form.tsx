"use client"

import { zodResolver } from "@hookform/resolvers/zod"
import { CircleSlash, FlaskConical, Sparkles } from "lucide-react"
import { useMemo, useState } from "react"
import { useForm, useWatch, type Control } from "react-hook-form"
import { z } from "zod"

import { Money } from "@/components/app/format"
import {
  ENDPOINT_LABEL,
  estimateCallCost,
  MODEL_NOTICES,
  MODEL_TASKS,
  noticesFor,
  providerPins,
  REASONING_OPTIONS,
  routeEval,
  type ModelTask,
} from "@/components/settings/model-meta"
import { RankControls, rankKeyHandler } from "@/components/settings/route-controls"
import { SaveBar } from "@/components/settings/save-bar"
import { Callout, DaysUntil, InfoTip, MetaChip } from "@/components/settings/settings-ui"
import { useOptimisticSave, type SaveTask } from "@/components/settings/use-optimistic-save"
import { Form, FormControl, FormField, FormItem, FormMessage } from "@/components/ui/form"
import { Input } from "@/components/ui/input"
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select"
import { Switch } from "@/components/ui/switch"
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table"
import { updateModelRouteAction } from "@/lib/data/actions"
import { formatDate, formatNumber, formatUsd, pluralize } from "@/lib/format"
import type { ModelRoute, ModelRoutePatch, ReasoningLevel } from "@/lib/types"
import { cn } from "@/lib/utils"

/* -------------------------------------------------------------------------------------------- */
/* Form model                                                                                    */
/* -------------------------------------------------------------------------------------------- */

const formSchema = z.object({
  routes: z.array(
    z.object({
      id: z.string(),
      enabled: z.boolean(),
      rank: z.number().int().min(0).max(100),
      reasoning: z.enum(["off", "low", "medium", "high"]),
      max_tokens: z
        .string()
        .trim()
        .refine((v) => v === "" || /^\d+$/.test(v), "Whole numbers only")
        .refine((v) => v === "" || (Number(v) >= 1 && Number(v) <= 200_000), "Between 1 and 200,000"),
    }),
  ),
})
type FormValues = z.infer<typeof formSchema>
type RowValues = FormValues["routes"][number]

function toValues(routes: ModelRoute[]): FormValues {
  return {
    routes: routes.map((r) => ({
      id: r.id,
      enabled: r.enabled,
      rank: r.rank,
      reasoning: r.reasoning,
      max_tokens: r.max_tokens === null ? "" : String(r.max_tokens),
    })),
  }
}

const tokensValue = (s: string) => (s.trim() === "" ? null : Number(s))

function diffRow(base: RowValues | undefined, cur: RowValues): ModelRoutePatch | null {
  if (!base) return null
  const patch: ModelRoutePatch = {}
  if (base.enabled !== cur.enabled) patch.enabled = cur.enabled
  if (base.rank !== cur.rank) patch.rank = cur.rank
  if (base.reasoning !== cur.reasoning) patch.reasoning = cur.reasoning
  if (tokensValue(base.max_tokens) !== tokensValue(cur.max_tokens)) patch.max_tokens = tokensValue(cur.max_tokens)
  return Object.keys(patch).length ? patch : null
}

/* -------------------------------------------------------------------------------------------- */
/* Component                                                                                     */
/* -------------------------------------------------------------------------------------------- */

interface TaskGroup {
  task: ModelTask
  rows: number[]
}

export function ModelRoutesForm({ routes: routesProp }: { routes: ModelRoute[] }) {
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

  const changes = draft.filter((row, i) => diffRow(defaults?.[i], row) !== null).length

  const groups: TaskGroup[] = useMemo(() => {
    const known = MODEL_TASKS.map((task) => ({ task, rows: routes.flatMap((r, i) => (r.purpose === task.purpose ? [i] : [])) }))
    const extra = [...new Set(routes.map((r) => r.purpose))]
      .filter((p) => !MODEL_TASKS.some((t) => t.purpose === p))
      .map((p) => ({
        task: { purpose: p, label: p.replaceAll("_", " "), stage: "—", description: "Custom task route.", typical: { in: 2000, out: 400 } },
        rows: routes.flatMap((r, i) => (r.purpose === p ? [i] : [])),
      }))
    return [...known, ...extra]
  }, [routes])

  const sortedRows = (rows: number[]) => [...rows].sort((a, b) => (draft[a]?.rank ?? 0) - (draft[b]?.rank ?? 0) || a - b)

  function move(rows: number[], index: number, delta: -1 | 1) {
    const order = sortedRows(rows)
    const pos = order.indexOf(index)
    const to = pos + delta
    if (pos < 0 || to < 0 || to >= order.length) return
    ;[order[pos], order[to]] = [order[to], order[pos]]
    order.forEach((idx, rank) => {
      if (form.getValues(`routes.${idx}.rank`) !== rank) form.setValue(`routes.${idx}.rank`, rank, { shouldDirty: true })
    })
    setAnnouncement(`${routes[index].model_id} moved to position ${to + 1} of ${order.length}.`)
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
      tasks.push({ key: r.id, label: `${r.purpose} · ${r.model_id}`, run: () => updateModelRouteAction(r.id, patch) })
    })
    void save({
      draft: v,
      tasks,
      success: tasks.length === 1 ? `${tasks[0].label} updated` : `Saved ${pluralize(tasks.length, "model route change")}`,
      description: "New LLM calls use the updated routing.",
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
        <ModelNotices routes={routes} />
        {groups.map((g) => (
          <TaskSection
            key={g.task.purpose}
            task={g.task}
            rows={sortedRows(g.rows)}
            routes={routes}
            draft={draft}
            onMove={(idx, d) => move(g.rows, idx, d)}
            control={form.control}
            disabled={saving}
          />
        ))}
        <SaveBar dirtyCount={changes} saving={saving} onDiscard={() => form.reset()} onSave={submit} />
      </form>
    </Form>
  )
}

/* -------------------------------------------------------------------------------------------- */
/* Notices                                                                                       */
/* -------------------------------------------------------------------------------------------- */

function ModelNotices({ routes }: { routes: ModelRoute[] }) {
  const notices = [...MODEL_NOTICES].sort((a, b) => a.date.localeCompare(b.date))
  return (
    <section aria-label="Upcoming model changes" className="grid gap-3 lg:grid-cols-3">
      {notices.map((n) => {
        const affected = routes.filter((r) => n.match.test(r.model_id))
        return (
          <Callout
            key={n.id}
            icon={n.icon}
            tone={affected.length > 0 ? "warning" : "muted"}
            title={n.title}
            aside={<DaysUntil date={n.date} />}
          >
            <p>{n.body}</p>
            <p className="mt-1 text-xs">
              {affected.length === 0
                ? "None of your routes use this model."
                : `Affects ${affected.map((r) => `${r.purpose} #${r.rank + 1}`).join(", ")}.`}
            </p>
          </Callout>
        )
      })}
    </section>
  )
}

/* -------------------------------------------------------------------------------------------- */
/* Task section                                                                                  */
/* -------------------------------------------------------------------------------------------- */

function TaskSection({
  task,
  rows,
  routes,
  draft,
  onMove,
  control,
  disabled,
}: {
  task: ModelTask
  rows: number[]
  routes: ModelRoute[]
  draft: RowValues[]
  onMove: (index: number, delta: -1 | 1) => void
  control: Control<FormValues>
  disabled: boolean
}) {
  const headingId = `task-${task.purpose}-title`
  const enabled = rows.filter((i) => draft[i]?.enabled).length
  return (
    <section id={`task-${task.purpose}`} aria-labelledby={headingId} className="scroll-mt-16 overflow-hidden rounded-xl border bg-card">
      <header className="flex flex-wrap items-start justify-between gap-3 border-b px-5 py-4">
        <div className="flex min-w-0 gap-3">
          <span className="mt-0.5 flex size-8 shrink-0 items-center justify-center rounded-lg bg-muted text-muted-foreground">
            <Sparkles aria-hidden className="size-4" />
          </span>
          <div className="flex min-w-0 flex-col gap-0.5">
            <h2 id={headingId} className="flex flex-wrap items-center gap-2 text-section-title">
              {task.label}
              <span className="text-mono-sm text-xs font-normal text-muted-foreground">{task.purpose}</span>
            </h2>
            <p className="max-w-3xl text-sm text-pretty text-muted-foreground">{task.description}</p>
          </div>
        </div>
        <div className="flex items-center gap-2 text-xs text-muted-foreground">
          <MetaChip tooltip="Pipeline stage that calls this task.">{task.stage}</MetaChip>
          {rows.length > 0 && (
            <span className="tabular-nums">
              {enabled} of {rows.length} enabled
            </span>
          )}
        </div>
      </header>

      {rows.length === 0 ? (
        <div className="flex items-start gap-2 px-5 py-5 text-sm text-muted-foreground">
          <CircleSlash aria-hidden className="mt-0.5 size-4 shrink-0" />
          <p>
            <span className="font-medium text-foreground">No route configured.</span> {task.planned ?? "Add a model_route row for this task to enable it."}
          </p>
        </div>
      ) : (
        <Table className="min-w-[1000px] table-fixed">
          <colgroup>
            <col className="w-[92px]" />
            <col />
            <col className="w-[124px]" />
            <col className="w-[116px]" />
            <col className="w-[128px]" />
            <col className="w-[100px]" />
            <col className="w-[120px]" />
            <col className="w-[72px]" />
          </colgroup>
          <TableHeader className="bg-muted/40">
            <TableRow className="hover:bg-transparent">
              <TableHead className="pl-5 text-xs">Order</TableHead>
              <TableHead className="text-xs">Model</TableHead>
              <TableHead className="text-xs">Reasoning</TableHead>
              <TableHead className="text-xs">Max tokens</TableHead>
              <TableHead className="text-xs">Price / M tokens</TableHead>
              <TableHead className="text-xs">
                <span className="inline-flex items-center gap-1">
                  ≈ Per call
                  <InfoTip label="How per-call cost is estimated">
                    Estimate for a typical {task.label.toLowerCase()} call: about {formatNumber(task.typical.in)} input and {formatNumber(task.typical.out)} output tokens.
                  </InfoTip>
                </span>
              </TableHead>
              <TableHead className="text-xs">Last eval</TableHead>
              <TableHead className="pr-5 text-right text-xs">On</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {rows.map((idx, pos) => (
              <ModelRow
                key={routes[idx].id}
                route={routes[idx]}
                task={task}
                index={idx}
                position={pos}
                count={rows.length}
                enabled={draft[idx]?.enabled ?? routes[idx].enabled}
                onMove={(d) => onMove(idx, d)}
                control={control}
                disabled={disabled}
              />
            ))}
          </TableBody>
        </Table>
      )}
    </section>
  )
}

function ModelRow({
  route,
  task,
  index,
  position,
  count,
  enabled,
  onMove,
  control,
  disabled,
}: {
  route: ModelRoute
  task: ModelTask
  index: number
  position: number
  count: number
  enabled: boolean
  onMove: (delta: -1 | 1) => void
  control: Control<FormValues>
  disabled: boolean
}) {
  const pins = providerPins(route.provider_params)
  const notices = noticesFor(route.model_id)
  const perCall = estimateCallCost(route, task)
  const ev = routeEval(route)

  return (
    <TableRow onKeyDown={rankKeyHandler(onMove)} className={cn(!enabled && "bg-muted/10")}>
      <TableCell className="pl-5">
        <RankControls index={position} count={count} name={route.model_id} onMove={onMove} disabled={disabled} />
      </TableCell>

      <TableCell className="whitespace-normal">
        <div className={cn("flex min-w-0 flex-col gap-1", !enabled && "opacity-60")}>
          <div className="flex min-w-0 flex-wrap items-center gap-x-2 gap-y-1">
            <span className="text-mono-sm truncate font-medium text-foreground">{route.model_id}</span>
            {!enabled && <MetaChip>Disabled</MetaChip>}
            {notices.map((n) => (
              <MetaChip key={n.id} tone="warning" tooltip={`${n.title}. ${n.body}`}>
                <n.icon aria-hidden />
                {n.badge}
              </MetaChip>
            ))}
          </div>
          <div className="flex flex-wrap items-center gap-1">
            <MetaChip tone="info" tooltip="Endpoint that serves this model.">
              {ENDPOINT_LABEL[route.endpoint]}
            </MetaChip>
            {pins.map((p) => (
              <MetaChip key={p.label} tooltip={p.description}>
                {p.label}
              </MetaChip>
            ))}
            {route.prompt_version && <span className="text-mono-sm ml-1 text-xs text-muted-foreground">{route.prompt_version}</span>}
          </div>
        </div>
      </TableCell>

      <TableCell>
        <FormField
          control={control}
          name={`routes.${index}.reasoning`}
          render={({ field }) => (
            <FormItem>
              <Select value={field.value} onValueChange={(v) => field.onChange(v as ReasoningLevel)} disabled={disabled}>
                <FormControl>
                  <SelectTrigger size="sm" className="w-[104px]" aria-label={`Reasoning effort for ${route.model_id}`} onBlur={field.onBlur}>
                    <SelectValue>{REASONING_OPTIONS.find((o) => o.value === field.value)?.label}</SelectValue>
                  </SelectTrigger>
                </FormControl>
                <SelectContent>
                  {REASONING_OPTIONS.map((o) => (
                    <SelectItem key={o.value} value={o.value}>
                      {o.label}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </FormItem>
          )}
        />
      </TableCell>

      <TableCell className="whitespace-normal">
        <FormField
          control={control}
          name={`routes.${index}.max_tokens`}
          render={({ field }) => (
            <FormItem className="gap-1">
              <FormControl>
                <Input
                  {...field}
                  inputMode="numeric"
                  autoComplete="off"
                  placeholder="Default"
                  aria-label={`Max output tokens for ${route.model_id}`}
                  className="h-8 w-[96px] text-sm tabular-nums"
                  disabled={disabled}
                />
              </FormControl>
              <FormMessage className="text-xs" />
            </FormItem>
          )}
        />
      </TableCell>

      <TableCell className="whitespace-normal">
        {route.price_in_per_mtok === null && route.price_out_per_mtok === null ? (
          <span className="text-xs text-muted-foreground">Not priced</span>
        ) : (
          <div className="flex flex-col text-sm tabular-nums">
            <span>
              {formatUsd(route.price_in_per_mtok)} <span className="text-xs text-muted-foreground">in</span>
            </span>
            <span>
              {formatUsd(route.price_out_per_mtok)} <span className="text-xs text-muted-foreground">out</span>
            </span>
          </div>
        )}
      </TableCell>

      <TableCell>{perCall === null ? <span className="text-muted-foreground">—</span> : <Money value={perCall} precision="unit" className="text-sm" />}</TableCell>

      <TableCell>
        {ev ? (
          <MetaChip
            tone={ev.passed === false ? "warning" : "info"}
            tooltip={
              <>
                Eval score {formatNumber(ev.score, { maximumFractionDigits: 2 })} on {formatDate(ev.run_at)}
                {ev.passed === false ? ". Below the pass bar." : "."}
              </>
            }
          >
            <FlaskConical aria-hidden />
            {formatNumber(ev.score, { maximumFractionDigits: 2 })}
            {ev.passed === false && <span className="sr-only">, below the pass bar</span>}
          </MetaChip>
        ) : (
          <MetaChip tooltip="No eval run is linked to this route yet. The monthly eval (about $5) re-checks every route.">
            <FlaskConical aria-hidden />
            Not evaluated
          </MetaChip>
        )}
      </TableCell>

      <TableCell className="pr-5 text-right">
        <FormField
          control={control}
          name={`routes.${index}.enabled`}
          render={({ field }) => (
            <FormItem className="inline-flex justify-end">
              <FormControl>
                <Switch checked={field.value} onCheckedChange={field.onChange} onBlur={field.onBlur} aria-label={`Enable ${route.model_id} for ${task.label}`} disabled={disabled} />
              </FormControl>
            </FormItem>
          )}
        />
      </TableCell>
    </TableRow>
  )
}
