"use client"

import { useState, useTransition } from "react"
import { toast } from "sonner"

import { Button } from "@/components/ui/button"
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog"
import { Field, FieldDescription, FieldError, FieldLabel } from "@/components/ui/field"
import { InputGroup, InputGroupAddon, InputGroupInput, InputGroupText } from "@/components/ui/input-group"
import { Spinner } from "@/components/ui/spinner"
import { isQueued, WORKER_HINT } from "@/lib/commands"
import { releaseBatchAction } from "@/lib/data/actions"
import { formatNumber, pluralize } from "@/lib/format"

/** Release the next N candidates by priority (manual wave). */
export function ReleaseDialog({
  open,
  onOpenChange,
  campaignId,
  candidates,
}: {
  open: boolean
  onOpenChange: (open: boolean) => void
  campaignId: string
  candidates: number
}) {
  const [value, setValue] = useState(String(Math.min(25, Math.max(1, candidates))))
  const [error, setError] = useState<string | null>(null)
  const [pending, startTransition] = useTransition()

  function submit(e: React.FormEvent) {
    e.preventDefault()
    const n = Number(value)
    if (!Number.isInteger(n) || n < 1) return setError("Enter a whole number of at least 1")
    if (n > candidates) return setError(`Only ${pluralize(candidates, "candidate")} left`)
    setError(null)
    startTransition(async () => {
      const res = await releaseBatchAction(campaignId, n)
      if (!res.ok) {
        toast.error("Nothing released", { description: res.error })
        return
      }
      if (isQueued(res.data.command)) toast.success(`Release of ${pluralize(n, "org")} queued`, { description: WORKER_HINT })
      else toast.success(`${pluralize(res.data.released, "org")} released`, { description: "They join the crawl queue in priority order." })
      onOpenChange(false)
    })
  }

  return (
    <Dialog open={open} onOpenChange={(v) => !pending && onOpenChange(v)}>
      <DialogContent className="sm:max-w-sm">
        <DialogHeader>
          <DialogTitle>Release orgs</DialogTitle>
          <DialogDescription>
            Releases the highest-priority candidates (best expected qualification per dollar). {formatNumber(candidates)} candidates remain.
          </DialogDescription>
        </DialogHeader>
        <form id="release-form" onSubmit={submit} noValidate>
          <Field data-invalid={Boolean(error) || undefined}>
            <FieldLabel htmlFor="release-n">Number of orgs</FieldLabel>
            <InputGroup>
              <InputGroupInput
                id="release-n"
                type="number"
                inputMode="numeric"
                min={1}
                max={candidates}
                step={1}
                value={value}
                onChange={(e) => setValue(e.target.value)}
                aria-invalid={Boolean(error) || undefined}
                autoFocus
              />
              <InputGroupAddon align="inline-end">
                <InputGroupText>orgs</InputGroupText>
              </InputGroupAddon>
            </InputGroup>
            <FieldDescription>Spend starts as soon as they are crawled.</FieldDescription>
            <FieldError>{error}</FieldError>
          </Field>
        </form>
        <DialogFooter>
          <Button variant="outline" onClick={() => onOpenChange(false)} disabled={pending}>
            Cancel
          </Button>
          <Button type="submit" form="release-form" disabled={pending || candidates === 0}>
            {pending && <Spinner />}
            Release
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}
