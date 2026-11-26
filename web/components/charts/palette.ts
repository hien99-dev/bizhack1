import type { PipelineStage } from "@/lib/types"

/**
 * Colour roles for charts (values live in viz-theme.css, scoped to `.viz-root`).
 *
 * Rules this module encodes (dataviz method):
 * - Categorical hues are assigned in the fixed slot order and follow the entity, never its rank.
 * - Single-series charts (bar lists, the funnel) use slot 1 for every bar; identity comes from text.
 * - Ordered categories that need colour use one hue; tiers and funnel stages here are read from
 *   position + text labels, so they stay single-hue.
 * - Status colours are reserved for status.
 *
 * Why spend-over-time uses three phases instead of eight stages: in a stacked daily column any
 * stage can be zero, so non-adjacent slots end up touching. Measured with the validator against
 * the app's card surfaces:
 *   light  crawl/people (#eb6834 vs #e87ba4)  normal-vision dE 12.9  FAIL (< 15 floor)
 *   light  discovery/compile (#2a78d6/#6250d6) CVD 4.5 / normal 10.5  FAIL
 *   dark   qualify/people (#199e70 vs #d55181) CVD dE 1.6            FAIL
 * Slots 1-3 validate with `--pairs all` in both modes (light: CVD 9.2, normal 24.0; dark: CVD 9.4,
 * normal 20.9), so a three-phase stack stays legible whichever segments touch. The per-stage
 * figures stay in the tooltip and table view.
 */

export type VizSlot = 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8

/** Documented palette (palette.md). Light / dark steps per slot. */
export const VIZ_SERIES: Record<VizSlot, { light: string; dark: string }> = {
  1: { light: "#2a78d6", dark: "#3987e5" },
  2: { light: "#eb6834", dark: "#d95926" },
  3: { light: "#1baf7a", dark: "#199e70" },
  4: { light: "#eda100", dark: "#c98500" },
  5: { light: "#e87ba4", dark: "#d55181" },
  6: { light: "#008300", dark: "#0ca30c" },
  7: { light: "#6250d6", dark: "#9085e9" },
  8: { light: "#e34948", dark: "#e66767" },
}

export const seriesVar = (slot: VizSlot) => `var(--viz-series-${slot})`

/** Fill for single-series charts (bar lists, funnel): slot 1. */
export const SINGLE_SERIES_FILL = seriesVar(1)

/* -------------------------------------------------------------------------------------------- */
/* Spend phases (stacked spend-over-time)                                                        */
/* -------------------------------------------------------------------------------------------- */

export type SpendPhase = "discover" | "qualify" | "contacts"

export interface SpendPhaseMeta {
  key: SpendPhase
  label: string
  description: string
  slot: VizSlot
  /** Texture used only in forced-colors / print (viz-theme.css). */
  texture?: "45" | "135"
  stages: PipelineStage[]
}

/** Pipeline order = stack order (bottom → top) = slot order. Never re-ordered by value. */
export const SPEND_PHASES: SpendPhaseMeta[] = [
  {
    key: "discover",
    label: "Discovery",
    description: "Spec compile and org discovery",
    slot: 1,
    stages: ["compile", "discovery"],
  },
  {
    key: "qualify",
    label: "Crawl & qualify",
    description: "Crawling, prefilter and LLM qualification",
    slot: 2,
    texture: "45",
    stages: ["crawl", "prefilter", "qualify"],
  },
  {
    key: "contacts",
    label: "Contacts",
    description: "Social profiles, people and email verification",
    slot: 3,
    texture: "135",
    stages: ["social", "people", "email"],
  },
]

const PHASE_BY_STAGE = Object.fromEntries(SPEND_PHASES.flatMap((p) => p.stages.map((s) => [s, p.key]))) as Record<PipelineStage, SpendPhase>

export function phaseOfStage(stage: PipelineStage): SpendPhase {
  return PHASE_BY_STAGE[stage] ?? "discover"
}

export const phaseColor = (phase: SpendPhase) => seriesVar(SPEND_PHASES.find((p) => p.key === phase)!.slot)
