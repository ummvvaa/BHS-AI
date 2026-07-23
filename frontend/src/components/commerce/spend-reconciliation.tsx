import {
  WidgetCard,
  type WidgetStateProps,
} from '@/components/dashboard/widget-card'
import { StatusBadge } from '@/components/status-badge'
import { formatMoney, formatUsd } from '@/lib/format'
import { cn } from '@/lib/utils'
import type { CommerceSpendInvariant } from '@/types/api'

interface SpendReconciliationProps extends WidgetStateProps {
  data?: CommerceSpendInvariant | null
  fxNote?: string | null
}

export function SpendReconciliation({
  data,
  fxNote,
  isLoading,
  isError,
  onRetry,
  emptyMessage,
}: SpendReconciliationProps) {
  const isAllocated = Boolean(
    data &&
      Math.abs(data.unallocated_usd) < 0.01 &&
      Math.abs(data.unallocated_kzt) < 1,
  )

  return (
    <WidgetCard
      title="Сверка расхода"
      description="Технический индикатор разнесения рекламных кабинетов"
      isLoading={isLoading}
      isError={isError}
      isEmpty={!data}
      onRetry={onRetry}
      emptyMessage={emptyMessage}
      headerAside={
        data ? (
          <StatusBadge
            status={isAllocated ? 'ok' : 'warning'}
            className="shrink-0 px-2 py-0.5 text-[11px]"
          >
            {isAllocated ? 'Разнесено' : 'Есть остаток'}
          </StatusBadge>
        ) : null
      }
    >
      {data && (
        <dl className="divide-border divide-y text-[13px]">
          <div className="pb-3">
            <dt className="text-muted-foreground text-xs">
              Не разнесено по каналам
            </dt>
            <dd
              className={cn(
                'numeric mt-1 text-lg leading-5 font-semibold',
                isAllocated ? 'text-success' : 'text-warning',
              )}
            >
              {formatUsd(data.unallocated_usd)}
              <span className="ml-2 text-xs font-medium">
                · {formatMoney(data.unallocated_kzt)}
              </span>
            </dd>
            <p className="text-muted-foreground mt-1 text-xs leading-4">
              Рост означает, что правила разнесения отстали от кампаний
            </p>
          </div>

          <div className="grid grid-cols-2 gap-3 py-3">
            <div>
              <dt className="text-muted-foreground text-xs">Школьный расход</dt>
              <dd className="numeric mt-1 font-semibold">
                {formatUsd(data.total_usd)}
              </dd>
            </div>
            <div>
              <dt className="text-muted-foreground text-xs">
                Всего в кабинетах
              </dt>
              <dd className="numeric mt-1 font-semibold">
                {formatUsd(data.account_total_usd)}
              </dd>
            </div>
          </div>

          <div className="flex items-baseline justify-between gap-4 pt-3">
            <dt className="text-muted-foreground text-xs">Разница сверки</dt>
            <dd className="numeric font-semibold">
              {formatUsd(data.reconciliation_diff_usd)}
            </dd>
          </div>

          {fxNote && (
            <div className="text-muted-foreground mt-3 border-t pt-3 text-xs leading-4">
              {fxNote}
            </div>
          )}
        </dl>
      )}
    </WidgetCard>
  )
}
