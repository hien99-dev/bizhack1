"use client"

import {
  Building2,
  Clock,
  Contact,
  Cpu,
  Download,
  History,
  Keyboard,
  LoaderCircle,
  Megaphone,
  Monitor,
  Moon,
  PanelLeft,
  PlugZap,
  Plus,
  Search,
  Settings,
  SlidersHorizontal,
  Sun,
  SunMoon,
  Wallet,
  type LucideIcon,
} from "lucide-react"
import { useTheme } from "next-themes"
import { usePathname, useRouter } from "next/navigation"
import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState } from "react"
import { toast } from "sonner"

import { exportLeadsCsv } from "@/components/app/app-shell-export"
import { useRecentItems, type RecentItem } from "@/components/app/app-shell-recent"
import { ShortcutsDialog } from "@/components/app/app-shell-shortcuts"
import { CountryBadge } from "@/components/app/country-badge"
import { KeyboardShortcut } from "@/components/app/keyboard-shortcut"
import { StatusBadge } from "@/components/app/status-badge"
import { TierBadge } from "@/components/app/tier-badge"
import { Command, CommandEmpty, CommandGroup, CommandInput, CommandItem, CommandList, CommandSeparator } from "@/components/ui/command"
import { Dialog, DialogContent, DialogDescription, DialogTitle } from "@/components/ui/dialog"
import { countryLang } from "@/lib/countries"
import { searchAction } from "@/lib/data/actions"
import { matchesQuery, detectScript } from "@/lib/translit"
import { CAMPAIGN_STATUSES, CONTACT_TIERS, type CampaignStatus, type ContactTier, type SearchResult } from "@/lib/types"
import { cn } from "@/lib/utils"

/* -------------------------------------------------------------------------------------------- */
/* Context                                                                                       */
/* -------------------------------------------------------------------------------------------- */

interface CommandPaletteContextValue {
  open: boolean
  setOpen: (open: boolean) => void
  toggle: () => void
  /** Open the keyboard-shortcuts dialog ("?"). */
  openShortcuts: () => void
}

const CommandPaletteContext = createContext<CommandPaletteContextValue | null>(null)

/** Open/close the palette (or the shortcuts dialog) from anywhere. */
export function useCommandPalette(): CommandPaletteContextValue {
  const ctx = useContext(CommandPaletteContext)
  if (!ctx) throw new Error("useCommandPalette must be used inside <CommandPaletteProvider>")
  return ctx
}

/* -------------------------------------------------------------------------------------------- */
/* Commands                                                                                      */
/* -------------------------------------------------------------------------------------------- */

export interface PaletteCommand {
  id: string
  label: string
  group: "Navigate" | "Actions" | "Settings" | "Theme"
  icon: LucideIcon
  keywords?: string[]
  /** Shortcut hint, e.g. ["g", "c"] (sequence) or "mod+k". */
  shortcut?: string | string[]
  sequence?: boolean
  href?: string
  run?: () => void
  /** Only list it once the user types (keeps the default list short). */
  searchOnly?: boolean
}

export const NAV_SHORTCUTS: { keys: [string, string]; href: string; label: string; icon: LucideIcon }[] = [
  { keys: ["g", "c"], href: "/campaigns", label: "Campaigns", icon: Megaphone },
  { keys: ["g", "l"], href: "/leads", label: "Leads", icon: Contact },
  { keys: ["g", "o"], href: "/organizations", label: "Organizations", icon: Building2 },
  { keys: ["g", "s"], href: "/settings", label: "Settings", icon: Settings },
]

const SETTINGS_PAGES: { href: string; label: string; icon: LucideIcon; keywords: string[] }[] = [
  { href: "/settings/providers", label: "Providers", icon: PlugZap, keywords: ["routes", "adapters", "apify", "dataforseo", "caps", "circuit"] },
  { href: "/settings/models", label: "Models", icon: Cpu, keywords: ["llm", "openrouter", "gemini", "glm", "eval", "tokens"] },
  { href: "/settings/budgets", label: "Budgets", icon: Wallet, keywords: ["spend", "cost", "alerts", "limits", "money"] },
  { href: "/settings/general", label: "General", icon: SlidersHorizontal, keywords: ["workspace", "defaults", "country", "linkedin", "qa"] },
]

const RESULT_ICON: Record<SearchResult["type"], LucideIcon> = { campaign: Megaphone, org: Building2, lead: Contact }
const RESULT_GROUP: Record<SearchResult["type"], string> = { campaign: "Campaigns", org: "Organizations", lead: "Leads" }

function isTypingTarget(el: EventTarget | null): boolean {
  if (!(el instanceof HTMLElement)) return false
  return el.isContentEditable || ["INPUT", "TEXTAREA", "SELECT"].includes(el.tagName) || el.closest("[role=dialog],[role=alertdialog],[role=menu],[role=listbox]") !== null
}

/** The sidebar listens for ⌘B / Ctrl+B on window; reuse that instead of coupling to its context. */
function toggleSidebar() {
  const mac = /Mac|iPhone|iPad|iPod/i.test(navigator.platform || navigator.userAgent)
  window.dispatchEvent(new KeyboardEvent("keydown", { key: "b", metaKey: mac, ctrlKey: !mac, bubbles: true }))
}

/* -------------------------------------------------------------------------------------------- */
/* Provider + global shortcuts                                                                   */
/* -------------------------------------------------------------------------------------------- */

/**
 * Mounts the ⌘K / Ctrl+K palette, the "?" shortcuts dialog and the global shortcuts:
 * ⌘K / Ctrl+K or "/" open the palette · "?" lists shortcuts · g then c/l/o/s navigates ·
 * c creates a campaign. Single-key shortcuts pause while focus is in a field, menu or dialog.
 */
export function CommandPaletteProvider({ children }: { children: React.ReactNode }) {
  const [open, setOpenState] = useState(false)
  const [shortcutsOpen, setShortcutsOpen] = useState(false)
  const [goPending, setGoPending] = useState(false)
  const router = useRouter()
  const goTimer = useRef<number | null>(null)

  const setOpen = useCallback((o: boolean) => {
    setOpenState(o)
    if (o) setShortcutsOpen(false)
  }, [])
  const toggle = useCallback(() => setOpen(!open), [open, setOpen])
  const openShortcuts = useCallback(() => {
    setOpenState(false)
    setShortcutsOpen(true)
  }, [])

  useEffect(() => {
    function clearGo() {
      if (goTimer.current !== null) window.clearTimeout(goTimer.current)
      goTimer.current = null
      setGoPending(false)
    }
    function onKey(e: KeyboardEvent) {
      if ((e.metaKey || e.ctrlKey) && !e.altKey && !e.shiftKey && e.key.toLowerCase() === "k") {
        e.preventDefault()
        setShortcutsOpen(false)
        setOpenState((o) => !o)
        return
      }
      if (e.metaKey || e.ctrlKey || e.altKey || e.defaultPrevented || e.repeat || isTypingTarget(e.target)) return
      const key = e.key.toLowerCase()
      if (goTimer.current !== null) {
        clearGo()
        const nav = NAV_SHORTCUTS.find((n) => n.keys[1] === key)
        if (nav) {
          e.preventDefault()
          router.push(nav.href)
        }
        return
      }
      if (key === "g" && !e.shiftKey) {
        setGoPending(true)
        goTimer.current = window.setTimeout(clearGo, 1500)
      } else if (key === "/") {
        e.preventDefault()
        setOpenState(true)
      } else if (e.key === "?") {
        e.preventDefault()
        setShortcutsOpen(true)
      } else if (key === "c" && !e.shiftKey) {
        e.preventDefault()
        router.push("/campaigns/new")
      }
    }
    window.addEventListener("keydown", onKey)
    return () => {
      window.removeEventListener("keydown", onKey)
      if (goTimer.current !== null) window.clearTimeout(goTimer.current)
    }
  }, [router])

  const value = useMemo(() => ({ open, setOpen, toggle, openShortcuts }), [open, setOpen, toggle, openShortcuts])
  return (
    <CommandPaletteContext.Provider value={value}>
      {children}
      <CommandPalette open={open} onOpenChange={setOpen} onShowShortcuts={openShortcuts} />
      <ShortcutsDialog open={shortcutsOpen} onOpenChange={setShortcutsOpen} />
      <GoToHint visible={goPending} />
    </CommandPaletteContext.Provider>
  )
}

/** Small hint after pressing "g", listing the second keys. */
function GoToHint({ visible }: { visible: boolean }) {
  return (
    <div aria-live="polite" className="pointer-events-none fixed inset-x-0 bottom-6 z-50 flex justify-center">
      {visible && (
        <div className="flex items-center gap-3 rounded-full border bg-popover px-4 py-2 text-xs text-popover-foreground shadow-lg motion-safe:animate-in motion-safe:fade-in motion-safe:slide-in-from-bottom-1">
          <span className="font-medium">Go to…</span>
          {NAV_SHORTCUTS.map((n) => (
            <span key={n.href} className="inline-flex items-center gap-1.5 text-muted-foreground">
              <KeyboardShortcut keys={n.keys[1]} />
              {n.label}
            </span>
          ))}
        </div>
      )}
    </div>
  )
}

/* -------------------------------------------------------------------------------------------- */
/* Palette                                                                                       */
/* -------------------------------------------------------------------------------------------- */

function useDebounced<T>(value: T, ms: number): T {
  const [v, setV] = useState(value)
  useEffect(() => {
    const t = setTimeout(() => setV(value), ms)
    return () => clearTimeout(t)
  }, [value, ms])
  return v
}

/** Pull the tier / campaign status that search results carry in their subtitle ("B2 · …"). */
function parseResult(r: Pick<SearchResult, "type" | "subtitle">): { tier?: ContactTier; status?: CampaignStatus; text: string | null } {
  if (r.type === "lead" && r.subtitle) {
    const m = /^(A1|A2|B1|B2|C|D) · (.*)$/.exec(r.subtitle)
    if (m && (CONTACT_TIERS as readonly string[]).includes(m[1])) return { tier: m[1] as ContactTier, text: m[2] || null }
  }
  if (r.type === "campaign" && r.subtitle) {
    const s = r.subtitle.trim().replaceAll(" ", "_")
    if ((CAMPAIGN_STATUSES as readonly string[]).includes(s)) return { status: s as CampaignStatus, text: null }
  }
  return { text: r.subtitle }
}

function resultLang(r: Pick<SearchResult, "type" | "title" | "country">): string | undefined {
  if (r.type === "campaign" || !r.country) return undefined
  const script = detectScript(r.title)
  return script ? countryLang(r.country, script) : undefined
}

export function CommandPalette({
  open,
  onOpenChange,
  onShowShortcuts,
}: {
  open: boolean
  onOpenChange: (open: boolean) => void
  /** Wires the "Keyboard shortcuts" action (the provider passes this). */
  onShowShortcuts?: () => void
}) {
  const router = useRouter()
  const pathname = usePathname()
  const { setTheme, resolvedTheme } = useTheme()
  const recent = useRecentItems()
  const [query, setQuery] = useState("")
  const q = query.trim()
  const debounced = useDebounced(q, 180)
  const [found, setFound] = useState<{ q: string; results: SearchResult[]; error: string | null } | null>(null)

  const campaignId = /^\/campaigns\/([^/]+)/.exec(pathname)?.[1]
  const inCampaign = campaignId !== undefined && campaignId !== "new"

  const runExport = useCallback((scope: "all" | "campaign") => {
    const filters = scope === "campaign" && campaignId ? { campaign_id: campaignId } : {}
    const p = exportLeadsCsv(filters, scope === "campaign" ? "campaign" : "all")
    toast.promise(p, {
      loading: "Preparing CSV…",
      success: (n) => (n === 0 ? "No leads to export yet" : `Exported ${n.toLocaleString("en-US")} leads`),
      error: (e: unknown) => ({ message: "Export failed", description: e instanceof Error ? e.message : "Please try again." }),
    })
  }, [campaignId])

  const commands: PaletteCommand[] = useMemo(
    () => [
      ...NAV_SHORTCUTS.map(
        (n): PaletteCommand => ({ id: `nav:${n.href}`, label: n.label, group: "Navigate", icon: n.icon, href: n.href, shortcut: n.keys, sequence: true, keywords: ["go to"] }),
      ),
      { id: "new-campaign", label: "New campaign", group: "Actions", icon: Plus, href: "/campaigns/new", shortcut: "c", keywords: ["create", "wizard", "add"] },
      ...(inCampaign
        ? [{ id: "export:campaign", label: "Export this campaign's leads (CSV)", group: "Actions" as const, icon: Download, run: () => runExport("campaign"), keywords: ["download", "csv", "export"] }]
        : []),
      { id: "export:all", label: inCampaign ? "Export all leads (CSV)" : "Export leads (CSV)", group: "Actions", icon: Download, run: () => runExport("all"), keywords: ["download", "csv", "export"] },
      {
        id: "toggle-theme",
        label: resolvedTheme === "dark" ? "Switch to light theme" : "Switch to dark theme",
        group: "Actions",
        icon: SunMoon,
        run: () => setTheme(resolvedTheme === "dark" ? "light" : "dark"),
        keywords: ["toggle theme", "appearance", "dark", "light", "mode"],
      },
      { id: "toggle-sidebar", label: "Toggle sidebar", group: "Actions", icon: PanelLeft, run: toggleSidebar, shortcut: "mod+b", keywords: ["collapse", "expand", "navigation"] },
      ...(onShowShortcuts
        ? [{ id: "shortcuts", label: "Keyboard shortcuts", group: "Actions" as const, icon: Keyboard, run: onShowShortcuts, shortcut: "?", keywords: ["help", "keys", "hotkeys"] }]
        : []),
      { id: "recent:clear", label: "Clear recent items", group: "Actions", icon: History, run: recent.clear, keywords: ["history", "recent"], searchOnly: true },
      ...SETTINGS_PAGES.map(
        (s): PaletteCommand => ({ id: `settings:${s.href}`, label: `Settings: ${s.label}`, group: "Settings", icon: s.icon, href: s.href, keywords: s.keywords, searchOnly: true }),
      ),
      { id: "theme:light", label: "Light theme", group: "Theme", icon: Sun, run: () => setTheme("light"), keywords: ["appearance", "mode"], searchOnly: true },
      { id: "theme:dark", label: "Dark theme", group: "Theme", icon: Moon, run: () => setTheme("dark"), keywords: ["appearance", "mode"], searchOnly: true },
      { id: "theme:system", label: "System theme", group: "Theme", icon: Monitor, run: () => setTheme("system"), keywords: ["appearance", "mode", "auto"], searchOnly: true },
    ],
    [inCampaign, onShowShortcuts, recent.clear, resolvedTheme, runExport, setTheme],
  )

  // Live search (debounced). Results are keyed by the query they answer, so stale ones never show.
  useEffect(() => {
    if (!debounced) return
    let cancelled = false
    searchAction(debounced, { limit: 5 }).then(
      (res) => {
        if (cancelled) return
        setFound(res.ok ? { q: debounced, results: res.data, error: null } : { q: debounced, results: [], error: res.error })
      },
      () => {
        if (!cancelled) setFound({ q: debounced, results: [], error: "Search is unavailable right now." })
      },
    )
    return () => {
      cancelled = true
    }
  }, [debounced])

  const current = q && found?.q === q ? found : null
  const searching = q.length > 0 && current === null
  const results = current?.results ?? []

  const visibleCommands = commands.filter((c) => (q ? matchesQuery([c.label, c.group, ...(c.keywords ?? [])], q) : !c.searchOnly))
  const commandGroups = (["Navigate", "Actions", "Settings", "Theme"] as const)
    .map((g) => ({ g, items: visibleCommands.filter((c) => c.group === g) }))
    .filter((x) => x.items.length > 0)
  const resultGroups = (["campaign", "org", "lead"] as const)
    .map((t) => ({ t, items: results.filter((r) => r.type === t) }))
    .filter((x) => x.items.length > 0)
  const recentItems = q ? [] : recent.items.slice(0, 5)

  // Controlled selection: jump to the first row whenever the list for a new query arrives.
  const order = [
    ...recentItems.map((r) => `recent:${r.type}:${r.id}`),
    ...resultGroups.flatMap(({ items }) => items.map((r) => `${r.type}:${r.id}`)),
    ...commandGroups.flatMap(({ items }) => items.map((c) => c.id)),
  ]
  const listKey = `${q}|${current?.q ?? ""}`
  const [selection, setSelection] = useState({ key: "", value: "" })
  const selected = selection.key === listKey && order.includes(selection.value) ? selection.value : (order[0] ?? "")

  function close() {
    onOpenChange(false)
    setQuery("")
  }
  function openResult(r: RecentItem) {
    recent.add(r)
    close()
    router.push(r.href)
  }
  function runCommand(c: PaletteCommand) {
    close()
    if (c.href) router.push(c.href)
    c.run?.()
  }

  return (
    <Dialog
      open={open}
      onOpenChange={(o) => {
        if (!o) close()
        else onOpenChange(true)
      }}
    >
      <DialogContent className="top-[16%] translate-y-0 gap-0 overflow-hidden p-0 sm:max-w-2xl" showCloseButton={false}>
        <DialogTitle className="sr-only">Command palette</DialogTitle>
        <DialogDescription className="sr-only">Search campaigns, organizations and leads, jump to a page, or run a command.</DialogDescription>
        <Command
          shouldFilter={false}
          loop
          value={selected}
          onValueChange={(v) => setSelection({ key: listKey, value: v })}
          className="**:data-[slot=command-input-wrapper]:h-12 [&_[cmdk-group-heading]]:px-2 [&_[cmdk-group-heading]]:pt-2 [&_[cmdk-group-heading]]:text-xs [&_[cmdk-group-heading]]:font-medium [&_[cmdk-group-heading]]:text-muted-foreground [&_[cmdk-item]]:min-h-10 [&_[cmdk-item]]:gap-3 [&_[cmdk-item]]:py-1.5"
        >
          <div className="relative">
            <CommandInput
              value={query}
              onValueChange={setQuery}
              placeholder="Search orgs, leads, campaigns… or type a command"
              className="h-12 pr-8 text-[15px]"
              aria-label="Search or run a command"
            />
            {searching && <LoaderCircle aria-hidden className="absolute top-1/2 right-3 size-4 -translate-y-1/2 text-muted-foreground motion-safe:animate-spin" />}
          </div>
          <CommandList className="max-h-[min(60vh,460px)] scroll-py-2 p-1">
            <span className="sr-only" aria-live="polite">
              {q && current ? (current.error ? current.error : `${results.length} ${results.length === 1 ? "result" : "results"}`) : ""}
            </span>
            {!searching && (
              <CommandEmpty className="flex flex-col items-center gap-1 py-10 text-center text-sm">
                <Search aria-hidden className="mb-1 size-5 text-muted-foreground" />
                {current?.error ? (
                  <>
                    <span className="font-medium">Search failed</span>
                    <span className="text-muted-foreground">{current.error}</span>
                  </>
                ) : (
                  <>
                    <span className="font-medium">No results for “{q}”</span>
                    <span className="text-muted-foreground">Search ignores script and accents: “uzice” finds “Ужице”.</span>
                  </>
                )}
              </CommandEmpty>
            )}

            {recentItems.length > 0 && (
              <CommandGroup heading="Recent">
                {recentItems.map((r) => (
                  <ResultItem key={`recent:${r.type}:${r.id}`} value={`recent:${r.type}:${r.id}`} result={r} recent onSelect={() => openResult(r)} />
                ))}
              </CommandGroup>
            )}

            {searching && results.length === 0 && (
              <div className="flex items-center gap-2 px-3 py-3 text-sm text-muted-foreground" role="status">
                <LoaderCircle aria-hidden className="size-4 motion-safe:animate-spin" />
                Searching…
              </div>
            )}

            {resultGroups.map(({ t, items }) => (
              <CommandGroup key={t} heading={RESULT_GROUP[t]}>
                {items.map((r) => (
                  <ResultItem key={`${r.type}:${r.id}`} value={`${r.type}:${r.id}`} result={r} onSelect={() => openResult(r)} />
                ))}
              </CommandGroup>
            ))}

            {(resultGroups.length > 0 || recentItems.length > 0) && commandGroups.length > 0 && <CommandSeparator className="my-1" />}

            {commandGroups.map(({ g, items }) => (
              <CommandGroup key={g} heading={g}>
                {items.map((c) => (
                  <CommandItem key={c.id} value={c.id} onSelect={() => runCommand(c)}>
                    <span className="flex size-7 shrink-0 items-center justify-center rounded-md border bg-background text-muted-foreground">
                      <c.icon aria-hidden className="size-4" />
                    </span>
                    <span className="truncate">{c.label}</span>
                    {c.shortcut && <KeyboardShortcut keys={c.shortcut} sequence={c.sequence} className="ml-auto" />}
                  </CommandItem>
                ))}
              </CommandGroup>
            ))}
          </CommandList>
          <div className="flex items-center gap-4 border-t bg-muted/30 px-3 py-2 text-xs text-muted-foreground">
            <span className="inline-flex items-center gap-1.5">
              <KeyboardShortcut keys="↑" />
              <KeyboardShortcut keys="↓" /> to move
            </span>
            <span className="inline-flex items-center gap-1.5">
              <KeyboardShortcut keys="enter" /> to open
            </span>
            <span className="hidden items-center gap-1.5 sm:inline-flex">
              <KeyboardShortcut keys="esc" /> to close
            </span>
            <span className="ml-auto inline-flex items-center gap-1.5">
              <KeyboardShortcut keys="?" /> shortcuts
            </span>
          </div>
        </Command>
      </DialogContent>
    </Dialog>
  )
}

function ResultItem({ result, value, onSelect, recent }: { result: RecentItem; value: string; onSelect: () => void; recent?: boolean }) {
  const Icon = recent ? Clock : RESULT_ICON[result.type]
  const meta = parseResult(result)
  return (
    <CommandItem value={value} onSelect={onSelect}>
      <span className="flex size-7 shrink-0 items-center justify-center rounded-md border bg-background text-muted-foreground">
        <Icon aria-hidden className="size-4" />
      </span>
      <span className="flex min-w-0 flex-1 flex-col">
        <span className="truncate" lang={resultLang(result)}>
          {result.title}
        </span>
        {(meta.text || recent) && (
          <span className={cn("truncate text-xs text-muted-foreground")}>
            {recent && <span className="capitalize">{result.type === "org" ? "Organization" : result.type}</span>}
            {recent && meta.text && " · "}
            {meta.text}
          </span>
        )}
      </span>
      <span className="ml-auto flex shrink-0 items-center gap-2">
        {meta.tier && <TierBadge tier={meta.tier} size="sm" tooltip={false} />}
        {meta.status && <StatusBadge kind="campaign" status={meta.status} size="sm" />}
        {result.country && <CountryBadge code={result.country} tooltip={false} />}
      </span>
    </CommandItem>
  )
}
