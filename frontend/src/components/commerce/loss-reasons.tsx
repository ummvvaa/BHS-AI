import {
  WidgetCard,
  type WidgetStateProps,
} from '@/components/dashboard/widget-card'
import { DataTable, type DataTableColumn } from '@/components/data-table'
import { Skeleton } from '@/components/ui/skeleton'
import { formatMoney, formatNumber, formatPercent } from '@/lib/format'
import type { LossReason } from '@/types/api'

interface LossReasonsProps extends WidgetStateProps {
  reasons?: readonly LossReason[] | null
}

function LossReasonsSkeleton() {
  return (
    <div className="space-y-4" aria-hidden="true">
      {Array.from({ length: 3 }, (_, index) => (
        <div key={index} className="space-y-2">
          <Skeleton className="h-4 w-2/3" />
          <Skeleton className="h-2 w-full" />
        </div>
      ))}
    </div>
  )
}

const lossReasonColumns: readonly DataTableColumn<LossReason>[] = [
  {
    id: 'reason',
    header: 'Причина',
    sortValue: (row) => row.reason,
    cell: (row) => <span className="font-semibold">{row.reason}</span>,
  },
  {
    id: 'count',
    header: 'Сделок',
    align: 'right',
    sortValue: (row) => row.count,
    cell: (row) => formatNumber(row.count),
  },
  {
    id: 'pct',
    header: 'Доля',
    align: 'right',
    sortValue: (row) => row.pct,
    cell: (row) => formatPercent(row.pct),
  },
  {
    id: 'revenue_lost',
    header: 'Упущено, ₸',
    align: 'right',
    description: 'Выручка школьных сделок, потерянная по этой причине.',
    sortValue: (row) => row.revenue_lost,
    cell: (row) => formatMoney(row.revenue_lost),
  },
]

export function LossReasons({
  reasons,
  isLoading,
  isError,
  onRetry,
  emptyMessage,
}: LossReasonsProps) {
  return (
    <WidgetCard
      title="Причины отказов"
      description="Почему лиды не дошли до договора"
      isLoading={isLoading}
      isError={isError}
      isEmpty={!reasons?.length}
      onRetry={onRetry}
      emptyMessage={emptyMessage}
      loadingFallback={<LossReasonsSkeleton />}
    >
      <DataTable
        data={reasons}
        columns={lossReasonColumns}
        getRowId={(row) => row.reason}
        caption="Причины отказов и упущенная выручка"
        tableClassName="min-w-[34rem]"
      />
    </WidgetCard>
  )
}
