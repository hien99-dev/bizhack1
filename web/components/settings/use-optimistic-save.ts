"use client"

import { useCallback, useRef, useState } from "react"
import type { FieldValues, UseFormReturn } from "react-hook-form"
import { toast } from "sonner"

import type { ActionResult } from "@/lib/data/actions"

export interface SaveTask {
  /** Stable key (e.g. route id) used to rebuild defaults after a partial failure. */
  key: string
  label: string
  run: () => Promise<ActionResult<unknown>>
}

/**
 * Optimistic save for settings forms: the form is marked saved immediately (the save bar
 * disappears and a toast confirms), the tasks run one by one, and on failure the unsaved draft
 * is restored for the items that failed so the user can retry.
 */
export function useOptimisticSave<V extends FieldValues>(form: UseFormReturn<V>) {
  const [saving, setSaving] = useState(false)
  const busy = useRef(false)

  const save = useCallback(
    async ({
      draft,
      tasks,
      rebuildDefaults,
      success,
      description,
      onRetry,
    }: {
      draft: V
      tasks: SaveTask[]
      /** Defaults after a partial failure: draft for succeeded keys, previous values for the rest. */
      rebuildDefaults: (prev: V, draft: V, succeeded: Set<string>) => V
      success: string
      description?: string
      onRetry?: () => void
    }) => {
      if (busy.current || tasks.length === 0) return
      busy.current = true
      setSaving(true)
      const prev = structuredClone(form.formState.defaultValues ?? draft) as V
      // Optimistic: treat the draft as saved right away.
      form.reset(draft)
      const id = toast.success(success, { description })
      const succeeded = new Set<string>()
      const failures: { task: SaveTask; error: string }[] = []
      try {
        for (const task of tasks) {
          const res = await task.run().catch((err: unknown) => ({ ok: false as const, error: err instanceof Error ? err.message : "Network error" }))
          if (res.ok) succeeded.add(task.key)
          else failures.push({ task, error: res.error })
        }
      } finally {
        busy.current = false
        setSaving(false)
      }
      if (failures.length === 0) return
      // Roll back: restore defaults for what failed, keep the user's draft as unsaved changes.
      form.reset(rebuildDefaults(prev, draft, succeeded))
      form.reset(draft, { keepDefaultValues: true })
      const first = failures[0]
      toast.error(
        failures.length === tasks.length ? "Changes weren't saved" : `${failures.length} of ${tasks.length} changes weren't saved`,
        {
          id,
          description: failures.length === 1 ? `${first.task.label}: ${first.error}` : first.error,
          action: onRetry ? { label: "Retry", onClick: onRetry } : undefined,
          duration: 10_000,
        },
      )
    },
    [form],
  )

  return { saving, save }
}
