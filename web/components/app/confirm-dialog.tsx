"use client"

import { useState, useTransition } from "react"

import {
  AlertDialog,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
  AlertDialogTrigger,
} from "@/components/ui/alert-dialog"
import { Button } from "@/components/ui/button"
import { Spinner } from "@/components/ui/spinner"

export interface ConfirmDialogProps {
  /** Element that opens the dialog (rendered with asChild). Omit when controlling `open`. */
  trigger?: React.ReactNode
  title: string
  description?: React.ReactNode
  confirmLabel?: string
  cancelLabel?: string
  /** Red confirm button for destructive / irreversible actions. */
  destructive?: boolean
  /** Runs on confirm; the dialog stays open (with a spinner) until it resolves. Return false to keep it open. */
  onConfirm: () => void | boolean | Promise<void | boolean>
  open?: boolean
  onOpenChange?: (open: boolean) => void
}

/** Confirmation for destructive or costly actions. Esc / Cancel closes; focus returns to the trigger. */
export function ConfirmDialog({
  trigger,
  title,
  description,
  confirmLabel = "Confirm",
  cancelLabel = "Cancel",
  destructive = false,
  onConfirm,
  open: openProp,
  onOpenChange,
}: ConfirmDialogProps) {
  const [openState, setOpenState] = useState(false)
  const [pending, startTransition] = useTransition()
  const open = openProp ?? openState
  const setOpen = (v: boolean) => {
    if (pending) return
    setOpenState(v)
    onOpenChange?.(v)
  }
  return (
    <AlertDialog open={open} onOpenChange={setOpen}>
      {trigger && <AlertDialogTrigger asChild>{trigger}</AlertDialogTrigger>}
      <AlertDialogContent>
        <AlertDialogHeader>
          <AlertDialogTitle>{title}</AlertDialogTitle>
          {description && <AlertDialogDescription>{description}</AlertDialogDescription>}
        </AlertDialogHeader>
        <AlertDialogFooter>
          <AlertDialogCancel disabled={pending}>{cancelLabel}</AlertDialogCancel>
          <Button
            variant={destructive ? "destructive" : "default"}
            disabled={pending}
            onClick={() =>
              startTransition(async () => {
                const result = await onConfirm()
                if (result !== false) {
                  setOpenState(false)
                  onOpenChange?.(false)
                }
              })
            }
          >
            {pending && <Spinner />}
            {confirmLabel}
          </Button>
        </AlertDialogFooter>
      </AlertDialogContent>
    </AlertDialog>
  )
}
