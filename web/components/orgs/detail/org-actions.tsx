"use client"

import { ChevronDown, RotateCcw } from "lucide-react"
import { useRouter } from "next/navigation"
import { useState } from "react"
import { toast } from "sonner"

import { ConfirmDialog } from "@/components/app/confirm-dialog"
import { Button } from "@/components/ui/button"
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu"
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select"
import { isQueued, WORKER_HINT } from "@/lib/commands"
import { requeueOrgAction } from "@/lib/data/actions"
import { ORG_STATUS_META } from "@/lib/status"
import type { OrgStatus } from "@/lib/types"

type RequeueStage = "crawl" | "qualify" | "social" | "people" | "email"

const STAGES: { stage: RequeueStage; label: string; description: string; cost: string }[] = [
  { stage: "crawl", label: "Crawl", description: "Re-fetch the website, then run every later stage again", cost: "≈ $0.002 per org" },
  { stage: "qualify", label: "Qualify", description: "Re-run LLM qualification on the pages already crawled", cost: "≈ $0.0005 per org" },
  { stage: "social", label: "Social", description: "Re-check Facebook / Instagram for evidence", cost: "≈ $0.0023 per profile" },
  { stage: "people", label: "People", description: "Look for decision-makers again", cost: "≈ $0.003 per org" },
  { stage: "email", label: "Email", description: "Find and verify contact emails again", cost: "≈ $0.001 per email" },
]

/** Re-run this org from a pipeline stage (with a confirm dialog — it spends money). */
export function RequeueOrgButton({ campaignId, campaignName, orgId, status }: { campaignId: string; campaignName: string; orgId: string; status: OrgStatus }) {
  const [stage, setStage] = useState<(typeof STAGES)[number] | null>(null)
  return (
    <>
      <DropdownMenu>
        <DropdownMenuTrigger asChild>
          <Button variant="outline">
            <RotateCcw aria-hidden />
            Re-queue
            <ChevronDown aria-hidden className="opacity-60" />
          </Button>
        </DropdownMenuTrigger>
        <DropdownMenuContent align="end" className="w-72">
          <DropdownMenuLabel className="text-xs font-normal text-muted-foreground">
            Re-run from a stage · currently {ORG_STATUS_META[status].label.toLowerCase()}
          </DropdownMenuLabel>
          <DropdownMenuSeparator />
          {STAGES.map((s) => (
            <DropdownMenuItem key={s.stage} onSelect={() => setStage(s)} className="flex-col items-start gap-0.5">
              <span className="font-medium">{s.label}</span>
              <span className="text-xs text-muted-foreground">{s.description}</span>
            </DropdownMenuItem>
          ))}
        </DropdownMenuContent>
      </DropdownMenu>
      <ConfirmDialog
        open={stage !== null}
        onOpenChange={(o) => !o && setStage(null)}
        title={stage ? `Re-run from ${stage.label.toLowerCase()}?` : "Re-run"}
        description={
          stage ? (
            <>
              {stage.description} in <span className="font-medium text-foreground">{campaignName}</span>. Estimated cost {stage.cost}. The current verdict and
              contacts stay until the new run replaces them.
            </>
          ) : undefined
        }
        confirmLabel="Re-queue"
        onConfirm={async () => {
          if (!stage) return
          const res = await requeueOrgAction(campaignId, orgId, stage.stage)
          if (!res.ok) {
            toast.error("Couldn't re-queue", { description: res.error })
            return false
          }
          toast.success(isQueued(res.data) ? `Re-run from ${stage.label.toLowerCase()} queued` : `Re-queued from ${stage.label.toLowerCase()}`, {
            description: isQueued(res.data) ? WORKER_HINT : "The pipeline picks it up in the next batch.",
          })
        }}
      />
    </>
  )
}

/** Switch which campaign membership the timeline and verdict describe (?campaign=). */
export function MembershipSwitcher({
  orgId,
  current,
  memberships,
}: {
  orgId: string
  current: string
  memberships: { campaign_id: string; campaign_name: string; status: OrgStatus }[]
}) {
  const router = useRouter()
  return (
    <Select
      value={current}
      onValueChange={(v) => {
        const params = new URLSearchParams(window.location.search)
        params.set("campaign", v)
        router.push(`/organizations/${orgId}?${params.toString()}`, { scroll: false })
      }}
    >
      <SelectTrigger className="w-64 max-w-full" aria-label="Campaign shown on this page">
        <SelectValue />
      </SelectTrigger>
      <SelectContent align="end">
        {memberships.map((m) => {
          const Icon = ORG_STATUS_META[m.status].icon
          return (
            <SelectItem key={m.campaign_id} value={m.campaign_id}>
              <Icon aria-hidden className="text-muted-foreground" />
              <span className="truncate">{m.campaign_name}</span>
            </SelectItem>
          )
        })}
      </SelectContent>
    </Select>
  )
}
