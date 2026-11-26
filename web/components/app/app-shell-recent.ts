"use client"

import { useCallback, useSyncExternalStore } from "react"

import type { SearchResult } from "@/lib/types"

/** Recently opened campaigns, orgs and leads (command palette), kept in localStorage. */

const KEY = "bizhack:recent-items"
const MAX = 6
const EVENT = "bizhack:recent-items"

export type RecentItem = Pick<SearchResult, "type" | "id" | "title" | "subtitle" | "country" | "href">

let cache: { raw: string | null; items: RecentItem[] } = { raw: null, items: [] }
const EMPTY: RecentItem[] = []

function read(): RecentItem[] {
  let raw: string | null = null
  try {
    raw = window.localStorage.getItem(KEY)
  } catch {
    return EMPTY
  }
  if (raw === cache.raw) return cache.items
  let items: RecentItem[] = []
  try {
    const parsed: unknown = raw ? JSON.parse(raw) : []
    if (Array.isArray(parsed)) {
      items = parsed
        .filter(
          (x): x is RecentItem =>
            typeof x === "object" &&
            x !== null &&
            ["campaign", "org", "lead"].includes((x as RecentItem).type) &&
            typeof (x as RecentItem).id === "string" &&
            typeof (x as RecentItem).title === "string" &&
            typeof (x as RecentItem).href === "string" &&
            // Only same-origin app paths (never javascript: or external URLs from tampered storage).
            (x as RecentItem).href.startsWith("/") &&
            !(x as RecentItem).href.startsWith("//"),
        )
        .slice(0, MAX)
    }
  } catch {
    items = []
  }
  cache = { raw, items }
  return items
}

function write(items: RecentItem[]) {
  try {
    window.localStorage.setItem(KEY, JSON.stringify(items.slice(0, MAX)))
  } catch {
    /* storage full or disabled: recents are a convenience only */
  }
  window.dispatchEvent(new Event(EVENT))
}

function subscribe(cb: () => void) {
  const onStorage = (e: StorageEvent) => {
    if (e.key === KEY) cb()
  }
  window.addEventListener(EVENT, cb)
  window.addEventListener("storage", onStorage)
  return () => {
    window.removeEventListener(EVENT, cb)
    window.removeEventListener("storage", onStorage)
  }
}

export function useRecentItems() {
  const items = useSyncExternalStore(subscribe, read, () => EMPTY)
  const add = useCallback((item: RecentItem) => {
    const { type, id, title, subtitle, country, href } = item
    write([{ type, id, title, subtitle, country, href }, ...read().filter((x) => !(x.type === item.type && x.id === item.id))])
  }, [])
  const clear = useCallback(() => write([]), [])
  return { items, add, clear }
}
