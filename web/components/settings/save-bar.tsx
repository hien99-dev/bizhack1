"use client"

import { LoaderCircle, Undo2 } from "lucide-react"
import { useEffect, useRef } from "react"

import { KeyboardShortcut } from "@/components/app/keyboard-shortcut"
import { Button } from "@/components/ui/button"
import { pluralize } from "@/lib/format"
import { cn } from "@/lib/utils"

/**
 * Sticky "unsaved changes" bar for settings forms. Render it as the last child of the <form>;
 * it sticks to the bottom of the viewport while the form is taller than the screen.
 * ⌘S / Ctrl+S submits while there are changes; leaving the page with changes asks first.
 */
export function SaveBar({
  dirtyCount,
  saving = false,
  onDiscard,
  onSave,
  className,
}: {
  /** Number of changed items; the bar is hidden at 0. */
  dirtyCount: number
  saving?: boolean
  onDiscard: () => void
  /** Called by ⌘S. The Save button itself is type="submit". */
  onSave: () => void
  className?: string
}) {
  const visible = dirtyCount > 0
  useSaveShortcut(visible && !saving, onSave)
  useUnsavedChangesWarning(visible)

  return (
    <div
      className={cn("pointer-events-none sticky bottom-4 z-20 flex justify-center", !visible && "hidden", className)}
      role="region"
      aria-label="Unsaved changes"
    >
      <div
        className={cn(
          "pointer-events-auto flex w-full max-w-xl items-center gap-3 rounded-xl border bg-popover py-2 pr-2 pl-4 text-popover-foreground shadow-lg",
          "motion-safe:animate-in motion-safe:fade-in motion-safe:slide-in-from-bottom-2",
        )}
      >
        <span className="size-2 shrink-0 rounded-full bg-warning" aria-hidden />
        <p className="min-w-0 flex-1 truncate text-sm" aria-live="polite">
          <span className="font-medium">{pluralize(dirtyCount, "unsaved change")}</span>
        </p>
        <Button type="button" variant="ghost" size="sm" onClick={onDiscard} disabled={saving}>
          <Undo2 aria-hidden />
          Discard
        </Button>
        <Button type="submit" size="sm" disabled={saving} aria-keyshortcuts="Meta+S Control+S">
          {saving && <LoaderCircle aria-hidden className="motion-safe:animate-spin" />}
          Save changes
          <KeyboardShortcut keys="mod+s" className="hidden opacity-80 sm:inline-flex [&_kbd]:bg-primary-foreground/15 [&_kbd]:text-primary-foreground" />
        </Button>
      </div>
    </div>
  )
}

/** ⌘S / Ctrl+S → onSave (only while `enabled`). */
export function useSaveShortcut(enabled: boolean, onSave: () => void) {
  const ref = useRef(onSave)
  useEffect(() => {
    ref.current = onSave
  })
  useEffect(() => {
    if (!enabled) return
    function onKey(e: KeyboardEvent) {
      if ((e.metaKey || e.ctrlKey) && !e.altKey && !e.shiftKey && e.key.toLowerCase() === "s") {
        e.preventDefault()
        ref.current()
      }
    }
    window.addEventListener("keydown", onKey)
    return () => window.removeEventListener("keydown", onKey)
  }, [enabled])
}

/** Browser "leave site?" prompt while there are unsaved changes. */
export function useUnsavedChangesWarning(dirty: boolean) {
  useEffect(() => {
    if (!dirty) return
    function onBeforeUnload(e: BeforeUnloadEvent) {
      e.preventDefault()
    }
    window.addEventListener("beforeunload", onBeforeUnload)
    return () => window.removeEventListener("beforeunload", onBeforeUnload)
  }, [dirty])
}
