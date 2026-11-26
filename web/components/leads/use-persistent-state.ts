"use client"

import { useCallback, useMemo, useSyncExternalStore } from "react"

/**
 * localStorage-backed state for view preferences (column visibility, density). Renders the
 * default on the server and during hydration, then the stored value — no hydration mismatch.
 */

const EVENT = "bizhack:persistent-state"

function subscribe(onChange: () => void) {
  window.addEventListener("storage", onChange)
  window.addEventListener(EVENT, onChange)
  return () => {
    window.removeEventListener("storage", onChange)
    window.removeEventListener(EVENT, onChange)
  }
}

function read(key: string): string | null {
  try {
    return window.localStorage.getItem(key)
  } catch {
    return null
  }
}

export function usePersistentState<T>(key: string, fallback: T, validate?: (v: unknown) => v is T): [T, (next: T | ((prev: T) => T)) => void] {
  const raw = useSyncExternalStore(
    subscribe,
    () => read(key),
    () => null,
  )
  const value = useMemo(() => {
    if (raw === null) return fallback
    try {
      const parsed: unknown = JSON.parse(raw)
      return validate ? (validate(parsed) ? parsed : fallback) : (parsed as T)
    } catch {
      return fallback
    }
    // `fallback` is expected to be a stable constant.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [raw])

  const set = useCallback(
    (next: T | ((prev: T) => T)) => {
      const current = (() => {
        const r = read(key)
        if (r === null) return fallback
        try {
          return JSON.parse(r) as T
        } catch {
          return fallback
        }
      })()
      const resolved = typeof next === "function" ? (next as (prev: T) => T)(current) : next
      try {
        window.localStorage.setItem(key, JSON.stringify(resolved))
      } catch {
        // Storage full or blocked: preference just won't persist.
      }
      window.dispatchEvent(new Event(EVENT))
    },
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [key],
  )

  return [value, set]
}
