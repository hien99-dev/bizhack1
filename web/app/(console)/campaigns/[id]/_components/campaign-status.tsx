"use client"

import { createContext, useCallback, useContext, useOptimistic, useTransition } from "react"
import { toast } from "sonner"

import { StatusBadge } from "@/components/app/status-badge"
import { commandStateLabel, isQueued, WORKER_HINT } from "@/lib/commands"
import { updateCampaignStatusAction } from "@/lib/data/actions"
import type { CampaignStatus } from "@/lib/types"

interface StatusMessages {
  success: string
  description?: string
  undo?: { label: string; status: CampaignStatus }
}

interface CampaignStatusContextValue {
  campaignId: string
  /** Optimistic status (updates instantly, reverts if the mutation fails). */
  status: CampaignStatus
  pending: boolean
  /** Resolves true when the server accepted the change. */
  changeStatus: (next: CampaignStatus, messages: StatusMessages) => Promise<boolean>
}

const CampaignStatusContext = createContext<CampaignStatusContextValue | null>(null)

export function useCampaignStatus(): CampaignStatusContextValue {
  const ctx = useContext(CampaignStatusContext)
  if (!ctx) throw new Error("useCampaignStatus must be used inside <CampaignStatusProvider>")
  return ctx
}

/**
 * Shares one optimistic campaign status between the header badge and the action buttons, so a
 * click on Pause flips the badge immediately; the server action then refreshes the route.
 */
export function CampaignStatusProvider({ campaignId, status, children }: { campaignId: string; status: CampaignStatus; children: React.ReactNode }) {
  const [optimistic, setOptimistic] = useOptimistic(status)
  const [pending, startTransition] = useTransition()

  const changeStatus = useCallback(
    (next: CampaignStatus, messages: StatusMessages) =>
      new Promise<boolean>((resolve) => {
        startTransition(async () => {
          setOptimistic(next)
          const res = await updateCampaignStatusAction(campaignId, next)
          if (res.ok && isQueued(res.data.command)) {
            // Postgres mode: the worker changes the status; the header shows the queued command.
            toast.success(commandStateLabel(res.data.command.kind, res.data.command.status), { description: WORKER_HINT })
            resolve(true)
          } else if (res.ok) {
            const undo = messages.undo
            toast.success(messages.success, {
              description: messages.description,
              action: undo
                ? {
                    label: undo.label,
                    onClick: () => {
                      void updateCampaignStatusAction(campaignId, undo.status).then((r) =>
                        r.ok ? toast.success("Change undone") : toast.error("Couldn't undo", { description: r.error }),
                      )
                    },
                  }
                : undefined,
            })
            resolve(true)
          } else {
            toast.error("Status not changed", { description: res.error })
            resolve(false)
          }
        })
      }),
    [campaignId, setOptimistic],
  )

  return (
    <CampaignStatusContext.Provider value={{ campaignId, status: optimistic, pending, changeStatus }}>{children}</CampaignStatusContext.Provider>
  )
}

/** Header status badge that reflects optimistic changes. */
export function CampaignStatusBadge() {
  const { status } = useCampaignStatus()
  return <StatusBadge kind="campaign" status={status} tooltip />
}
