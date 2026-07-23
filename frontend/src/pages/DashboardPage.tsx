import { lazy, Suspense } from 'react'
import { useQuery } from '@tanstack/react-query'
import { useNavigate, useOutletContext } from 'react-router'

import { ApiError, apiRequest, isMockMode } from '@/api'
import { AccessDenied } from '@/components/access-denied'
import {
  AlertList,
  ClassMatrix,
  FunnelBlock,
  OccupancyHero,
} from '@/components/dashboard'
import { RevenueChartFallback } from '@/components/dashboard/revenue-chart-fallback'
import { ErrorState } from '@/components/error-state'
import { KpiCard } from '@/components/kpi-card'
import { Card, CardContent } from '@/components/ui/card'
import { Skeleton } from '@/components/ui/skeleton'
import {
  formatDelta,
  formatMoney,
  formatNumber,
  formatPercent,
} from '@/lib/format'
import { cn } from '@/lib/utils'
import { usePeriodParams } from '@/period/period-store'
import type { AlertItem, DashboardResponse, User, UserRole } from '@/types/api'

const emptyMessage = 'Нет данных за выбранный период'
const RevenueChart = lazy(() =>
  import('@/components/dashboard/revenue-chart').then((module) => ({
    default: module.RevenueChart,
  })),
)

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

const dashboardAccess: Readonly<
  Record<
    UserRole,
    {
      kpis: readonly (keyof NonNullable<DashboardResponse['kpis']>)[]
      funnel: boolean
      revenue: boolean
      alertTypes: readonly AlertItem['type'][] | 'all'
    }
  >
> = {
  owner: {
    kpis: ['income', 'receivables', 'new_leads', 'conversion', 'ad_spend'],
    funnel: true,
    revenue: true,
    alertTypes: 'all',
  },
  commercial: {
    kpis: ['new_leads', 'conversion', 'ad_spend'],
    funnel: true,
    revenue: false,
    alertTypes: ['cold_lead'],
  },
  finance: {
    kpis: ['income', 'receivables'],
    funnel: false,
    revenue: true,
    alertTypes: ['overdue_payment'],
  },
  legal: {
    kpis: [],
    funnel: false,
    revenue: false,
    alertTypes: ['contract_signing', 'license'],
  },
}

function DashboardLoading({ role }: { role: UserRole }) {
  const access = dashboardAccess[role]
  const hasBottomRow =
    access.revenue ||
    access.alertTypes === 'all' ||
    access.alertTypes.length > 0

  return (
    <div className="space-y-4" aria-label="Загрузка дашборда">
      <div className="grid gap-4 xl:grid-cols-2">
        <OccupancyHero isLoading />
        <ClassMatrix isLoading />
      </div>
      {access.kpis.length > 0 && (
        <div
          className="grid gap-4"
          style={{
            gridTemplateColumns:
              'repeat(auto-fit, minmax(min(100%, 13rem), 1fr))',
          }}
          role="status"
        >
          {access.kpis.map((kpi) => (
            <KpiSkeleton key={kpi} />
          ))}
        </div>
      )}
      {access.funnel && <FunnelBlock isLoading />}
      {hasBottomRow && (
        <div
          className={cn(
            'grid gap-4',
            access.revenue &&
              'xl:grid-cols-[minmax(0,1.5fr)_minmax(20rem,1fr)]',
          )}
        >
          {access.revenue && <RevenueChartFallback />}
          <AlertList isLoading />
        </div>
      )}
    </div>
  )
}

export function DashboardPage() {
  const { user } = useOutletContext<{ user: User }>()
  const access = dashboardAccess[user.role]
  const period = usePeriodParams()
  const navigate = useNavigate()
  const dashboard = useQuery({
    queryKey: ['dashboard', user.role, period.from, period.to],
    queryFn: () =>
      apiRequest<DashboardResponse>('/dashboard', { params: period }),
  })

  if (dashboard.isPending) return <DashboardLoading role={user.role} />

  if (dashboard.isError) {
    if (dashboard.error instanceof ApiError && dashboard.error.status === 403) {
      return <AccessDenied serverRejected />
    }

    return (
      <Card className="mx-auto max-w-2xl">
        <CardContent>
          <ErrorState
            message="Не удалось загрузить дашборд"
            onRetry={() => void dashboard.refetch()}
          />
        </CardContent>
      </Card>
    )
  }

  const data = dashboard.data
  const kpis = data.kpis
  const hasKpis = Boolean(kpis && access.kpis.some((key) => kpis[key]))
  const hasRevenue = access.revenue && data.revenue_chart !== undefined
  const hasAlerts = data.alerts !== undefined
  const visibleAlerts =
    access.alertTypes === 'all'
      ? data.alerts
      : data.alerts?.filter((alert) => access.alertTypes.includes(alert.type))

  const handleAlertClick = (alert: AlertItem) => {
    if (alert.link) void navigate(alert.link)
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

      <section
        className="grid gap-4 xl:grid-cols-2"
        aria-label="Заполненность школы"
      >
        <OccupancyHero data={data.occupancy} emptyMessage={emptyMessage} />
        <ClassMatrix
          items={data.occupancy.matrix}
          emptyMessage={emptyMessage}
        />
      </section>

      {hasKpis && (
        <section
          className="grid gap-4"
          style={{
            gridTemplateColumns:
              'repeat(auto-fit, minmax(min(100%, 13rem), 1fr))',
          }}
          aria-label="Ключевые показатели"
        >
          {access.kpis.includes('income') && kpis?.income && (
            <KpiCard
              title="Приход"
              value={formatMoney(kpis.income.fact)}
              description={`план ${formatMoney(kpis.income.plan)}`}
              tooltip="Фактические поступления за выбранный период в сравнении с планом."
            />
          )}
          {access.kpis.includes('receivables') && kpis?.receivables && (
            <KpiCard
              title="Дебиторка"
              value={formatMoney(kpis.receivables.amount)}
              description={`${formatNumber(kpis.receivables.families)} семей · на сегодня`}
              tooltip="Текущая задолженность: не зависит от выбранного периода. Количество дней просрочки считается от сегодняшней даты в Asia/Almaty."
            />
          )}
          {access.kpis.includes('new_leads') && kpis?.new_leads && (
            <KpiCard
              title="Новые лиды"
              value={formatNumber(kpis.new_leads.count)}
              delta={formatDelta(kpis.new_leads.delta_pct)}
              description="к прошлому периоду"
              deltaAccent={
                kpis.new_leads.delta_pct > 0
                  ? 'success'
                  : kpis.new_leads.delta_pct < 0
                    ? 'danger'
                    : 'info'
              }
              tooltip="Новые обращения и изменение относительно предыдущего периода такой же длины."
            />
          )}
          {access.kpis.includes('conversion') && kpis?.conversion && (
            <KpiCard
              title="Конверсия"
              value={formatPercent(kpis.conversion.lead_to_contract_pct)}
              description="лид → договор"
              tooltip="Доля новых лидов, которые дошли до заключения договора."
            />
          )}
          {access.kpis.includes('ad_spend') && kpis?.ad_spend && (
            <KpiCard
              title="Реклама"
              value={formatMoney(kpis.ad_spend.amount)}
              description={`CAC ${formatMoney(kpis.ad_spend.cac)}`}
              tooltip="Расходы на рекламу. CAC — средняя стоимость привлечения одного клиента."
            />
          )}
        </section>
      )}

      {access.funnel && data.funnel !== undefined && (
        <FunnelBlock stages={data.funnel} emptyMessage={emptyMessage} />
      )}

      {(hasRevenue || hasAlerts) && (
        <section
          className={cn(
            'grid gap-4',
            hasRevenue &&
              hasAlerts &&
              'xl:grid-cols-[minmax(0,1.5fr)_minmax(20rem,1fr)]',
          )}
          aria-label="Финансовый график и уведомления"
        >
          {hasRevenue && (
            <Suspense fallback={<RevenueChartFallback />}>
              <RevenueChart
                data={data.revenue_chart}
                emptyMessage={emptyMessage}
              />
            </Suspense>
          )}
          {hasAlerts && (
            <AlertList alerts={visibleAlerts} onAlertClick={handleAlertClick} />
          )}
        </section>
      )}
    </div>
  )
}
