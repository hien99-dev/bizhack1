"use client"

import { Check, CirclePlus, X } from "lucide-react"
import { useState } from "react"

import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { Command, CommandEmpty, CommandGroup, CommandInput, CommandItem, CommandList, CommandSeparator } from "@/components/ui/command"
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover"
import { Separator } from "@/components/ui/separator"
import { cn } from "@/lib/utils"

export interface FacetOption<V extends string> {
  value: V
  label: string
  /** Rich label in the list (e.g. a tier badge); `label` is still used for search and the trigger. */
  render?: React.ReactNode
  /** Secondary text (e.g. local name), searchable. */
  hint?: string
  lang?: string
  keywords?: string[]
}

/**
 * Toolbar filter: dashed button → popover with a searchable checklist. Multi-select by default;
 * `single` turns it into a pick-one list (e.g. campaign).
 */
export function FacetFilter<V extends string>({
  title,
  options,
  selected,
  onChange,
  single = false,
  searchable,
  className,
}: {
  title: string
  options: FacetOption<V>[]
  selected: V[]
  onChange: (next: V[]) => void
  single?: boolean
  searchable?: boolean
  className?: string
}) {
  const [open, setOpen] = useState(false)
  const showSearch = searchable ?? options.length > 8
  const labels = options.filter((o) => selected.includes(o.value))

  function toggle(value: V) {
    if (single) {
      onChange(selected[0] === value ? [] : [value])
      setOpen(false)
      return
    }
    onChange(selected.includes(value) ? selected.filter((v) => v !== value) : [...selected, value])
  }

  return (
    <Popover open={open} onOpenChange={setOpen}>
      <PopoverTrigger asChild>
        <Button
          variant="outline"
          size="sm"
          className={cn("h-8 border-dashed", selected.length > 0 && "border-solid", className)}
          aria-label={selected.length ? `${title}: ${labels.map((l) => l.label).join(", ")}` : `Filter by ${title.toLowerCase()}`}
        >
          <CirclePlus aria-hidden className={cn(selected.length > 0 && "hidden")} />
          {title}
          {selected.length > 0 && (
            <>
              <Separator orientation="vertical" className="mx-0.5 data-[orientation=vertical]:h-4" />
              {selected.length > 2 || (single && labels[0] && labels[0].label.length > 22) ? (
                <Badge variant="secondary" className="max-w-40 truncate rounded-sm px-1 font-normal">
                  {single ? labels[0]?.label : `${selected.length} selected`}
                </Badge>
              ) : (
                labels.map((o) => (
                  <Badge key={o.value} variant="secondary" className="max-w-40 truncate rounded-sm px-1 font-normal" lang={o.lang}>
                    {o.label}
                  </Badge>
                ))
              )}
            </>
          )}
        </Button>
      </PopoverTrigger>
      <PopoverContent className="w-64 p-0" align="start">
        <Command>
          {showSearch && <CommandInput placeholder={`Search ${title.toLowerCase()}…`} />}
          <CommandList>
            <CommandEmpty>No matches.</CommandEmpty>
            <CommandGroup>
              {options.map((o) => {
                const isSelected = selected.includes(o.value)
                return (
                  <CommandItem
                    key={o.value}
                    value={`${o.label} ${o.hint ?? ""} ${(o.keywords ?? []).join(" ")} ${o.value}`}
                    onSelect={() => toggle(o.value)}
                  >
                    <span
                      aria-hidden
                      className={cn(
                        "flex size-4 shrink-0 items-center justify-center border",
                        single ? "rounded-full" : "rounded-[4px]",
                        isSelected ? "border-primary bg-primary text-primary-foreground" : "border-input [&_svg]:invisible",
                      )}
                    >
                      <Check className="size-3 text-current" />
                    </span>
                    <span className="flex min-w-0 flex-1 items-center gap-2">
                      {o.render ?? (
                        <span className="truncate" lang={o.lang}>
                          {o.label}
                        </span>
                      )}
                    </span>
                    {isSelected && <span className="sr-only">, selected</span>}
                    {o.hint && (
                      <span className="ml-auto max-w-24 truncate text-xs text-muted-foreground" lang={o.lang}>
                        {o.hint}
                      </span>
                    )}
                  </CommandItem>
                )
              })}
            </CommandGroup>
            {selected.length > 0 && (
              <>
                <CommandSeparator />
                <CommandGroup>
                  <CommandItem
                    value="__clear__"
                    onSelect={() => {
                      onChange([])
                      setOpen(false)
                    }}
                    className="justify-center text-center"
                  >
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

/** On/off chip for boolean filters (e.g. "Has LinkedIn"). */
export function ToggleFilter({
  pressed,
  onPressedChange,
  icon: Icon,
  children,
}: {
  pressed: boolean
  onPressedChange: (v: boolean) => void
  icon?: React.ComponentType<{ className?: string; "aria-hidden"?: boolean }>
  children: React.ReactNode
}) {
  return (
    <Button
      type="button"
      variant="outline"
      size="sm"
      aria-pressed={pressed}
      onClick={() => onPressedChange(!pressed)}
      className={cn("h-8 border-dashed", pressed && "border-solid border-brand/40 bg-brand-soft text-brand-soft-foreground hover:bg-brand-soft/80 hover:text-brand-soft-foreground dark:bg-brand-soft")}
    >
      {pressed ? <Check aria-hidden /> : Icon ? <Icon aria-hidden className="size-4" /> : null}
      {children}
    </Button>
  )
}

/** "Reset" button shown when any filter is active. */
export function ResetFiltersButton({ onClick }: { onClick: () => void }) {
  return (
    <Button type="button" variant="ghost" size="sm" className="h-8 px-2 text-muted-foreground" onClick={onClick}>
      Reset
      <X aria-hidden />
    </Button>
  )
}
