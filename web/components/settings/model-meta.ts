import { BadgeDollarSign, Ban, CalendarClock, type LucideIcon } from "lucide-react"

import type { ModelEndpoint, ModelRoute, ReasoningLevel } from "@/lib/types"

/** Display metadata for LLM task routes (settings → models). */

export interface ModelTask {
  purpose: string
  label: string
  stage: string
  description: string
  /** Typical tokens per call, for the "≈ per call" estimate. */
  typical: { in: number; out: number }
  /** Shown when no route exists for the task yet. */
  planned?: string
}

export const MODEL_TASKS: ModelTask[] = [
  {
    purpose: "qualify",
    label: "Qualify",
    stage: "S7",
    description: "Classifies each org against the campaign condition and quotes evidence verbatim. Strict JSON schema, reasoning off.",
    typical: { in: 3000, out: 350 },
  },
  {
    purpose: "qualify_escalate",
    label: "Qualify (escalation)",
    stage: "S7",
    description: "Re-checks uncertain or schema-failed verdicts, at most about 15% of orgs. The monthly eval picks the winner.",
    typical: { in: 3500, out: 900 },
  },
  {
    purpose: "extract_people",
    label: "Extract people",
    stage: "S9",
    description: "Pulls named people and roles from contact, team and management pages and annual-plan PDFs.",
    typical: { in: 2500, out: 400 },
  },
  {
    purpose: "compile",
    label: "Compile campaign",
    stage: "S0",
    description: "Turns the ICP and condition into registry codes, a lexicon, a rubric and local persona titles. Once per campaign.",
    typical: { in: 12000, out: 6000 },
  },
  {
    purpose: "vision",
    label: "Vision (posters)",
    stage: "S8",
    description: "Reads event posters, downscaled to 384 px or less, for dates and audiences.",
    typical: { in: 1200, out: 200 },
    planned: "Planned: gemini-3.1-flash-lite with images downscaled to ≤384 px.",
  },
  {
    purpose: "draft_email",
    label: "Draft email",
    stage: "Later",
    description: "Drafts outreach grounded in stored evidence, in the org's language and script. A person reviews and sends it.",
    typical: { in: 2500, out: 600 },
    planned: "Planned: an escalation-tier model. Nothing is ever sent automatically.",
  },
]

export const ENDPOINT_LABEL: Record<ModelEndpoint, string> = {
  openrouter: "OpenRouter",
  google_byok: "Google (BYOK)",
  vertex_eu: "Vertex AI EU",
  mistral_eu: "Mistral EU",
}

export const REASONING_OPTIONS: { value: ReasoningLevel; label: string }[] = [
  { value: "off", label: "Off" },
  { value: "low", label: "Low" },
  { value: "medium", label: "Medium" },
  { value: "high", label: "High" },
]

/** Estimated USD per call from per-M-token prices and the task's typical token counts. */
export function estimateCallCost(r: Pick<ModelRoute, "price_in_per_mtok" | "price_out_per_mtok">, task: ModelTask | undefined): number | null {
  if (!task || r.price_in_per_mtok === null || r.price_out_per_mtok === null) return null
  return (task.typical.in * r.price_in_per_mtok + task.typical.out * r.price_out_per_mtok) / 1_000_000
}

/* -------------------------------------------------------------------------------------------- */
/* Provider pins                                                                                 */
/* -------------------------------------------------------------------------------------------- */

export interface ProviderPin {
  label: string
  description: string
}

/** Human-readable chips for OpenRouter provider params. */
export function providerPins(params: Record<string, unknown>): ProviderPin[] {
  const pins: ProviderPin[] = []
  if (Array.isArray(params.only) && params.only.length > 0) {
    pins.push({ label: `Only ${params.only.join(", ")}`, description: "Requests are pinned to these hosts (no China hosts)." })
  }
  if (Array.isArray(params.quantizations) && params.quantizations.length > 0) {
    pins.push({ label: params.quantizations.join(" / "), description: "Allowed quantizations." })
  }
  if (params.require_parameters === true) {
    pins.push({ label: "Structured outputs", description: "Only endpoints that support every request parameter, including the JSON schema." })
  }
  if (params.zdr === true) pins.push({ label: "ZDR", description: "Zero data retention endpoints only." })
  if (params.data_collection === "deny") pins.push({ label: "No training", description: "Providers that store or train on prompts are excluded." })
  return pins
}

/* -------------------------------------------------------------------------------------------- */
/* Model churn notices (docs/PLAN.md "Model churn to plan for")                                  */
/* -------------------------------------------------------------------------------------------- */

export interface ModelNotice {
  id: string
  kind: "removal" | "price" | "shutdown"
  /** YYYY-MM-DD */
  date: string
  title: string
  body: string
  /** Short badge text for affected rows. */
  badge: string
  match: RegExp
  icon: LucideIcon
}

export const MODEL_NOTICES: ModelNotice[] = [
  {
    id: "gpt-5-nano",
    kind: "removal",
    date: "2026-12-11",
    title: "GPT-5-nano leaves OpenRouter on Dec 11, 2026",
    body: "Routes pinned to it will start failing over to the next model.",
    badge: "Leaves Dec 11",
    match: /gpt-5-nano/i,
    icon: CalendarClock,
  },
  {
    id: "gemini-flash-price",
    kind: "price",
    date: "2027-01-01",
    title: "Gemini 3.6 and 3.8 Flash prices double on Jan 1, 2027",
    body: "Gemini 3.6 Flash goes from $0.75 / $3.75 to $1.50 / $7.50 per M tokens. Re-run the escalation eval before then.",
    badge: "Price ×2 Jan 1",
    match: /gemini-3\.[68]-flash(?!-lite)/i,
    icon: BadgeDollarSign,
  },
  {
    id: "gemini-flash-lite-shutdown",
    kind: "shutdown",
    date: "2027-05-07",
    title: "Gemini 3.1 Flash-Lite may shut down from May 7, 2027",
    body: "Plan a replacement for the qualify fallback and people extraction.",
    badge: "Sunset May 7",
    match: /gemini-3\.1-flash-lite/i,
    icon: Ban,
  },
]

export function noticesFor(modelId: string): ModelNotice[] {
  return MODEL_NOTICES.filter((n) => n.match.test(modelId))
}

/** Optional eval summary; the data layer may attach it to a model route (see interface notes). */
export interface ModelEvalSummary {
  score: number
  run_at: string
  passed: boolean | null
}

export function routeEval(r: ModelRoute): ModelEvalSummary | null {
  const ev = (r as ModelRoute & { last_eval?: ModelEvalSummary | null }).last_eval
  return ev && typeof ev.score === "number" ? ev : null
}
