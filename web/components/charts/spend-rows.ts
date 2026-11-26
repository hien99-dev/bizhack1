import type { PipelineStage, SpendByDay } from "@/lib/types"

import { SPEND_PHASES } from "./palette"

export interface SpendDayRow {
  date: string
  discover: number
  qualify: number
  contacts: number
  total: number
  stages: Partial<Record<PipelineStage, number>>
}

/** Fold per-stage daily spend into the three phases (pipeline order). */
export function toPhaseRows(days: SpendByDay[]): SpendDayRow[] {
  return days.map((d) => {
    const row: SpendDayRow = { date: d.date, discover: 0, qualify: 0, contacts: 0, total: d.spend_usd, stages: d.by_stage }
    for (const p of SPEND_PHASES) row[p.key] = p.stages.reduce((s, st) => s + (d.by_stage[st] ?? 0), 0)
    return row
  })
}
