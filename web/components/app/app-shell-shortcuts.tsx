"use client"

import { KeyboardShortcut } from "@/components/app/keyboard-shortcut"
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from "@/components/ui/dialog"
import { cn } from "@/lib/utils"

/**
 * The console's keyboard shortcuts: one list feeds the "?" dialog, the settings reference and the
 * command palette hints. Keys use KeyboardShortcut syntax ("mod+k", ["g", "c"] for sequences).
 */
export interface ShortcutDef {
  keys: string | string[]
  sequence?: boolean
  label: string
  /** Alternative binding shown after "or". */
  alt?: string | string[]
}

export const KEYBOARD_SHORTCUTS: { group: string; items: ShortcutDef[] }[] = [
  {
    group: "General",
    items: [
      { keys: "mod+k", label: "Command palette", alt: "/" },
      { keys: "?", label: "Show keyboard shortcuts" },
      { keys: "mod+b", label: "Toggle sidebar" },
      { keys: "esc", label: "Close a dialog or menu" },
    ],
  },
  {
    group: "Go to",
    items: [
      { keys: ["g", "c"], sequence: true, label: "Campaigns" },
      { keys: ["g", "l"], sequence: true, label: "Leads" },
      { keys: ["g", "o"], sequence: true, label: "Organizations" },
      { keys: ["g", "s"], sequence: true, label: "Settings" },
    ],
  },
  {
    group: "Actions",
    items: [
      { keys: "c", label: "Create a campaign" },
      { keys: "mod+s", label: "Save changes (settings)" },
      { keys: "alt+↑", label: "Reorder a route (settings)", alt: "alt+↓" },
    ],
  },
  {
    group: "Command palette",
    items: [
      { keys: "↑", label: "Move between results", alt: "↓" },
      { keys: "enter", label: "Open the selected result" },
      { keys: "esc", label: "Close the palette" },
    ],
  },
]

/** Grouped definition list of shortcuts (used in the dialog and on Settings → General). */
export function KeyboardShortcutsList({ className, columns = 2 }: { className?: string; columns?: 1 | 2 }) {
  return (
    <div className={cn("grid gap-x-8 gap-y-6", columns === 2 && "md:grid-cols-2", className)}>
      {KEYBOARD_SHORTCUTS.map((g) => (
        <section key={g.group} aria-label={g.group} className="flex flex-col gap-2">
          <h3 className="text-label">{g.group}</h3>
          <dl className="flex flex-col divide-y rounded-lg border">
            {g.items.map((s) => (
              <div key={s.label} className="flex items-center justify-between gap-4 px-3 py-2">
                <dt className="text-sm">{s.label}</dt>
                <dd className="flex shrink-0 items-center gap-1.5 text-xs text-muted-foreground">
                  <KeyboardShortcut keys={s.keys} sequence={s.sequence} />
                  {s.alt && (
                    <>
                      or <KeyboardShortcut keys={s.alt} />
                    </>
                  )}
                </dd>
              </div>
            ))}
          </dl>
        </section>
      ))}
    </div>
  )
}

/** "?" dialog listing every shortcut. Esc closes it. */
export function ShortcutsDialog({ open, onOpenChange }: { open: boolean; onOpenChange: (open: boolean) => void }) {
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="max-h-[85svh] overflow-y-auto sm:max-w-2xl">
        <DialogHeader>
          <DialogTitle>Keyboard shortcuts</DialogTitle>
          <DialogDescription>
            Press <KeyboardShortcut keys="?" className="mx-0.5 inline-flex align-middle" /> anywhere to open this list. Shortcuts pause while you type in a field.
          </DialogDescription>
        </DialogHeader>
        <KeyboardShortcutsList />
      </DialogContent>
    </Dialog>
  )
}
