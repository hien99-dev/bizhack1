"use client"

import {
  flexRender,
  getCoreRowModel,
  getSortedRowModel,
  useReactTable,
  type Column,
  type ColumnDef,
  type OnChangeFn,
  type RowData,
  type RowSelectionState,
  type SortingState,
} from "@tanstack/react-table"
import { ArrowDown, ArrowUp, ChevronLeft, ChevronRight, ChevronsUpDown } from "lucide-react"
import Link from "next/link"
import { useRouter } from "next/navigation"
import { useState } from "react"

import { Button } from "@/components/ui/button"
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select"
import { Skeleton } from "@/components/ui/skeleton"
import { TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table"
import { formatNumber } from "@/lib/format"
import { cn } from "@/lib/utils"

declare module "@tanstack/react-table" {
  // eslint-disable-next-line @typescript-eslint/no-unused-vars
  interface ColumnMeta<TData extends RowData, TValue> {
    /** Classes for body cells. */
    className?: string
    /** Classes for the header cell. */
    headerClassName?: string
    /** Right-align numbers and money. */
    align?: "left" | "right" | "center"
    /** Accessible label when the header is an icon or empty. */
    label?: string
  }
}

export interface DataTableProps<TData> {
  columns: ColumnDef<TData, unknown>[]
  data: TData[]
  /** Accessible name of the table. */
  label: string
  getRowId?: (row: TData, index: number) => string
  /** Show skeleton rows (header stays — no layout shift). */
  loading?: boolean
  skeletonRows?: number
  /** Rendered in place of rows when there is no data (use <EmptyState size="sm" bordered={false} />). */
  empty?: React.ReactNode
  /** Mouse convenience: clicking a row navigates here. Keep a real <Link> in the primary cell for keyboard users. */
  rowHref?: (row: TData) => string
  onRowClick?: (row: TData) => void
  /** Highlights a row (e.g. the one open in a side sheet). */
  activeRowId?: string
  /** Controlled sorting. With manualSorting the caller sorts (server-side). */
  sorting?: SortingState
  onSortingChange?: OnChangeFn<SortingState>
  manualSorting?: boolean
  rowSelection?: RowSelectionState
  onRowSelectionChange?: OnChangeFn<RowSelectionState>
  /** Max height of the scroll area; the header sticks inside it. Default fills most of the viewport. */
  maxHeight?: string
  className?: string
}

/**
 * Table with a sticky header, horizontal scroll inside its own container (never the page),
 * column widths from `size`, alignment via `meta.align`, skeleton + empty states, and sortable
 * headers via <DataTableColumnHeader/>.
 */
export function DataTable<TData>({
  columns,
  data,
  label,
  getRowId,
  loading = false,
  skeletonRows = 8,
  empty,
  rowHref,
  onRowClick,
  activeRowId,
  sorting: sortingProp,
  onSortingChange,
  manualSorting = false,
  rowSelection,
  onRowSelectionChange,
  maxHeight = "calc(100svh - 14rem)",
  className,
}: DataTableProps<TData>) {
  const router = useRouter()
  const [sortingState, setSortingState] = useState<SortingState>([])
  const sorting = sortingProp ?? sortingState
  // eslint-disable-next-line react-hooks/incompatible-library -- TanStack Table returns non-memoizable functions by design.
  const table = useReactTable({
    data,
    columns,
    getRowId,
    state: { sorting, ...(rowSelection ? { rowSelection } : {}) },
    onSortingChange: onSortingChange ?? setSortingState,
    onRowSelectionChange,
    enableRowSelection: Boolean(onRowSelectionChange),
    manualSorting,
    getCoreRowModel: getCoreRowModel(),
    getSortedRowModel: manualSorting ? undefined : getSortedRowModel(),
  })

  const rows = table.getRowModel().rows
  const colCount = table.getVisibleLeafColumns().length
  const clickable = Boolean(rowHref || onRowClick)

  function handleRowClick(e: React.MouseEvent, original: TData) {
    const target = e.target as HTMLElement
    if (target.closest("a,button,input,textarea,select,label,[role=checkbox],[role=menuitem],[data-no-row-click]")) return
    if (window.getSelection()?.toString()) return
    if (onRowClick) onRowClick(original)
    else if (rowHref) {
      const href = rowHref(original)
      if (e.metaKey || e.ctrlKey) window.open(href, "_blank", "noopener")
      else router.push(href)
    }
  }

  return (
    <div
      data-slot="data-table"
      className={cn("relative overflow-auto rounded-xl border bg-card", className)}
      style={{ maxHeight }}
      role="region"
      aria-label={label}
      tabIndex={0}
    >
      <table className="w-full caption-bottom border-separate border-spacing-0 text-sm">
        <caption className="sr-only">{label}</caption>
        <TableHeader className="[&_tr]:border-b-0">
          {table.getHeaderGroups().map((hg) => (
            <TableRow key={hg.id} className="hover:bg-transparent">
              {hg.headers.map((header) => {
                const meta = header.column.columnDef.meta
                const sorted = header.column.getIsSorted()
                return (
                  <TableHead
                    key={header.id}
                    scope="col"
                    aria-sort={sorted === "asc" ? "ascending" : sorted === "desc" ? "descending" : header.column.getCanSort() ? "none" : undefined}
                    aria-label={meta?.label}
                    style={{ width: header.column.columnDef.size !== undefined ? header.getSize() : undefined }}
                    className={cn(
                      "sticky top-0 z-10 h-10 border-b bg-muted/60 px-3 text-xs font-medium text-muted-foreground backdrop-blur supports-[backdrop-filter]:bg-muted/50",
                      "first:pl-4 last:pr-4",
                      meta?.align === "right" && "text-right",
                      meta?.align === "center" && "text-center",
                      meta?.headerClassName,
                    )}
                  >
                    {header.isPlaceholder ? null : flexRender(header.column.columnDef.header, header.getContext())}
                  </TableHead>
                )
              })}
            </TableRow>
          ))}
        </TableHeader>
        <TableBody aria-busy={loading || undefined}>
          {loading ? (
            Array.from({ length: skeletonRows }).map((_, r) => (
              <TableRow key={`sk-${r}`} className="hover:bg-transparent">
                {table.getVisibleLeafColumns().map((col, i) => (
                  <TableCell key={col.id} className="h-12 border-b px-3 first:pl-4 last:pr-4">
                    <Skeleton className={cn("h-4", i === 0 ? "w-40" : "w-16", col.columnDef.meta?.align === "right" && "ml-auto")} />
                  </TableCell>
                ))}
              </TableRow>
            ))
          ) : rows.length === 0 ? (
            <TableRow className="hover:bg-transparent">
              <TableCell colSpan={colCount} className="p-0">
                {empty ?? <div className="p-10 text-center text-sm text-muted-foreground">No results.</div>}
              </TableCell>
            </TableRow>
          ) : (
            rows.map((row) => (
              <TableRow
                key={row.id}
                data-state={row.getIsSelected() ? "selected" : activeRowId === row.id ? "selected" : undefined}
                onClick={clickable ? (e) => handleRowClick(e, row.original) : undefined}
                className={cn("group/row border-b-0", clickable && "cursor-pointer")}
              >
                {row.getVisibleCells().map((cell) => {
                  const meta = cell.column.columnDef.meta
                  return (
                    <TableCell
                      key={cell.id}
                      className={cn(
                        "h-12 border-b px-3 py-2 align-middle first:pl-4 last:pr-4 group-last/row:border-b-0",
                        meta?.align === "right" && "text-right tabular-nums",
                        meta?.align === "center" && "text-center",
                        meta?.className,
                      )}
                      style={{ maxWidth: cell.column.columnDef.maxSize !== undefined && cell.column.columnDef.maxSize < 1000 ? cell.column.columnDef.maxSize : undefined }}
                    >
                      {flexRender(cell.column.columnDef.cell, cell.getContext())}
                    </TableCell>
                  )
                })}
              </TableRow>
            ))
          )}
        </TableBody>
      </table>
    </div>
  )
}

/** Sortable header button with direction icon. Use as `header: ({ column }) => <DataTableColumnHeader column={column} title="Score" />`. */
export function DataTableColumnHeader<TData, TValue>({
  column,
  title,
  align = "left",
  className,
}: {
  column: Column<TData, TValue>
  title: string
  align?: "left" | "right"
  className?: string
}) {
  if (!column.getCanSort()) return <span className={cn(align === "right" && "block text-right", className)}>{title}</span>
  const sorted = column.getIsSorted()
  const Icon = sorted === "asc" ? ArrowUp : sorted === "desc" ? ArrowDown : ChevronsUpDown
  return (
    <button
      type="button"
      onClick={column.getToggleSortingHandler()}
      className={cn(
        "-mx-1.5 inline-flex h-7 items-center gap-1 rounded-md px-1.5 text-xs font-medium whitespace-nowrap outline-none hover:bg-accent hover:text-foreground focus-visible:ring-[3px] focus-visible:ring-ring/50",
        sorted && "text-foreground",
        align === "right" && "flex-row-reverse",
        className,
      )}
    >
      {title}
      <Icon aria-hidden className={cn("size-3.5", !sorted && "opacity-50")} />
      <span className="sr-only">{sorted === "asc" ? ", sorted ascending" : sorted === "desc" ? ", sorted descending" : ", sortable"}</span>
    </button>
  )
}

/**
 * Pagination footer: "1–50 of 148", page size, prev/next. Pass `hrefForPage` for URL-driven
 * (server) pagination, or `onPageChange` for client state.
 */
export function DataTablePagination({
  page,
  pageSize,
  total,
  onPageChange,
  hrefForPage,
  onPageSizeChange,
  pageSizeOptions = [25, 50, 100],
  className,
}: {
  page: number
  pageSize: number
  total: number
  onPageChange?: (page: number) => void
  hrefForPage?: (page: number) => string
  onPageSizeChange?: (size: number) => void
  pageSizeOptions?: number[]
  className?: string
}) {
  const pageCount = Math.max(1, Math.ceil(total / pageSize))
  const from = total === 0 ? 0 : (page - 1) * pageSize + 1
  const to = Math.min(total, page * pageSize)
  const nav = (target: number, label: string, Icon: typeof ChevronLeft, disabled: boolean) =>
    hrefForPage && !disabled ? (
      <Button variant="outline" size="icon-sm" asChild>
        <Link href={hrefForPage(target)} aria-label={label} scroll={false}>
          <Icon aria-hidden />
        </Link>
      </Button>
    ) : (
      <Button variant="outline" size="icon-sm" aria-label={label} disabled={disabled} onClick={() => onPageChange?.(target)}>
        <Icon aria-hidden />
      </Button>
    )
  return (
    <div className={cn("flex flex-wrap items-center justify-between gap-3 text-sm text-muted-foreground", className)}>
      <p aria-live="polite" className="tabular-nums">
        {total === 0 ? "No results" : `${formatNumber(from)}–${formatNumber(to)} of ${formatNumber(total)}`}
      </p>
      <div className="flex items-center gap-4">
        {onPageSizeChange && (
          <div className="flex items-center gap-2">
            <span id="page-size-label" className="text-xs">
              Rows per page
            </span>
            <Select value={String(pageSize)} onValueChange={(v) => onPageSizeChange(Number(v))}>
              <SelectTrigger size="sm" className="w-20" aria-labelledby="page-size-label">
                <SelectValue />
              </SelectTrigger>
              <SelectContent align="end">
                {pageSizeOptions.map((n) => (
                  <SelectItem key={n} value={String(n)}>
                    {n}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          </div>
        )}
        <div className="flex items-center gap-2">
          <span className="text-xs tabular-nums">
            Page {page} of {pageCount}
          </span>
          {nav(page - 1, "Previous page", ChevronLeft, page <= 1)}
          {nav(page + 1, "Next page", ChevronRight, page >= pageCount)}
        </div>
      </div>
    </div>
  )
}
