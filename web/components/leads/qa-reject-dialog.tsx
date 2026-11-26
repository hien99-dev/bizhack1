"use client"

import { ShieldX } from "lucide-react"
import { useId, useState, useTransition } from "react"

import { Button } from "@/components/ui/button"
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog"
import { Label } from "@/components/ui/label"
import { Spinner } from "@/components/ui/spinner"
import { Textarea } from "@/components/ui/textarea"
import { ToggleGroup, ToggleGroupItem } from "@/components/ui/toggle-group"

export const QA_REJECT_REASONS = [
  "Not a decision-maker",
  "Evidence doesn't meet the condition",
  "Evidence is outdated",
  "Wrong or bouncing contact",
  "Duplicate lead",
] as const

/** Reject one or more leads with a reason (a preset and/or a note). */
export function QaRejectDialog({
  open,
  onOpenChange,
  count = 1,
  onConfirm,
}: {
  open: boolean
  onOpenChange: (open: boolean) => void
  count?: number
  /** Resolve false to keep the dialog open (e.g. the action failed). */
  onConfirm: (reason: string) => Promise<boolean | void> | boolean | void
}) {
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="sm:max-w-lg">
        {/* Remount the form on every open so it starts empty. */}
        {open && <RejectForm count={count} onCancel={() => onOpenChange(false)} onConfirm={onConfirm} onDone={() => onOpenChange(false)} />}
      </DialogContent>
    </Dialog>
  )
}

function RejectForm({
  count,
  onCancel,
  onConfirm,
  onDone,
}: {
  count: number
  onCancel: () => void
  onConfirm: (reason: string) => Promise<boolean | void> | boolean | void
  onDone: () => void
}) {
  const [preset, setPreset] = useState("")
  const [note, setNote] = useState("")
  const [error, setError] = useState<string | null>(null)
  const [pending, startTransition] = useTransition()
  const noteId = useId()
  const errorId = useId()

  function submit(e: React.FormEvent) {
    e.preventDefault()
    const reason = [preset, note.trim()].filter(Boolean).join(" — ")
    if (!reason) {
      setError("Pick a reason or add a note")
      return
    }
    startTransition(async () => {
      const ok = await onConfirm(reason)
      if (ok !== false) onDone()
    })
  }

  return (
    <form onSubmit={submit} className="flex flex-col gap-4">
      <DialogHeader>
        <DialogTitle>{count === 1 ? "Reject this lead" : `Reject ${count} leads`}</DialogTitle>
        <DialogDescription>
          Marks {count === 1 ? "it" : "them"} as QA failed. The reason feeds the precision report and prompt tuning.
        </DialogDescription>
      </DialogHeader>
      <div className="flex flex-col gap-2">
        <span id={`${noteId}-presets`} className="text-label">
          Reason
        </span>
        <ToggleGroup
          type="single"
          variant="outline"
          size="sm"
          spacing={1.5}
          value={preset}
          onValueChange={(v) => {
            setPreset(v)
            setError(null)
          }}
          aria-labelledby={`${noteId}-presets`}
          className="w-full flex-wrap justify-start"
        >
          {QA_REJECT_REASONS.map((r) => (
            <ToggleGroupItem key={r} value={r} className="h-8 flex-none px-2.5 text-xs data-[state=on]:border-danger/40 data-[state=on]:bg-danger-soft data-[state=on]:text-danger-soft-foreground">
              {r}
            </ToggleGroupItem>
          ))}
        </ToggleGroup>
      </div>
      <div className="flex flex-col gap-2">
        <Label htmlFor={noteId}>Note (optional)</Label>
        <Textarea
          id={noteId}
          value={note}
          onChange={(e) => {
            setNote(e.target.value)
            setError(null)
          }}
          maxLength={400}
          rows={3}
          placeholder="What's wrong? e.g. the director left in 2025"
          aria-invalid={error ? true : undefined}
          aria-describedby={error ? errorId : undefined}
        />
        {error && (
          <p id={errorId} role="alert" className="text-sm text-danger-soft-foreground">
            {error}
          </p>
        )}
      </div>
      <DialogFooter>
        <Button type="button" variant="outline" onClick={onCancel} disabled={pending}>
          Cancel
        </Button>
        <Button type="submit" variant="destructive" disabled={pending}>
          {pending ? <Spinner /> : <ShieldX aria-hidden />}
          {count === 1 ? "Reject lead" : `Reject ${count} leads`}
        </Button>
      </DialogFooter>
    </form>
  )
}
