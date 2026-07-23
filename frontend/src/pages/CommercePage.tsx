import { useQuery, useQueryClient } from '@tanstack/react-query'

import { ApiError, apiRequest, isMockMode } from '@/api'
import { authQueryKey } from '@/auth/session'
import { AccessDenied } from '@/components/access-denied'
import {
  ChannelPerformance,
  LossReasons,
  ResponseTime,
  SalesClosed,
  SpendReconciliation,
} from '@/components/commerce'
import { DataTable, type DataTableColumn } from '@/components/data-table'
import { FunnelBlock } from '@/components/dashboard'
import { WidgetCard } from '@/components/dashboard/widget-card'
import {
  formatMoney,
  formatNullable,
  formatNumber,
  formatPercent,
} from '@/lib/format'
import { usePeriodParams } from '@/period/period-store'
import type {
  CommerceChannelsResponse,
  CommerceFunnelResponse,
  CommerceLossReasonsResponse,
  CommerceManagersResponse,
  CommerceResponseTimeResponse,
  ManagerPerformance,
  MeResponse,
} from '@/types/api'

const emptyMessage = 'Нет данных за выбранный период'

const managerColumns: readonly DataTableColumn<ManagerPerformance>[] = [
  {
    id: 'name',
    header: 'Менеджер',
    sortValue: (row) => row.name,
    cell: (row) => <span className="font-semibold">{row.name}</span>,
  },
  {
    id: 'deals',
    header: 'Сделки',
    align: 'right',
    sortValue: (row) => row.deals,
    cell: (row) => formatNumber(row.deals),
  },
  {
    id: 'won',
    header: 'Выиграно',
    align: 'right',
    sortValue: (row) => row.won,
    cell: (row) => formatNumber(row.won),
  },
  {
    id: 'lost',
    header: 'Проиграно',
    align: 'right',
    sortValue: (row) => row.lost,
    cell: (row) => formatNumber(row.lost),
  },
  {
    id: 'conversion',
    header: 'Конверсия',
    align: 'right',
    description: 'Доля сделок менеджера, завершённых успешно.',
    sortValue: (row) => row.conversion_pct,
    cell: (row) => formatPercent(row.conversion_pct),
  },
  {
    id: 'response',
    header: 'Ср. ответ',
    align: 'right',
    description: 'Среднее время до первого ответа менеджера новому лиду.',
    sortValue: (row) => row.avg_response_min,
    cell: (row) =>
      formatNullable(
        row.avg_response_min,
        (value) => `${formatNumber(value)} мин`,
      ),
  },
  {
    id: 'revenue',
    header: 'Выручка',
    align: 'right',
    description: 'Выручка школьных продаж из когорты созданных сделок.',
    sortValue: (row) => row.revenue,
    cell: (row) => formatMoney(row.revenue),
  },
]

function isForbidden(error: unknown): boolean {
  return error instanceof ApiError && error.status === 403
}

export function CommercePage() {
  const period = usePeriodParams()
  const queryClient = useQueryClient()
  const user = queryClient.getQueryData<MeResponse>(authQueryKey)
  const role = user?.role ?? 'commercial'
  const funnel = useQuery({
    queryKey: ['commerce', 'funnel', period.from, period.to],
    queryFn: () =>
      apiRequest<CommerceFunnelResponse>('/commerce/funnel', {
        params: period,
      }),
  })
  const channels = useQuery({
    queryKey: ['commerce', 'channels', period.from, period.to],
    queryFn: () =>
      apiRequest<CommerceChannelsResponse>('/commerce/channels', {
        params: period,
      }),
  })
  const lossReasons = useQuery({
    queryKey: ['commerce', 'loss-reasons', period.from, period.to],
    queryFn: () =>
      apiRequest<CommerceLossReasonsResponse>('/commerce/loss-reasons', {
        params: period,
      }),
  })
  const managers = useQuery({
    queryKey: ['commerce', 'managers', period.from, period.to],
    queryFn: () =>
      apiRequest<CommerceManagersResponse>('/commerce/managers', {
        params: period,
      }),
  })
  const responseTime = useQuery({
    queryKey: ['commerce', 'response-time', period.from, period.to],
    queryFn: () =>
      apiRequest<CommerceResponseTimeResponse>('/commerce/response-time', {
        params: period,
      }),
  })

  if (
    [funnel, channels, lossReasons, managers, responseTime].some(
      (query) => query.isError && isForbidden(query.error),
    )
  ) {
    return <AccessDenied serverRejected />
  }

  return (
    <div className="space-y-4">
      {isMockMode() && (
        <div
          className="border-border text-info inline-flex rounded-full border bg-slate-100 px-2.5 py-1 text-xs font-medium"
          role="status"
        >
          демо-данные
        </div>
      )}

      <FunnelBlock
        title="Воронка продаж"
        description="Путь лида по этапам и конверсия между ними"
        stages={funnel.data?.stages}
        isLoading={funnel.isFetching}
        isError={funnel.isError}
        onRetry={() => void funnel.refetch()}
        emptyMessage={emptyMessage}
        highlightBottleneck={false}
        showCurrentCount
        showTerminalStatus
        conversionLabel="Доля от первого этапа"
      />

      <ChannelPerformance
        data={channels.data}
        isLoading={channels.isFetching}
        isError={channels.isError}
        onRetry={() => void channels.refetch()}
        emptyMessage={emptyMessage}
      />

      <section
        className="grid gap-4 xl:grid-cols-[minmax(0,1.35fr)_minmax(20rem,0.65fr)]"
        aria-label="Продажи и сверка рекламного расхода"
      >
        <SalesClosed
          data={channels.data?.sales_closed}
          isLoading={channels.isFetching}
          isError={channels.isError}
          onRetry={() => void channels.refetch()}
          emptyMessage={emptyMessage}
        />
        <SpendReconciliation
          data={channels.data?.spend_invariant}
          fxNote={channels.data?.fx_note}
          isLoading={channels.isFetching}
          isError={channels.isError}
          onRetry={() => void channels.refetch()}
          emptyMessage={emptyMessage}
        />
      </section>

      <section
        className="grid gap-4 xl:grid-cols-[minmax(36rem,1.1fr)_minmax(24rem,0.9fr)]"
        aria-label="Отказы и скорость ответа"
      >
        <LossReasons
          reasons={lossReasons.data?.reasons}
          isLoading={lossReasons.isFetching}
          isError={lossReasons.isError}
          onRetry={() => void lossReasons.refetch()}
          emptyMessage={emptyMessage}
        />
        <ResponseTime
          data={responseTime.data}
          isLoading={responseTime.isFetching}
          isError={responseTime.isError}
          onRetry={() => void responseTime.refetch()}
          emptyMessage={emptyMessage}
          role={role}
        />
      </section>

      <WidgetCard
        title="Работа менеджеров"
        description="Результативность команды и скорость первого ответа"
      >
        <DataTable
          data={managers.data?.managers}
          columns={managerColumns}
          getRowId={(row) => row.name}
          caption="Показатели работы менеджеров"
          emptyMessage={emptyMessage}
          isLoading={managers.isFetching}
          isError={managers.isError}
          onRetry={() => void managers.refetch()}
          tableClassName="min-w-[52rem]"
        />
      </WidgetCard>
    </div>
  )
}
