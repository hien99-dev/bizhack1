import {
  CheckCheck,
  CircleCheck,
  CircleCheckBig,
  CircleSlash,
  FileCode2,
  Layers,
  Pause,
  PencilLine,
  Play,
  ShieldCheck,
  TriangleAlert,
  Wallet,
  Zap,
  type LucideIcon,
} from "lucide-react"

import type { StatusTone } from "@/lib/status"
import type { ActivityEvent } from "@/lib/types"

export type ActivityGroup = "lifecycle" | "waves" | "budget" | "leads" | "quality"

export interface ActivityKindMeta {
  label: string
  icon: LucideIcon
  tone: StatusTone
  group: ActivityGroup
}

/** Event kind → label, icon and tone. Meaning is always icon + text, never colour alone. */
export const ACTIVITY_KIND_META: Record<ActivityEvent["kind"], ActivityKindMeta> = {
  created: { label: "Created", icon: PencilLine, tone: "muted", group: "lifecycle" },
  spec_compiled: { label: "Spec compiled", icon: FileCode2, tone: "info", group: "lifecycle" },
  approved: { label: "Approved", icon: CircleCheck, tone: "info", group: "lifecycle" },
  started: { label: "Started", icon: Play, tone: "success", group: "lifecycle" },
  paused: { label: "Paused", icon: Pause, tone: "warning", group: "lifecycle" },
  resumed: { label: "Resumed", icon: Play, tone: "success", group: "lifecycle" },
  completed: { label: "Completed", icon: CheckCheck, tone: "success", group: "lifecycle" },
  exhausted: { label: "Universe exhausted", icon: CircleSlash, tone: "warning", group: "lifecycle" },
  wave_released: { label: "Wave released", icon: Layers, tone: "info", group: "waves" },
  budget_alert: { label: "Budget warning", icon: TriangleAlert, tone: "warning", group: "budget" },
  budget_blocked: { label: "Budget reached", icon: Wallet, tone: "danger", group: "budget" },
  leads_ready: { label: "New leads", icon: CircleCheckBig, tone: "success", group: "leads" },
  qa_sample: { label: "QA sample", icon: ShieldCheck, tone: "neutral", group: "quality" },
  error_spike: { label: "Provider errors", icon: Zap, tone: "danger", group: "quality" },
}

export const ACTIVITY_GROUP_LABEL: Record<ActivityGroup, string> = {
  lifecycle: "Status changes",
  waves: "Waves",
  budget: "Budget",
  leads: "Leads",
  quality: "QA and errors",
}
