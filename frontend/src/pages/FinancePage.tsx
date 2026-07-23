import { lazy, Suspense } from 'react'
import { useQuery, useQueryClient } from '@tanstack/react-query'

import { ApiError, apiRequest, isMockMode } from '@/api'
import { authQueryKey } from '@/auth/session'
import { AccessDenied } from '@/components/access-denied'
import { DataTable, type DataTableColumn } from '@/components/data-table'
import { WidgetCard } from '@/components/dashboard/widget-card'
import { CashflowChartFallback, CategoryBreakdown } from '@/components/finance'
import { ErrorState } from '@/components/error-state'
import { KpiCard } from '@/components/kpi-card'
import { StatusBadge } from '@/components/status-badge'
import { Card, CardContent } from '@/components/ui/card'
import { Skeleton } from '@/components/ui/skeleton'
import { formatMoney, formatNumber, formatPercent } from '@/lib/format'
import { phoneForRole } from '@/lib/status'
import { cn } from '@/lib/utils'
import { usePeriodParams } from '@/period/period-store'
import type {
  ClassProfitability,
  DebtItem,
  FinanceCashflowResponse,
  FinanceDebtsResponse,
  FinanceProfitabilityResponse,
  FinanceSummaryResponse,
  MeResponse,
  ReminderStatus,
  Stream,
} from '@/types/api'

const emptyMessage = 'Нет данных за выбранный период'
const highOverdueDays = 7

const CashflowChart = lazy(() =>
  import('@/components/finance/cashflow-chart').then((module) => ({
    default: module.CashflowChart,
  })),
)

const reminderStatuses: Record<
  ReminderStatus,
  { label: string; status: 'ok' | 'warning' }
> = {
  sent: { label: 'Отправлено', status: 'ok' },
  pending: { label: 'Ожидает', status: 'warning' },
}

const streamLabels: Record<Stream, string> = {
  kaz: 'Каз',
  rus: 'Рус',
}

function KpiSkeleton() {
  return (
    <Card className="min-w-0" aria-hidden="true">
      <CardContent className="space-y-3 p-4 sm:p-[18px]">
        <Skeleton className="h-4 w-24" />
        <Skeleton className="h-7 w-3/4" />
        <Skeleton className="h-4 w-full" />
      </CardContent>
    </Card>
  )
}

interface SummaryBlockProps {
  data?: FinanceSummaryResponse
  isLoading: boolean
  isError: boolean
  onRetry: () => void
}

function SummaryBlock({
  data,
  isLoading,
  isError,
  onRetry,
}: SummaryBlockProps) {
  if (isLoading) {
    return (
      <section className="space-y-4" aria-label="Загрузка финансовой сводки">
        <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4" role="status">
          {Array.from({ length: 4 }, (_, index) => (
            <KpiSkeleton key={index} />
          ))}
        </div>
        <WidgetCard
          title="Структура доходов и расходов"
          description="Фактические суммы по категориям за выбранный период"
          isLoading
          loadingFallback={<Skeleton className="h-32 w-full" />}
        >
          <div />
        </WidgetCard>
      </section>
    )
  }

  if (isError) {
    return (
      <Card aria-label="Финансовая сводка">
        <CardContent>
          <ErrorState
            message="Не удалось загрузить финансовую сводку"
            onRetry={onRetry}
          />
        </CardContent>
      </Card>
    )
  }

  if (!data) {
    return (
      <WidgetCard title="Финансовая сводка" isEmpty emptyMessage={emptyMessage}>
        <div />
      </WidgetCard>
    )
  }

  return (
    <section className="space-y-4" aria-label="Финансовая сводка">
      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <KpiCard
          title="Приход"
          value={formatMoney(data.income.fact)}
          description={`план ${formatMoney(data.income.plan)}`}
          tooltip="Фактические поступления в сравнении с планом за выбранный период."
        />
        <KpiCard
          title="Расход"
          value={formatMoney(data.expense.fact)}
          description={`план ${formatMoney(data.expense.plan)}`}
          tooltip="Фактические расходы в сравнении с планом за выбранный период."
        />
        <KpiCard
          title="Прибыль"
          value={formatMoney(data.profit)}
          description="приход минус расход"
          delta={data.profit < 0 ? 'Убыток' : undefined}
          deltaAccent="danger"
          tooltip="Финансовый результат за выбранный период."
        />
        <KpiCard
          title="Дебиторка"
          value={formatMoney(data.receivables.amount)}
          description={`${formatNumber(data.receivables.families)} семей · на сегодня`}
          tooltip="Текущая задолженность: не зависит от выбранного периода. Количество дней просрочки считается от сегодняшней даты в Asia/Almaty."
        />
      </div>

      <CategoryBreakdown
        income={data.by_category.income}
        expense={data.by_category.expense}
      />
    </section>
  )
}

function createDebtColumns(
  role: MeResponse['role'],
): readonly DataTableColumn<DebtItem>[] {
  return [
    {
      id: 'student',
      header: 'Ученик',
      sortValue: (row) => row.student,
      cell: (row) => <span className="font-semibold">{row.student}</span>,
    },
    {
      id: 'parent',
      header: 'Родитель · телефон',
      sortValue: (row) => row.parent,
      cell: (row) => (
        <span className="numeric whitespace-nowrap">
          {phoneForRole(row.parent, role, 'finance-debts')}
        </span>
      ),
    },
    {
      id: 'amount',
      header: 'Сумма',
      align: 'right',
      sortValue: (row) => row.amount,
      cell: (row) => (
        <span
          className={cn(
            row.days_overdue > highOverdueDays && 'text-danger font-semibold',
          )}
        >
          {formatMoney(row.amount)}
        </span>
      ),
    },
    {
      id: 'days',
      header: 'Дней просрочки',
      align: 'right',
      sortValue: (row) => row.days_overdue,
      cell: (row) => (
        <span
          className={cn(
            row.days_overdue > highOverdueDays && 'text-danger font-semibold',
          )}
        >
          {formatNumber(row.days_overdue)}
        </span>
      ),
    },
    {
      id: 'reminder',
      header: 'Напоминание',
      sortValue: (row) => row.reminder_status,
      cell: (row) => {
        const status = reminderStatuses[row.reminder_status]
        return <StatusBadge status={status.status}>{status.label}</StatusBadge>
      },
    },
  ]
}

const profitabilityColumns: readonly DataTableColumn<ClassProfitability>[] = [
  {
    id: 'class',
    header: 'Класс',
    sortValue: (row) => `${row.grade}-${row.stream}`,
    cell: (row) => (
      <span className="font-semibold">
        {formatNumber(row.grade)} «{streamLabels[row.stream]}»
      </span>
    ),
  },
  {
    id: 'revenue',
    header: 'Выручка',
    align: 'right',
    sortValue: (row) => row.revenue,
    cell: (row) => formatMoney(row.revenue),
  },
  {
    id: 'cost',
    header: 'Затраты',
    align: 'right',
    sortValue: (row) => row.allocated_cost,
    cell: (row) => formatMoney(row.allocated_cost),
  },
  {
    id: 'margin',
    header: 'Маржа',
    align: 'right',
    sortValue: (row) => row.margin,
    cell: (row) => (
      <span className={cn(row.margin < 0 && 'text-danger font-semibold')}>
        {formatMoney(row.margin)}
      </span>
    ),
  },
  {
    id: 'margin-pct',
    header: 'Маржа, %',
    align: 'right',
    sortValue: (row) => row.margin_pct,
    cell: (row) => (
      <span className={cn(row.margin_pct < 0 && 'text-danger font-semibold')}>
        {formatPercent(row.margin_pct)}
      </span>
    ),
  },
]

function isForbidden(error: unknown): boolean {
  return error instanceof ApiError && error.status === 403
}

export function FinancePage() {
  const period = usePeriodParams()
  const queryClient = useQueryClient()
  const user = queryClient.getQueryData<MeResponse>(authQueryKey)
  const role = user?.role ?? 'legal'
  const debtColumns = createDebtColumns(role)

  const summary = useQuery({
    queryKey: ['finance', 'summary', period.from, period.to],
    queryFn: () =>
      apiRequest<FinanceSummaryResponse>('/finance/summary', {
        params: period,
      }),
  })
  const cashflow = useQuery({
    queryKey: ['finance', 'cashflow', period.from, period.to],
    queryFn: () =>
      apiRequest<FinanceCashflowResponse>('/finance/cashflow', {
        params: period,
      }),
  })
  const debts = useQuery({
    queryKey: ['finance', 'debts', period.from, period.to],
    queryFn: () =>
      apiRequest<FinanceDebtsResponse>('/finance/debts', { params: period }),
  })
  const profitability = useQuery({
    queryKey: ['finance', 'profitability', period.from, period.to],
    queryFn: () =>
      apiRequest<FinanceProfitabilityResponse>('/finance/profitability', {
        params: period,
      }),
  })

  if (
    [summary, cashflow, debts, profitability].some(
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

      <SummaryBlock
        data={summary.data}
        isLoading={summary.isPending}
        isError={summary.isError}
        onRetry={() => void summary.refetch()}
      />

      <Suspense fallback={<CashflowChartFallback />}>
        <CashflowChart
          data={cashflow.data?.series}
          isLoading={cashflow.isPending}
          isError={cashflow.isError}
          onRetry={() => void cashflow.refetch()}
          emptyMessage={emptyMessage}
        />
      </Suspense>

      <WidgetCard
        title="Дебиторка по семьям"
        description="Текущая задолженность на сегодня — не зависит от выбранного периода"
      >
        <DataTable
          data={debts.data?.debts}
          columns={debtColumns}
          getRowId={(row, index) => `${row.student}-${row.parent}-${index}`}
          caption="Дебиторская задолженность по семьям"
          emptyMessage={emptyMessage}
          isLoading={debts.isPending}
          isError={debts.isError}
          onRetry={() => void debts.refetch()}
          initialSort={{ columnId: 'days', direction: 'desc' }}
          tableClassName="min-w-[47rem]"
        />
      </WidgetCard>

      <WidgetCard
        title="Рентабельность по классам"
        description="Выручка, распределённые затраты и маржа каждого класса"
      >
        <DataTable
          data={profitability.data?.classes}
          columns={profitabilityColumns}
          getRowId={(row) => `${row.grade}-${row.stream}`}
          caption="Рентабельность по классам"
          emptyMessage={emptyMessage}
          isLoading={profitability.isPending}
          isError={profitability.isError}
          onRetry={() => void profitability.refetch()}
          initialSort={{ columnId: 'margin-pct', direction: 'desc' }}
          tableClassName="min-w-[42rem]"
        />
      </WidgetCard>
    </div>
  )
}
