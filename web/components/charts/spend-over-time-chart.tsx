"use client"

import { useMemo, useState } from "react"
import { Bar, BarChart, CartesianGrid, LabelList, XAxis, YAxis, type BarShapeProps, type LabelProps, type TooltipContentProps } from "recharts"

import { ChartContainer, ChartTooltip, type ChartConfig } from "@/components/ui/chart"
import { STAGE_LABEL } from "@/lib/chart"
import { formatDate, formatShortDate } from "@/lib/format"
import type { SpendByDay } from "@/lib/types"

import { ChartLegend } from "./chart-legend"
import { formatSpend, formatSpendTick } from "./format"
import { SPEND_PHASES, seriesVar, type SpendPhase, type SpendPhaseMeta } from "./palette"
import { toPhaseRows, type SpendDayRow } from "./spend-rows"

const CONFIG: ChartConfig = Object.fromEntries(SPEND_PHASES.map((p) => [p.key, { label: p.label, color: seriesVar(p.slot) }]))

const GAP = 2
const RADIUS = 4

/**
 * One stacked segment: 2px surface gap above every non-top segment, 4px rounded data-end on the
 * top segment only, square at the baseline. No stroke — the gap does the separating.
 */
function Segment({ x, y, width, height, fill, isTop, isActive, texture }: BarShapeProps & { isTop: boolean; texture?: string }) {
  if (!width || !height || height <= 0) return null
  const h = isTop ? height : Math.max(1, height - GAP)
  const top = y + (height - h)
  const r = isTop ? Math.min(RADIUS, width / 2, h) : 0
  const d = [
    `M${x},${top + h}`,
    `L${x},${top + r}`,
    r ? `Q${x},${top} ${x + r},${top}` : "",
    `L${x + width - r},${top}`,
    r ? `Q${x + width},${top} ${x + width},${top + r}` : "",
    `L${x + width},${top + h}`,
    "Z",
  ].join(" ")
  return <path d={d} fill={fill} data-viz-texture={texture} style={isActive ? { filter: "brightness(1.12)" } : undefined} />
}

function SpendTooltip({ active, payload, phases }: Pick<Partial<TooltipContentProps>, "active" | "payload"> & { phases: SpendPhaseMeta[] }) {
  if (!active || !payload?.length) return null
  const row = payload[0]?.payload as SpendDayRow | undefined
  if (!row) return null
  const total = phases.reduce((s, p) => s + row[p.key], 0)
  return (
    <div className="grid min-w-48 gap-2 rounded-lg border bg-popover px-3 py-2 text-xs text-popover-foreground shadow-md">
      <div className="flex items-baseline justify-between gap-4">
        <span className="font-semibold tabular-nums">{formatSpend(total)}</span>
        <span className="text-muted-foreground">{formatDate(row.date)}</span>
      </div>
      {[...phases].reverse().map((p) => {
        const stages = p.stages.filter((s) => (row.stages[s] ?? 0) > 0)
        return (
          <div key={p.key} className="flex flex-col gap-0.5">
            <div className="flex items-center gap-2">
              <span aria-hidden className="h-0.5 w-3 shrink-0 rounded-full" style={{ backgroundColor: seriesVar(p.slot) }} />
              <span className="font-medium tabular-nums">{formatSpend(row[p.key])}</span>
              <span className="text-muted-foreground">{p.label}</span>
            </div>
            {stages.length > 0 && (
              <div className="pl-5 text-[11px] text-muted-foreground tabular-nums">
                {stages.map((s) => `${STAGE_LABEL[s]} ${formatSpend(row.stages[s])}`).join(" · ")}
              </div>
            )}
          </div>
        )
      })}
    </div>
  )
}

/**
 * Daily spend stacked by pipeline phase. One y-axis ($). Direct labels only on the peak day and
 * the latest day; every value is in the tooltip and the table view.
 */
export function SpendOverTimeChart({ days, height = 240 }: { days: SpendByDay[]; height?: number }) {
  const rows = useMemo(() => toPhaseRows(days), [days])
  const [hidden, setHidden] = useState<ReadonlySet<SpendPhase>>(new Set())
  const phases = SPEND_PHASES.filter((p) => !hidden.has(p.key))

  const { top, labelled, max } = useMemo(() => {
    const visible = SPEND_PHASES.filter((p) => !hidden.has(p.key))
    const totals = rows.map((r) => visible.reduce((s, p) => s + r[p.key], 0))
    const topKeys = rows.map((r) => [...visible].reverse().find((p) => r[p.key] > 0)?.key ?? null)
    const peak = totals.reduce((best, v, i) => (v > (totals[best] ?? 0) ? i : best), 0)
    let last = -1
    for (let i = totals.length - 1; i >= 0; i--) if (totals[i] > 0) { last = i; break }
    const set = new Set<number>()
    if (totals[peak] > 0) set.add(peak)
    // Skip the latest-day label when it would collide with the peak label.
    if (last >= 0 && (Math.abs(last - peak) >= 3 || last === peak)) set.add(last)
    return { top: topKeys, labelled: set, max: Math.max(0, ...totals) }
  }, [rows, hidden])

  const toggle = (key: string) =>
    setHidden((prev) => {
      const next = new Set(prev)
      if (next.has(key as SpendPhase)) next.delete(key as SpendPhase)
      else if (SPEND_PHASES.length - next.size > 1) next.add(key as SpendPhase)
      return next
    })

  function renderTotalLabel(phase: SpendPhase, props: LabelProps) {
    const index = (props as LabelProps & { index?: number }).index ?? -1
    const vb = props.viewBox
    if (!labelled.has(index) || top[index] !== phase || !vb || !("x" in vb)) return null
    const x = Number(vb.x ?? 0) + Number(vb.width ?? 0) / 2
    const y = Number(vb.y ?? 0) - 6
    const value = phases.reduce((s, p) => s + rows[index][p.key], 0)
    return (
      <text x={x} y={y} textAnchor="middle" className="fill-foreground text-[11px] font-medium tabular-nums">
        {formatSpend(value)}
      </text>
    )
  }

  return (
    <div className="flex flex-col gap-3">
      <ChartLegend
        items={SPEND_PHASES.map((p) => ({ key: p.key, label: p.label, color: seriesVar(p.slot), texture: p.texture, description: p.description }))}
        hidden={hidden}
        onToggle={toggle}
      />
      <ChartContainer
        config={CONFIG}
        className="aspect-auto w-full [&_.recharts-cartesian-axis-tick_text]:fill-muted-foreground"
        style={{ height }}
        aria-label="Daily spend by pipeline phase"
      >
        <BarChart data={rows} margin={{ top: 22, right: 12, bottom: 0, left: 0 }} barCategoryGap="18%" accessibilityLayer>
          <defs>
            <pattern id="viz-hatch-45" width="5" height="5" patternUnits="userSpaceOnUse" patternTransform="rotate(45)">
              <rect width="5" height="5" fill="Canvas" />
              <line x1="0" y1="0" x2="0" y2="5" stroke="CanvasText" strokeWidth="1.5" />
            </pattern>
            <pattern id="viz-hatch-135" width="5" height="5" patternUnits="userSpaceOnUse" patternTransform="rotate(135)">
              <rect width="5" height="5" fill="Canvas" />
              <line x1="0" y1="0" x2="0" y2="5" stroke="CanvasText" strokeWidth="1.5" />
            </pattern>
          </defs>
          <CartesianGrid vertical={false} stroke="var(--viz-grid)" strokeWidth={1} />
          <XAxis
            dataKey="date"
            tickLine={false}
            axisLine={{ stroke: "var(--viz-baseline)" }}
            tickMargin={8}
            minTickGap={28}
            tickFormatter={(d: string) => formatShortDate(d)}
            fontSize={11}
          />
          <YAxis
            tickLine={false}
            axisLine={false}
            width={52}
            tickCount={4}
            fontSize={11}
            allowDecimals
            tickFormatter={(v: number) => formatSpendTick(v, max)}
          />
          <ChartTooltip cursor={{ fill: "var(--viz-hover)" }} isAnimationActive={false} content={(props) => <SpendTooltip active={props.active} payload={props.payload} phases={phases} />} />
          {phases.map((p) => (
            <Bar
              key={p.key}
              dataKey={p.key}
              name={p.label}
              stackId="spend"
              fill={`var(--color-${p.key})`}
              maxBarSize={24}
              isAnimationActive={false}
              shape={(props: BarShapeProps) => <Segment {...props} isTop={top[props.index] === p.key} texture={p.texture} />}
              activeBar={(props: BarShapeProps) => <Segment {...props} isActive isTop={top[props.index] === p.key} texture={p.texture} />}
            >
              <LabelList dataKey={p.key} content={(props: LabelProps) => renderTotalLabel(p.key, props)} />
            </Bar>
          ))}
        </BarChart>
      </ChartContainer>
    </div>
  )
}
