"use client"

import { Check, ListFilter } from "lucide-react"

import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import {
  Command,
  CommandEmpty,
  CommandGroup,
  CommandInput,
  CommandItem,
  CommandList,
  CommandSeparator,
} from "@/components/ui/command"
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover"
import { Separator } from "@/components/ui/separator"
import { cn } from "@/lib/utils"

export interface FacetOption<V extends string> {
  value: V
  label: string
  /** Leading visual (icon or flag). */
  icon?: React.ReactNode
  /** Rows matching this option under the other active filters. */
  count?: number
  /** Extra search terms (e.g. local country name). */
  keywords?: string[]
}

/**
 * Multi-select filter in a popover (button + searchable checklist with counts). Selected values
 * show as chips on the trigger (up to two, then "N selected").
 */
export function FacetedFilter<V extends string>({
  title,
  options,
  selected,
  onChange,
  searchable = true,
}: {
  title: string
  options: FacetOption<V>[]
  selected: V[]
  onChange: (next: V[]) => void
  searchable?: boolean
}) {
  const set = new Set(selected)
  const toggle = (v: V) => {
    const next = new Set(set)
    if (next.has(v)) next.delete(v)
    else next.add(v)
    onChange(options.map((o) => o.value).filter((x) => next.has(x)))
  }
  const selectedOptions = options.filter((o) => set.has(o.value))
  return (
    <Popover>
      <PopoverTrigger asChild>
        <Button variant="outline" size="sm" className="h-8 border-dashed" aria-label={selected.length ? `${title}: ${selectedOptions.map((o) => o.label).join(", ")}` : `Filter by ${title.toLowerCase()}`}>
          <ListFilter aria-hidden />
          {title}
          {selected.length > 0 && (
            <>
              <Separator orientation="vertical" className="mx-0.5 data-[orientation=vertical]:h-4" />
              <Badge variant="secondary" className="rounded-sm px-1 font-normal lg:hidden">
                {selected.length}
              </Badge>
              <span className="hidden gap-1 lg:flex">
                {selected.length > 2 ? (
                  <Badge variant="secondary" className="rounded-sm px-1 font-normal">
                    {selected.length} selected
                  </Badge>
                ) : (
                  selectedOptions.map((o) => (
                    <Badge key={o.value} variant="secondary" className="rounded-sm px-1 font-normal">
                      {o.label}
                    </Badge>
                  ))
                )}
              </span>
            </>
          )}
        </Button>
      </PopoverTrigger>
      <PopoverContent className="w-60 p-0" align="start">
        <Command>
          {searchable && <CommandInput placeholder={title} aria-label={`Search ${title.toLowerCase()}`} />}
          <CommandList>
            <CommandEmpty>No matches.</CommandEmpty>
            <CommandGroup>
              {options.map((o) => {
                const isSelected = set.has(o.value)
                return (
                  <CommandItem
                    key={o.value}
                    value={`${o.label} ${o.value} ${(o.keywords ?? []).join(" ")}`}
                    onSelect={() => toggle(o.value)}
                    aria-checked={isSelected}
                  >
                    <span
                      aria-hidden
                      className={cn(
                        "flex size-4 shrink-0 items-center justify-center rounded-[4px] border",
                        isSelected ? "border-primary bg-primary text-primary-foreground" : "border-input [&_svg]:invisible",
                      )}
                    >
                      <Check className="size-3.5 text-current" />
                    </span>
                    {o.icon}
                    <span className="truncate">{o.label}</span>
                    {o.count !== undefined && (
                      <span className="ml-auto font-mono text-xs text-muted-foreground tabular-nums">{o.count}</span>
                    )}
                  </CommandItem>
                )
              })}
            </CommandGroup>
            {selected.length > 0 && (
              <>
                <CommandSeparator />
                <CommandGroup>
                  <CommandItem onSelect={() => onChange([])} className="justify-center text-center">
                    Clear filter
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
