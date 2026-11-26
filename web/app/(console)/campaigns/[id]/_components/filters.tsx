"use client"

import { Check, ListFilter, Search, X } from "lucide-react"
import { usePathname, useRouter, useSearchParams } from "next/navigation"
import { useEffect, useRef, useState, useTransition } from "react"

import { Button } from "@/components/ui/button"
import { Command, CommandEmpty, CommandGroup, CommandInput, CommandItem, CommandList, CommandSeparator } from "@/components/ui/command"
import { InputGroup, InputGroupAddon, InputGroupButton, InputGroupInput } from "@/components/ui/input-group"
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover"
import { formatNumber } from "@/lib/format"
import { cn } from "@/lib/utils"

/**
 * URL-backed filter state. Updates run in a transition so the current table stays on screen
 * (dimmed) while the server renders the next slice — no skeleton flash, no layout jump.
 */
export function useUrlParams() {
  const router = useRouter()
  const pathname = usePathname()
  const searchParams = useSearchParams()
  const [pending, startTransition] = useTransition()

  function setParams(patch: Record<string, string | null | undefined>, opts: { resetPage?: boolean } = { resetPage: true }) {
    const next = new URLSearchParams(searchParams.toString())
    for (const [k, v] of Object.entries(patch)) {
      if (v === null || v === undefined || v === "") next.delete(k)
      else next.set(k, v)
    }
    if (opts.resetPage) next.delete("page")
    const qs = next.toString()
    startTransition(() => router.replace(qs ? `${pathname}?${qs}` : pathname, { scroll: false }))
  }

  return { pending, setParams, searchParams }
}

export interface FacetOption {
  value: string
  label: string
  icon?: React.ComponentType<{ className?: string }>
  iconClassName?: string
  count?: number
}

/** Multi-select facet filter (popover + searchable list with counts). */
export function FacetFilter({
  label,
  options,
  groups,
  selected,
  onChange,
}: {
  label: string
  options: FacetOption[]
  /** Optional grouping by value. */
  groups?: { label: string; values: string[] }[]
  selected: string[]
  onChange: (values: string[]) => void
}) {
  const [open, setOpen] = useState(false)
  const set = new Set(selected)
  const byValue = new Map(options.map((o) => [o.value, o]))
  const toggle = (v: string) => {
    const next = new Set(set)
    if (next.has(v)) next.delete(v)
    else next.add(v)
    onChange(options.map((o) => o.value).filter((x) => next.has(x)))
  }
  const sections = groups ?? [{ label: "", values: options.map((o) => o.value) }]
  return (
    <Popover open={open} onOpenChange={setOpen}>
      <PopoverTrigger asChild>
        <Button variant="outline" size="sm" className={cn("border-dashed", selected.length > 0 && "border-solid")}>
          <ListFilter aria-hidden />
          {label}
          {selected.length > 0 && (
            <span className="ml-0.5 rounded-sm bg-secondary px-1.5 text-xs font-medium tabular-nums">
              {selected.length === 1 ? (byValue.get(selected[0])?.label ?? selected[0]) : `${selected.length} selected`}
            </span>
          )}
        </Button>
      </PopoverTrigger>
      <PopoverContent className="w-64 p-0" align="start">
        <Command>
          <CommandInput placeholder={`Filter ${label.toLowerCase()}…`} aria-label={`Search ${label.toLowerCase()} options`} />
          <CommandList className="max-h-80">
            <CommandEmpty>No matches.</CommandEmpty>
            {sections.map((g) => (
              <CommandGroup key={g.label || "all"} heading={g.label || undefined}>
                {g.values
                  .map((v) => byValue.get(v))
                  .filter((o): o is FacetOption => Boolean(o))
                  .map((o) => {
                    const checked = set.has(o.value)
                    const Icon = o.icon
                    return (
                      <CommandItem key={o.value} value={`${o.label} ${o.value}`} onSelect={() => toggle(o.value)} data-checked={checked || undefined}>
                        <span
                          aria-hidden
                          className={cn(
                            "flex size-4 items-center justify-center rounded-[4px] border",
                            checked ? "border-primary bg-primary text-primary-foreground" : "border-input",
                          )}
                        >
                          {checked && <Check className="size-3 text-primary-foreground" />}
                        </span>
                        {Icon && <Icon className={cn("size-4", o.iconClassName)} />}
                        <span className="flex-1">
                          {o.label}
                          {checked && <span className="sr-only"> (selected)</span>}
                        </span>
                        {o.count !== undefined && <span className="text-xs text-muted-foreground tabular-nums">{formatNumber(o.count)}</span>}
                      </CommandItem>
                    )
                  })}
              </CommandGroup>
            ))}
            {selected.length > 0 && (
              <>
                <CommandSeparator />
                <CommandGroup>
                  <CommandItem onSelect={() => onChange([])} className="justify-center text-center">
                    Clear {label.toLowerCase()} filter
                  </CommandItem>
                </CommandGroup>
              </>
            )}
          </CommandList>
        </Command>
      </PopoverContent>
    </Popover>
  )
}

/** Search box that commits to the URL after a short pause (and on Enter). Esc clears. */
export function SearchFilter({ value, onCommit, placeholder, label }: { value: string; onCommit: (q: string) => void; placeholder: string; label: string }) {
  const [draft, setDraft] = useState(value)
  const committed = useRef(value)
  useEffect(() => {
    if (draft === committed.current) return
    const t = setTimeout(() => {
      committed.current = draft
      onCommit(draft.trim())
    }, 350)
    return () => clearTimeout(t)
  }, [draft, onCommit])
  return (
    <InputGroup className="h-8 w-full sm:w-64">
      <InputGroupAddon>
        <Search aria-hidden />
      </InputGroupAddon>
      <InputGroupInput
        type="search"
        value={draft}
        onChange={(e) => setDraft(e.target.value)}
        onKeyDown={(e) => {
          if (e.key === "Enter") {
            committed.current = draft
            onCommit(draft.trim())
          } else if (e.key === "Escape" && draft) {
            e.stopPropagation()
            setDraft("")
          }
        }}
        placeholder={placeholder}
        aria-label={label}
        className="[&::-webkit-search-cancel-button]:hidden"
      />
      {draft && (
        <InputGroupAddon align="inline-end">
          <InputGroupButton size="icon-xs" aria-label="Clear search" onClick={() => setDraft("")}>
            <X aria-hidden />
          </InputGroupButton>
        </InputGroupAddon>
      )}
    </InputGroup>
  )
}
