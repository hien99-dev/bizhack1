"use client"

import { Columns3, Keyboard, Rows3, Rows4, Search, X } from "lucide-react"

import { KeyboardShortcut } from "@/components/app/keyboard-shortcut"
import type { TableDensity } from "@/components/leads/explorer-table"
import { Button } from "@/components/ui/button"
import {
  DropdownMenu,
  DropdownMenuCheckboxItem,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu"
import { InputGroup, InputGroupAddon, InputGroupButton, InputGroupInput } from "@/components/ui/input-group"
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover"
import { ToggleGroup, ToggleGroupItem } from "@/components/ui/toggle-group"
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip"
import { formatNumber } from "@/lib/format"
import { cn } from "@/lib/utils"

/** Shared toolbar controls for the explorer tables (leads, organizations). */

export function SearchBox({
  value,
  onChange,
  onSubmit,
  placeholder,
  label,
  className,
}: {
  value: string
  onChange: (v: string) => void
  /** Enter: apply immediately (skip the debounce). */
  onSubmit?: (v: string) => void
  placeholder: string
  label: string
  className?: string
}) {
  return (
    <InputGroup className={cn("h-8 w-full sm:w-72", className)}>
      <InputGroupAddon>
        <Search aria-hidden />
      </InputGroupAddon>
      <InputGroupInput
        type="search"
        value={value}
        onChange={(e) => onChange(e.target.value)}
        onKeyDown={(e) => {
          if (e.key === "Enter") onSubmit?.(value)
          if (e.key === "Escape" && value) {
            e.preventDefault()
            e.stopPropagation()
            onChange("")
            onSubmit?.("")
          }
        }}
        placeholder={placeholder}
        aria-label={label}
        className="h-8 [&::-webkit-search-cancel-button]:hidden"
        spellCheck={false}
        autoComplete="off"
      />
      {value && (
        <InputGroupAddon align="inline-end">
          <InputGroupButton
            size="icon-xs"
            aria-label="Clear search"
            onClick={() => {
              onChange("")
              onSubmit?.("")
            }}
          >
            <X aria-hidden />
          </InputGroupButton>
        </InputGroupAddon>
      )}
    </InputGroup>
  )
}

export interface ViewTab<K extends string> {
  key: K
  label: string
  description?: string
  count?: number
}

/** Saved views as a segmented control (aria-pressed buttons). */
export function ViewTabs<K extends string>({ views, active, onChange, label = "Saved views" }: { views: ViewTab<K>[]; active: K; onChange: (k: K) => void; label?: string }) {
  return (
    <div role="group" aria-label={label} className="inline-flex max-w-full items-center gap-0.5 overflow-x-auto rounded-lg bg-muted p-0.5">
      {views.map((v) => {
        const on = v.key === active
        return (
          <Tooltip key={v.key}>
            <TooltipTrigger asChild>
              <button
                type="button"
                aria-pressed={on}
                onClick={() => onChange(v.key)}
                className={cn(
                  "inline-flex h-7 items-center gap-1.5 rounded-md px-2.5 text-sm font-medium whitespace-nowrap text-muted-foreground outline-none transition-colors",
                  "hover:text-foreground focus-visible:ring-[3px] focus-visible:ring-ring/50",
                  on && "bg-background text-foreground shadow-xs dark:bg-input/40",
                )}
              >
                {v.label}
                {v.count !== undefined && (
                  <span className={cn("rounded-full px-1.5 text-xs leading-5 tabular-nums", on ? "bg-muted text-foreground" : "bg-background/60 dark:bg-background/30")}>
                    {formatNumber(v.count, { compact: v.count >= 10_000 })}
                  </span>
                )}
              </button>
            </TooltipTrigger>
            {v.description && <TooltipContent>{v.description}</TooltipContent>}
          </Tooltip>
        )
      })}
    </div>
  )
}

export function DensityToggle({ value, onChange }: { value: TableDensity; onChange: (v: TableDensity) => void }) {
  return (
    <ToggleGroup
      type="single"
      variant="outline"
      size="sm"
      value={value}
      onValueChange={(v) => v && onChange(v as TableDensity)}
      aria-label="Row density"
    >
      <Tooltip>
        <TooltipTrigger asChild>
          <ToggleGroupItem value="comfortable" aria-label="Comfortable rows" className="h-8 px-2">
            <Rows3 aria-hidden />
          </ToggleGroupItem>
        </TooltipTrigger>
        <TooltipContent>Comfortable rows</TooltipContent>
      </Tooltip>
      <Tooltip>
        <TooltipTrigger asChild>
          <ToggleGroupItem value="compact" aria-label="Compact rows" className="h-8 px-2">
            <Rows4 aria-hidden />
          </ToggleGroupItem>
        </TooltipTrigger>
        <TooltipContent>Compact rows</TooltipContent>
      </Tooltip>
    </ToggleGroup>
  )
}

export function ColumnsMenu<K extends string>({
  columns,
  visibility,
  onChange,
  onReset,
}: {
  columns: { id: K; label: string }[]
  visibility: Record<string, boolean>
  onChange: (id: K, visible: boolean) => void
  onReset: () => void
}) {
  return (
    <DropdownMenu>
      <Tooltip>
        <TooltipTrigger asChild>
          <DropdownMenuTrigger asChild>
            <Button variant="outline" size="sm" className="h-8">
              <Columns3 aria-hidden />
              <span className="hidden lg:inline">Columns</span>
              <span className="sr-only lg:hidden">Columns</span>
            </Button>
          </DropdownMenuTrigger>
        </TooltipTrigger>
        <TooltipContent>Show or hide columns</TooltipContent>
      </Tooltip>
      <DropdownMenuContent align="end" className="w-52">
        <DropdownMenuLabel className="text-xs text-muted-foreground">Visible columns</DropdownMenuLabel>
        {columns.map((c) => (
          <DropdownMenuCheckboxItem
            key={c.id}
            checked={visibility[c.id] !== false}
            onCheckedChange={(v) => onChange(c.id, v === true)}
            onSelect={(e) => e.preventDefault()}
          >
            {c.label}
          </DropdownMenuCheckboxItem>
        ))}
        <DropdownMenuSeparator />
        <DropdownMenuItem onSelect={onReset}>Reset to default</DropdownMenuItem>
      </DropdownMenuContent>
    </DropdownMenu>
  )
}

export function ShortcutsHint({ items }: { items: { keys: string | string[]; label: string }[] }) {
  return (
    <Popover>
      <Tooltip>
        <TooltipTrigger asChild>
          <PopoverTrigger asChild>
            <Button variant="ghost" size="icon-sm" aria-label="Keyboard shortcuts">
              <Keyboard aria-hidden />
            </Button>
          </PopoverTrigger>
        </TooltipTrigger>
        <TooltipContent>Keyboard shortcuts</TooltipContent>
      </Tooltip>
      <PopoverContent align="end" className="w-64 p-3">
        <p className="mb-2 text-xs font-medium text-muted-foreground">Keyboard shortcuts</p>
        <dl className="flex flex-col gap-1.5 text-sm">
          {items.map((i) => (
            <div key={i.label} className="flex items-center justify-between gap-3">
              <dt>{i.label}</dt>
              <dd>
                <KeyboardShortcut keys={i.keys} />
              </dd>
            </div>
          ))}
        </dl>
      </PopoverContent>
    </Popover>
  )
}
