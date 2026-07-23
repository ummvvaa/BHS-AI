import { useMemo, useState, type ReactNode } from 'react'
import { ArrowDown, ArrowUp, ArrowUpDown, CircleHelp } from 'lucide-react'

import { EmptyState } from '@/components/empty-state'
import { ErrorState } from '@/components/error-state'
import { Skeleton } from '@/components/ui/skeleton'
import {
  Tooltip,
  TooltipContent,
  TooltipProvider,
  TooltipTrigger,
} from '@/components/ui/tooltip'
import { cn } from '@/lib/utils'

type SortDirection = 'asc' | 'desc'
type SortValue = string | number | null | undefined

export interface DataTableColumn<Row> {
  id: string
  header: string
  cell: (row: Row) => ReactNode
  sortValue?: (row: Row) => SortValue
  align?: 'left' | 'right'
  description?: string
  className?: string
}

interface DataTableProps<Row> {
  data?: readonly Row[] | null
  columns: readonly DataTableColumn<Row>[]
  getRowId: (row: Row, index: number) => string
  caption: string
  emptyMessage?: string
  isLoading?: boolean
  isError?: boolean
  onRetry?: () => void
  initialSort?: { columnId: string; direction: SortDirection }
  tableClassName?: string
  getRowClassName?: (row: Row) => string | undefined
}

function compareValues(left: SortValue, right: SortValue): number {
  if (left == null && right == null) return 0
  if (left == null) return 1
  if (right == null) return -1

  if (typeof left === 'number' && typeof right === 'number') {
    return left - right
  }

  return String(left).localeCompare(String(right), 'ru', {
    numeric: true,
    sensitivity: 'base',
  })
}

export function DataTable<Row>({
  data,
  columns,
  getRowId,
  caption,
  emptyMessage = 'Нет данных за выбранный период',
  isLoading = false,
  isError = false,
  onRetry,
  initialSort,
  tableClassName,
  getRowClassName,
}: DataTableProps<Row>) {
  const [sort, setSort] = useState(initialSort ?? null)
  const sortedData = useMemo(() => {
    if (!data || !sort) return data ?? []

    const column = columns.find((item) => item.id === sort.columnId)
    if (!column?.sortValue) return data

    return data
      .map((row, index) => ({ row, index }))
      .sort((left, right) => {
        const comparison = compareValues(
          column.sortValue?.(left.row),
          column.sortValue?.(right.row),
        )
        const directed = sort.direction === 'asc' ? comparison : -comparison
        return directed || left.index - right.index
      })
      .map(({ row }) => row)
  }, [columns, data, sort])

  const changeSort = (columnId: string) => {
    setSort((current) => ({
      columnId,
      direction:
        current?.columnId === columnId && current.direction === 'asc'
          ? 'desc'
          : 'asc',
    }))
  }

  if (isLoading) {
    return (
      <div
        className="space-y-2"
        role="status"
        aria-label={`Загрузка: ${caption}`}
      >
        <Skeleton className="h-9 w-full" />
        {Array.from({ length: 4 }, (_, index) => (
          <Skeleton key={index} className="h-11 w-full" />
        ))}
      </div>
    )
  }

  if (isError) {
    return <ErrorState onRetry={onRetry ?? (() => window.location.reload())} />
  }

  if (!sortedData.length) return <EmptyState message={emptyMessage} />

  return (
    <TooltipProvider>
      <div className="min-w-0">
        <p className="text-muted-foreground mb-2 text-xs md:hidden">
          Таблицу можно прокручивать в сторону
        </p>
        <div className="border-border max-w-full overflow-x-auto rounded-lg border [contain:layout]">
          <table
            className={cn('w-full border-collapse text-[13px]', tableClassName)}
          >
            <caption className="sr-only">{caption}</caption>
            <thead className="bg-muted/80 text-muted-foreground">
              <tr>
                {columns.map((column) => {
                  const activeDirection =
                    sort?.columnId === column.id ? sort.direction : null
                  const ariaSort = activeDirection
                    ? activeDirection === 'asc'
                      ? 'ascending'
                      : 'descending'
                    : 'none'
                  const Icon = activeDirection
                    ? activeDirection === 'asc'
                      ? ArrowUp
                      : ArrowDown
                    : ArrowUpDown
                  const label = (
                    <span className="inline-flex items-center gap-1.5">
                      <span>{column.header}</span>
                      {column.description && (
                        <CircleHelp className="size-3.5" aria-hidden="true" />
                      )}
                    </span>
                  )
                  const control = column.sortValue ? (
                    <button
                      type="button"
                      className={cn(
                        'focus-visible:ring-brand-500/40 hover:text-foreground -mx-1 inline-flex min-h-8 items-center gap-1 rounded-md px-1 font-semibold whitespace-nowrap outline-none focus-visible:ring-2',
                        activeDirection && 'text-foreground',
                      )}
                      onClick={() => changeSort(column.id)}
                    >
                      {label}
                      <Icon
                        className={cn(
                          'size-3.5 shrink-0',
                          activeDirection
                            ? 'text-brand-600'
                            : 'text-muted-foreground/60',
                        )}
                        aria-hidden="true"
                      />
                      <span className="sr-only">
                        {activeDirection === 'asc'
                          ? 'Сортировать по убыванию'
                          : 'Сортировать по возрастанию'}
                      </span>
                    </button>
                  ) : (
                    <span className="font-semibold whitespace-nowrap">
                      {label}
                    </span>
                  )

                  return (
                    <th
                      key={column.id}
                      scope="col"
                      aria-sort={column.sortValue ? ariaSort : undefined}
                      className={cn(
                        'border-border h-10 border-b px-3 text-left align-middle',
                        column.align === 'right' && 'text-right',
                        column.className,
                      )}
                    >
                      {column.description ? (
                        <Tooltip>
                          <TooltipTrigger asChild>{control}</TooltipTrigger>
                          <TooltipContent>{column.description}</TooltipContent>
                        </Tooltip>
                      ) : (
                        control
                      )}
                    </th>
                  )
                })}
              </tr>
            </thead>
            <tbody>
              {sortedData.map((row, rowIndex) => (
                <tr
                  key={getRowId(row, rowIndex)}
                  className={cn(
                    'hover:bg-muted/45 border-border border-b transition-colors last:border-b-0',
                    getRowClassName?.(row),
                  )}
                >
                  {columns.map((column) => (
                    <td
                      key={column.id}
                      className={cn(
                        'h-12 px-3 py-2.5 align-middle',
                        column.align === 'right' &&
                          'numeric text-right whitespace-nowrap',
                        column.className,
                      )}
                    >
                      {column.cell(row)}
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </TooltipProvider>
  )
}
