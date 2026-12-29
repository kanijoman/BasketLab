/**
 * DataTable — TanStack Table v8 wrapper with:
 *   - Column sorting (click header)
 *   - Global search filter
 *   - Quartile cell coloring (pass quartiles prop)
 *   - Trend badge in cells (rendered via column meta)
 *   - Sticky first column (team/player name; teamColumn() of TeamCell for the team)
 *   - Density, the states of the system (Spinner while loading, EmptyState) and, on a phone, every row as a card (issue #184)
 *
 * Usage:
 *   <DataTable columns={columns} data={rows} quartiles={quartiles} />
 */
import { useRef, useMemo, useState } from 'react'
import {
  flexRender,
  getCoreRowModel,
  getSortedRowModel,
  getFilteredRowModel,
  useReactTable,
  type ColumnDef,
  type SortingState,
  type ColumnFiltersState,
  type Cell,
  type Row,
} from '@tanstack/react-table'
import { ArrowUpDown, ArrowUp, ArrowDown, Search } from 'lucide-react'
import { cn } from '@/lib/utils'
import ExportButton, { type ExportOptions } from '@/components/ui/ExportButton'
import { useMediaQuery } from '@/lib/useMediaQuery'
import DataTableCards from './DataTableCards'
import EmptyState from './EmptyState'
import NoData from './NoData'
import RowButton from './RowButton'
import Spinner from './Spinner'

const DENSITY = { compact: 'py-1', normal: 'py-1.5', comfortable: 'py-2.5' } as const
const PHONE = '(max-width: 639px)'
export interface QuartileMap {
  /** key = column id; value = [q1, q2, q3] thresholds for colour coding */
  [columnId: string]: [number, number, number] | undefined
}

interface Props<TData> {
  columns: ColumnDef<TData, unknown>[]
  data: TData[]
  /** Per-column quartile thresholds for cell coloring */
  quartiles?: QuartileMap
  /** Column IDs where lower is better (reversed quartile coloring) */
  reverseColumns?: string[]
  /** Show global search bar */
  searchable?: boolean
  searchPlaceholder?: string
  /** Loading state */
  loading?: boolean
  /** Export options */
  exportOptions?: Omit<ExportOptions, 'captureRef'>
  /** Optional row click handler */
  onRowClick?: (row: Row<TData>) => void
  /** Extra classes for the row of a datum (e.g. to dim it) */
  rowClassName?: (datum: TData) => string
  /** Width (px) of the columns that do not set their own ``size`` (default 80) */
  defaultColumnSize?: number
  /** Height of the rows (default `normal`) */
  density?: keyof typeof DENSITY
  /** What to say when no row is left (under «Sin resultados») */
  emptyMessage?: string
  /** Name of the table for the screen reader (it is a scrollable region) */
  ariaLabel?: string
  className?: string
}

function quartileCellClass(
  value: unknown,
  thresholds: [number, number, number] | [number, number, number, number, number] | undefined,
  reverse: boolean,
): string {
  if (!thresholds || typeof value !== 'number') return ''
  // Support both [q1,q2,q3] and [min,q1,q2,q3,max]
  const [q1, q2, q3] = thresholds.length === 5 ? thresholds.slice(1) : thresholds
  // [0, 0, 0] is how the helpers say «not enough values to split»: colouring every cell «best» against it would be wrong (issue #601)
  if (q1 === 0 && q2 === 0 && q3 === 0) return ''
  if (!reverse) {
    if (value >= q3) return 'table-cell-q1'
    if (value >= q2) return 'table-cell-q2'
    if (value >= q1) return 'table-cell-q3'
    return 'table-cell-q4'
  } else {
    if (value <= q1) return 'table-cell-q1'
    if (value <= q2) return 'table-cell-q2'
    if (value <= q3) return 'table-cell-q3'
    return 'table-cell-q4'
  }
}

function SkeletonRow({ cols }: { cols: number }) {
  return (
    <tr aria-hidden="true">
      {Array.from({ length: cols }).map((_, i) => (
        <td key={i} className="px-3 py-2.5">
          <div className="h-3.5 rounded animate-pulse bg-line/50" />
        </td>
      ))}
    </tr>
  )
}

export default function DataTable<TData>({
  columns,
  data,
  quartiles,
  reverseColumns = [],
  searchable = true,
  searchPlaceholder = 'Buscar…',
  loading = false,
  exportOptions,
  onRowClick,
  rowClassName,
  defaultColumnSize = 80,
  density = 'normal',
  emptyMessage = 'Ningún dato coincide con los filtros aplicados.',
  ariaLabel = 'Tabla de datos',
  className,
}: Props<TData>) {
  const phone = useMediaQuery(PHONE)
  const tableRef = useRef<HTMLTableElement>(null)
  const [sorting, setSorting] = useState<SortingState>([])
  const [columnFilters, setColumnFilters] = useState<ColumnFiltersState>([])
  const [globalFilter, setGlobalFilter] = useState('')

  const table = useReactTable({
    data,
    columns,
    state: { sorting, columnFilters, globalFilter },
    onSortingChange: setSorting,
    onColumnFiltersChange: setColumnFilters,
    onGlobalFilterChange: setGlobalFilter,
    getCoreRowModel: getCoreRowModel(),
    getSortedRowModel: getSortedRowModel(),
    getFilteredRowModel: getFilteredRowModel(),
    columnResizeMode: 'onChange',
    defaultColumn: { size: defaultColumnSize, minSize: 40 },
  })

  const cellClass = (cell: Cell<TData, unknown>) => {
    const q = quartiles?.[cell.column.id]
    return q ? quartileCellClass(cell.getValue(), q, reverseColumns.includes(cell.column.id)) : ''
  }
  const empty = !loading && table.getRowModel().rows.length === 0

  const csvData = useMemo(
    () => exportOptions?.csvData ?? (data as Record<string, unknown>[]),
    [exportOptions, data],
  )

  return (
    <div className={cn('flex flex-col gap-3', className)}>
      {/* Toolbar */}
      {(searchable || exportOptions) && (
        <div className="flex items-center gap-3 flex-wrap">
          {searchable && (
            <div className="relative flex-1 min-w-[180px] max-w-xs">
              <Search className="absolute left-2.5 top-1/2 -translate-y-1/2 w-3.5 h-3.5 text-ink-faint pointer-events-none" />
              <input
                value={globalFilter}
                onChange={e => setGlobalFilter(e.target.value)}
                placeholder={searchPlaceholder}
                className="input pl-8 text-xs py-1.5"
              />
            </div>
          )}
          {exportOptions && (
            <ExportButton
              {...exportOptions}
              csvData={csvData}
              captureRef={tableRef as React.RefObject<HTMLElement>}
              className="ml-auto"
            />
          )}
        </div>
      )}

      {loading && <Spinner size="sm" label="Cargando la tabla" className="self-start" />}

      {phone && !loading && !empty && <DataTableCards table={table} cellClass={cellClass} onRowClick={onRowClick} />}

      {/* Table wrapper */}
      {/* a region that scrolls sideways takes the focus, so the keyboard can scroll it (issue #197) */}
      {!(phone && !loading && !empty) && <div role="region" tabIndex={0} aria-label={ariaLabel} className="overflow-x-auto rounded-card border border-line">
        <table
          ref={tableRef}
          className="text-sm border-collapse"
          style={{ width: '100%', minWidth: table.getTotalSize(), tableLayout: 'fixed' }}
        >
          <thead>
            {table.getHeaderGroups().map(hg => (
              <tr key={hg.id}>
                {hg.headers.map((header, i) => {
                  // an empty cell above a leaf column (mixed grouped / plain columns): its label sits in the last row
                  if (header.isPlaceholder) {
                    return (
                      <th
                        key={header.id}
                        colSpan={header.colSpan}
                        style={{ width: header.getSize() }}
                        className={cn('bg-surface', i === 0 && 'sticky left-0 z-10')}
                      />
                    )
                  }
                  const isGroup = header.subHeaders.length > 0
                  const canSort = header.column.getCanSort()
                  const sorted = header.column.getIsSorted()
                  const label = flexRender(header.column.columnDef.header, header.getContext())
                  return (
                    <th
                      key={header.id}
                      colSpan={header.colSpan}
                      style={{ width: header.getSize() }}
                      // the header says how it is sorted (#777); the sorting itself is the button inside, which has focus and answers to Enter and Space
                      aria-sort={canSort ? (sorted === 'asc' ? 'ascending' : sorted === 'desc' ? 'descending' : 'none') : undefined}
                      className={cn(
                        'text-xs font-medium text-ink-muted',
                        canSort ? 'p-0' : 'px-2 py-2.5',
                        'bg-surface border-b border-line select-none',
                        isGroup ? 'text-center border-l border-line' : 'text-left',
                        i === 0 && 'sticky left-0 z-10 bg-surface',
                      )}
                    >
                      {canSort ? (
                        <button
                          type="button"
                          onClick={header.column.getToggleSortingHandler()}
                          className="flex w-full items-center gap-1 px-2 py-2.5 text-left font-medium hover:text-ink focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-focus"
                        >
                          {label}
                          <span className="text-ink-faint" aria-hidden="true">
                            {sorted === 'asc'  && <ArrowUp className="w-3 h-3" />}
                            {sorted === 'desc' && <ArrowDown className="w-3 h-3" />}
                            {!sorted           && <ArrowUpDown className="w-3 h-3 opacity-30" />}
                          </span>
                        </button>
                      ) : (
                        <span className={cn('flex items-center gap-1', isGroup && 'justify-center')}>{label}</span>
                      )}
                    </th>
                  )
                })}
              </tr>
            ))}
          </thead>
          <tbody>
            {loading
              ? Array.from({ length: 8 }).map((_, i) => (
                  <SkeletonRow key={i} cols={columns.length} />
                ))
              : table.getRowModel().rows.map(row => (
                  <tr
                    key={row.id}
                    onClick={() => onRowClick?.(row)}
                    className={`group border-b border-line/50 hover:bg-surface-raised transition-colors${onRowClick ? ' cursor-pointer' : ''}${rowClassName ? ` ${rowClassName(row.original)}` : ''}`}
                  >
                    {row.getVisibleCells().map((cell, i) => {
                      const qClass = cellClass(cell)
                      const content = flexRender(cell.column.columnDef.cell, cell.getContext())
                      return (
                        <td
                          key={cell.id}
                          style={{ width: cell.column.getSize(), maxWidth: cell.column.getSize(), overflow: 'hidden' }}
                          className={cn(
                            'px-2 tabular-nums', DENSITY[density],
                            qClass ? '' : 'text-ink',
                            i === 0 && 'sticky left-0 z-10 bg-surface font-medium text-ink',
                            qClass,
                          )}
                        >
                          {i === 0 && onRowClick ? <RowButton onPress={() => onRowClick(row)}>{content}</RowButton> : content}
                        </td>
                      )
                    })}
                  </tr>
                ))
            }
          </tbody>
        </table>

        {empty && <NoData><EmptyState title="Sin resultados" description={emptyMessage} /></NoData>}
      </div>}

      {/* Row count: with nothing to count (it loads, or could not be read, #1432) there is no «0 filas» */}
      {data.length > 0 && (
        <p className="text-xs text-ink-faint">
          {table.getRowModel().rows.length} filas
          {data.length !== table.getRowModel().rows.length && ` de ${data.length}`}
        </p>
      )}
    </div>
  )
}
