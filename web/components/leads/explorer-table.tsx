"use client"

import {
  flexRender,
  getCoreRowModel,
  useReactTable,
  type ColumnDef,
  type OnChangeFn,
  type Row,
  type RowSelectionState,
  type SortingState,
  type VisibilityState,
} from "@tanstack/react-table"
import { useEffect, useMemo, useState } from "react"

import { Checkbox } from "@/components/ui/checkbox"
import { cn } from "@/lib/utils"

/**
 * Explorer table used by /leads and /organizations (and embeddable elsewhere).
 *
 * Adds to the foundation DataTable: column visibility, density, row selection with shift-click
 * ranges, a keyboard cursor (j/k move · Enter opens · x selects · Esc clears), sticky leading
 * columns for horizontal scroll, and a pending state that keeps the previous rows on screen.
 *
 * Layout is `table-layout: fixed`: every column needs a `size` except `growColumnId`, which takes
 * the remaining width. Truncation inside cells therefore works without measuring.
 */

export type TableDensity = "comfortable" | "compact"

export interface ExplorerTableProps<T> {
  columns: ColumnDef<T, unknown>[]
  data: T[]
  /** Accessible name of the table. */
  label: string
  getRowId: (row: T) => string
  columnVisibility?: VisibilityState
  /** Controlled, server-side sorting (one column). */
  sorting?: SortingState
  onSortingChange?: OnChangeFn<SortingState>
  /** Enables the checkbox column. */
  rowSelection?: RowSelectionState
  onRowSelectionChange?: (next: RowSelectionState) => void
  /** Accessible name for a row's checkbox, e.g. the org name. */
  rowLabel?: (row: T) => string
  /** Keyboard cursor (highlighted row). */
  cursorId?: string | null
  onCursorChange?: (id: string | null) => void
  /** Row shown in a side sheet. */
  activeRowId?: string | null
  /** Click on a row (outside links/buttons) or Enter on the cursor row. */
  onOpenRow?: (row: T, opts: { newTab: boolean }) => void
  density?: TableDensity
  /** Data is being refetched: dims rows and marks the table busy (rows stay — no layout shift). */
  pending?: boolean
  empty?: React.ReactNode
  /** Leading columns that stay visible on horizontal scroll ("select" is added automatically). */
  stickyColumnIds?: string[]
  /** Column that absorbs the remaining width. */
  growColumnId?: string
  /** Global j/k/Enter/x/Esc shortcuts. */
  keyboard?: boolean
  maxHeight?: string
  className?: string
  id?: string
}

const INTERACTIVE = "a,button,input,textarea,select,label,[role=checkbox],[role=menuitem],[data-no-row-click]"

function isTyping(el: EventTarget | null): boolean {
  if (!(el instanceof HTMLElement)) return false
  return el.isContentEditable || ["INPUT", "TEXTAREA", "SELECT"].includes(el.tagName)
}

/** Another overlay (menu, popover, dialog) owns the keyboard — except the explorer's own sheet. */
function overlayOpen(): { blocking: boolean; sheet: boolean } {
  const sheet = document.querySelector("[data-explorer-keys][data-state=open]") !== null
  const blocking =
    document.querySelector(
      "[role=dialog][data-state=open]:not([data-explorer-keys]),[role=alertdialog][data-state=open],[role=menu][data-state=open],[role=listbox][data-state=open],[data-slot=popover-content][data-state=open]",
    ) !== null
  return { blocking, sheet }
}

export function ExplorerTable<T>({
  columns: columnsProp,
  data,
  label,
  getRowId,
  columnVisibility,
  sorting,
  onSortingChange,
  rowSelection,
  onRowSelectionChange,
  rowLabel,
  cursorId = null,
  onCursorChange,
  activeRowId,
  onOpenRow,
  density = "comfortable",
  pending = false,
  empty,
  stickyColumnIds = [],
  growColumnId,
  keyboard = false,
  maxHeight = "calc(100svh - 16rem)",
  className,
  id,
}: ExplorerTableProps<T>) {
  const selectable = Boolean(onRowSelectionChange)
  const [anchorId, setAnchorId] = useState<string | null>(null)

  const selection = useMemo(() => rowSelection ?? {}, [rowSelection])

  const columns = useMemo<ColumnDef<T, unknown>[]>(() => {
    if (!selectable) return columnsProp
    const select: ColumnDef<T, unknown> = {
      id: "select",
      size: 44,
      enableSorting: false,
      enableHiding: false,
      meta: { label: "Select rows", headerClassName: "pr-0", className: "pr-0" },
      header: ({ table }) => {
        const all = table.getRowModel().rows
        const n = all.filter((r) => selection[r.id]).length
        return (
          <Checkbox
            aria-label={n === all.length && n > 0 ? "Deselect all rows on this page" : "Select all rows on this page"}
            checked={n > 0 && n === all.length ? true : n > 0 ? "indeterminate" : false}
            disabled={all.length === 0}
            onCheckedChange={(v) => {
              const next = { ...selection }
              for (const r of all) {
                if (v === true) next[r.id] = true
                else delete next[r.id]
              }
              onRowSelectionChange?.(next)
            }}
          />
        )
      },
      cell: ({ row, table }) => (
        <Checkbox
          aria-label={`Select ${rowLabel ? rowLabel(row.original) : "row"}`}
          checked={Boolean(selection[row.id])}
          onClick={(e) => {
            e.preventDefault()
            e.stopPropagation()
            const value = !selection[row.id]
            const rows = table.getRowModel().rows
            const next = { ...selection }
            const from = anchorId ? rows.findIndex((r) => r.id === anchorId) : -1
            const to = rows.findIndex((r) => r.id === row.id)
            const range = e.shiftKey && from >= 0 ? rows.slice(Math.min(from, to), Math.max(from, to) + 1) : [row]
            for (const r of range) {
              if (value) next[r.id] = true
              else delete next[r.id]
            }
            setAnchorId(row.id)
            onRowSelectionChange?.(next)
          }}
        />
      ),
    }
    return [select, ...columnsProp]
  }, [columnsProp, selectable, selection, onRowSelectionChange, rowLabel, anchorId])

  // eslint-disable-next-line react-hooks/incompatible-library -- TanStack Table returns non-memoizable functions by design.
  const table = useReactTable({
    data,
    columns,
    getRowId: (r) => getRowId(r),
    state: {
      sorting: sorting ?? [],
      columnVisibility: columnVisibility ?? {},
      rowSelection: selection,
    },
    onSortingChange,
    manualSorting: true,
    manualPagination: true,
    enableMultiSort: false,
    enableSortingRemoval: false,
    enableRowSelection: selectable,
    getCoreRowModel: getCoreRowModel(),
  })

  const rows = table.getRowModel().rows
  const visible = table.getVisibleLeafColumns()
  const sticky = useMemo(() => (selectable ? ["select", ...stickyColumnIds] : stickyColumnIds), [selectable, stickyColumnIds])

  // Left offsets of sticky columns (exact because of table-layout: fixed).
  const stickyLeft = new Map<string, number>()
  {
    let left = 0
    for (const col of visible) {
      if (!sticky.includes(col.id)) break
      stickyLeft.set(col.id, left)
      left += col.getSize()
    }
  }
  const lastStickyId = [...stickyLeft.keys()].at(-1)
  const minWidth = visible.reduce((s, c) => s + c.getSize(), 0)
  const clickable = Boolean(onOpenRow)

  /* Keyboard ---------------------------------------------------------------------------------- */

  useEffect(() => {
    if (!keyboard || !onCursorChange) return
    function move(delta: number) {
      if (rows.length === 0) return
      const idx = rows.findIndex((r) => r.id === cursorId)
      const next = idx < 0 ? (delta > 0 ? 0 : rows.length - 1) : Math.min(rows.length - 1, Math.max(0, idx + delta))
      onCursorChange?.(rows[next].id)
    }
    function onKey(e: KeyboardEvent) {
      if (e.defaultPrevented || e.metaKey || e.ctrlKey || e.altKey || isTyping(e.target)) return
      const { blocking, sheet } = overlayOpen()
      if (blocking) return
      const key = e.key
      if (key === "j" || key === "k") {
        e.preventDefault()
        move(key === "j" ? 1 : -1)
        return
      }
      if (sheet) return
      const inTable = e.target instanceof HTMLElement && e.target.closest("[data-slot=explorer-table]") !== null
      if ((key === "ArrowDown" || key === "ArrowUp") && inTable) {
        e.preventDefault()
        move(key === "ArrowDown" ? 1 : -1)
      } else if (key === "Enter" && cursorId) {
        if (e.target instanceof HTMLElement && e.target.closest(INTERACTIVE)) return
        const row = rows.find((r) => r.id === cursorId)
        if (row && onOpenRow) {
          e.preventDefault()
          onOpenRow(row.original, { newTab: false })
        }
      } else if ((key === "x" || key === "X") && cursorId && selectable) {
        e.preventDefault()
        const next = { ...selection }
        if (next[cursorId]) delete next[cursorId]
        else next[cursorId] = true
        setAnchorId(cursorId)
        onRowSelectionChange?.(next)
      } else if (key === "Escape" && selectable && Object.keys(selection).length > 0) {
        onRowSelectionChange?.({})
      }
    }
    window.addEventListener("keydown", onKey)
    return () => window.removeEventListener("keydown", onKey)
  }, [keyboard, rows, cursorId, onCursorChange, onOpenRow, selectable, selection, onRowSelectionChange])

  // Keep the cursor row in view (and focused, unless a sheet holds focus).
  useEffect(() => {
    if (!cursorId) return
    const el = document.querySelector<HTMLElement>(`[data-slot=explorer-table] tr[data-row-id="${CSS.escape(cursorId)}"]`)
    if (!el) return
    el.scrollIntoView({ block: "nearest" })
    const { sheet, blocking } = overlayOpen()
    if (!sheet && !blocking && !isTyping(document.activeElement) && !el.contains(document.activeElement)) el.focus({ preventScroll: true })
  }, [cursorId])

  function handleRowClick(e: React.MouseEvent, row: Row<T>) {
    const target = e.target as HTMLElement
    if (target.closest(INTERACTIVE)) return
    if (window.getSelection()?.toString()) return
    onCursorChange?.(row.id)
    onOpenRow?.(row.original, { newTab: e.metaKey || e.ctrlKey })
  }

  const cellPad = density === "compact" ? "py-1.5 h-11" : "py-2.5 h-14"

  return (
    <div
      id={id}
      data-slot="explorer-table"
      role="region"
      aria-label={label}
      aria-busy={pending || undefined}
      tabIndex={-1}
      className={cn("relative overflow-auto rounded-xl border bg-card outline-none", className)}
      style={{ maxHeight }}
    >
      {pending && (
        <div aria-hidden className="pointer-events-none sticky top-0 left-0 z-30 -mb-0.5 h-0.5 w-full overflow-hidden">
          <div className="h-full w-full bg-primary/70 motion-safe:animate-pulse" />
        </div>
      )}
      <table className="w-full table-fixed border-separate border-spacing-0 text-sm" style={{ minWidth }}>
        <caption className="sr-only">{label}</caption>
        <colgroup>
          {visible.map((col) => (
            <col key={col.id} style={{ width: col.id === growColumnId ? undefined : col.getSize() }} />
          ))}
        </colgroup>
        <thead>
          {table.getHeaderGroups().map((hg) => (
            <tr key={hg.id}>
              {hg.headers.map((header) => {
                const meta = header.column.columnDef.meta
                const sorted = header.column.getIsSorted()
                const left = stickyLeft.get(header.column.id)
                return (
                  <th
                    key={header.id}
                    scope="col"
                    aria-sort={sorted === "asc" ? "ascending" : sorted === "desc" ? "descending" : undefined}
                    aria-label={meta?.label}
                    style={left !== undefined ? { left } : undefined}
                    className={cn(
                      "sticky top-0 z-10 h-10 border-b bg-muted px-3 text-left align-middle text-xs font-medium whitespace-nowrap text-muted-foreground",
                      "first:pl-4 last:pr-4",
                      left !== undefined && "z-20",
                      header.column.id === lastStickyId && "border-r",
                      meta?.align === "right" && "text-right",
                      meta?.align === "center" && "text-center",
                      meta?.headerClassName,
                    )}
                  >
                    {header.isPlaceholder ? null : flexRender(header.column.columnDef.header, header.getContext())}
                  </th>
                )
              })}
            </tr>
          ))}
        </thead>
        <tbody className={cn("transition-opacity", pending && "opacity-60")}>
          {rows.length === 0 ? (
            <tr>
              <td colSpan={visible.length} className="p-0">
                {empty ?? <div className="p-10 text-center text-sm text-muted-foreground">No results.</div>}
              </td>
            </tr>
          ) : (
            rows.map((row) => {
              const selected = Boolean(selection[row.id])
              const isCursor = row.id === cursorId
              const isActive = row.id === activeRowId
              return (
                <tr
                  key={row.id}
                  data-row-id={row.id}
                  data-state={selected ? "selected" : undefined}
                  data-cursor={isCursor || undefined}
                  data-active={isActive || undefined}
                  aria-current={isActive ? "true" : undefined}
                  tabIndex={-1}
                  onClick={clickable ? (e) => handleRowClick(e, row) : undefined}
                  className={cn(
                    "group/row bg-card outline-none",
                    "hover:bg-[color-mix(in_oklab,var(--muted)_55%,var(--card))]",
                    "data-[cursor=true]:bg-[color-mix(in_oklab,var(--muted)_75%,var(--card))]",
                    "data-[active=true]:bg-muted data-[state=selected]:bg-[color-mix(in_oklab,var(--primary)_8%,var(--card))]",
                    clickable && "cursor-pointer",
                  )}
                >
                  {row.getVisibleCells().map((cell, i) => {
                    const meta = cell.column.columnDef.meta
                    const left = stickyLeft.get(cell.column.id)
                    return (
                      <td
                        key={cell.id}
                        style={left !== undefined ? { left } : undefined}
                        className={cn(
                          "border-b px-3 align-middle first:pl-4 last:pr-4 group-last/row:border-b-0",
                          cellPad,
                          left !== undefined ? "sticky z-[5] bg-inherit" : i === 0 && "relative",
                          cell.column.id === lastStickyId && "border-r",
                          i === 0 &&
                            "before:pointer-events-none before:absolute before:inset-y-0 before:left-0 before:w-0.5 before:bg-transparent group-data-[cursor=true]/row:before:bg-primary",
                          meta?.align === "right" && "text-right tabular-nums",
                          meta?.align === "center" && "text-center",
                          meta?.className,
                        )}
                      >
                        {flexRender(cell.column.columnDef.cell, cell.getContext())}
                      </td>
                    )
                  })}
                </tr>
              )
            })
          )}
        </tbody>
      </table>
    </div>
  )
}
