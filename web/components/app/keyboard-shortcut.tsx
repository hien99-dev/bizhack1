"use client"

import { useSyncExternalStore } from "react"

import { Kbd, KbdGroup } from "@/components/ui/kbd"
import { cn } from "@/lib/utils"

const subscribe = () => () => {}
function getIsMac() {
  return /Mac|iPhone|iPad|iPod/i.test(navigator.platform || navigator.userAgent)
}

/** True on Apple platforms (client only; false during SSR, then corrected after hydration). */
export function useIsMac(): boolean {
  return useSyncExternalStore(subscribe, getIsMac, () => false)
}

const SYMBOLS_MAC: Record<string, string> = { mod: "⌘", alt: "⌥", shift: "⇧", ctrl: "⌃", enter: "↵", esc: "Esc" }
const SYMBOLS_OTHER: Record<string, string> = { mod: "Ctrl", alt: "Alt", shift: "Shift", ctrl: "Ctrl", enter: "Enter", esc: "Esc" }

/**
 * Renders a shortcut as <kbd> keys. Use "mod" for ⌘ (Mac) / Ctrl (others).
 * keys: "mod+k" | ["g", "c"] (sequence) | "?"
 */
export function KeyboardShortcut({
  keys,
  className,
  /** Visually separate a sequence ("g then c"). */
  sequence,
}: {
  keys: string | string[]
  className?: string
  sequence?: boolean
}) {
  const isMac = useIsMac()
  const symbols = isMac ? SYMBOLS_MAC : SYMBOLS_OTHER
  const parts = Array.isArray(keys) ? keys : keys.split("+")
  const label = parts.map((k) => symbols[k.toLowerCase()] ?? (k.length === 1 ? k.toUpperCase() : k)).join(sequence ? " then " : "+")
  return (
    <KbdGroup className={className} aria-label={label}>
      {parts.map((k, i) => (
        <span key={`${k}-${i}`} className="inline-flex items-center gap-1" aria-hidden>
          {sequence && i > 0 && <span className="text-[10px] text-muted-foreground">then</span>}
          <Kbd className={cn(k.length > 1 && !symbols[k.toLowerCase()] && "px-1.5")}>
            {symbols[k.toLowerCase()] ?? (k.length === 1 ? k.toUpperCase() : k)}
          </Kbd>
        </span>
      ))}
    </KbdGroup>
  )
}
