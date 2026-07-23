import { useState, type KeyboardEvent } from 'react'

import { DataTable, type DataTableColumn } from '@/components/data-table'
import {
  WidgetCard,
  type WidgetStateProps,
} from '@/components/dashboard/widget-card'
import { StatusBadge } from '@/components/status-badge'
import { Button } from '@/components/ui/button'
import {
  formatMoney,
  formatNullable,
  formatNumber,
  formatPercent,
  formatRatio,
} from '@/lib/format'
import type {
  ChannelVerdict,
  CommerceChannel,
  CommerceChannelsResponse,
} from '@/types/api'

type ChannelView = 'cohort' | 'closed'

interface ChannelPerformanceProps extends WidgetStateProps {
  data?: CommerceChannelsResponse | null
}

const verdicts: Record<
  ChannelVerdict,
  { label: string; status: 'danger' | 'ok' | 'info' }
> = {
  expensive: { label: 'Дорогой', status: 'danger' },
  effective: { label: 'Эффективный', status: 'ok' },
  free: { label: 'Бесплатный', status: 'info' },
  no_data: { label: 'Нет данных', status: 'info' },
}

function nullableMoney(value: number | null): string {
  return formatNullable(value, formatMoney)
}

function nullableRoas(value: number | null): string {
  return formatNullable(value, (number) => `${formatRatio(number)}×`)
}

function ChannelName({
  channel,
  showLeadDetails = false,
}: {
  channel: CommerceChannel
  showLeadDetails?: boolean
}) {
  return (
    <div className="min-w-48">
      <p className="font-semibold">{channel.title}</p>
      <p className="text-muted-foreground mt-0.5 font-mono text-[11px]">
        {channel.code}
      </p>
      {showLeadDetails && (
        <details className="group mt-1.5 text-xs">
          <summary className="text-muted-foreground focus-visible:ring-ring inline-flex cursor-pointer list-none rounded-sm underline decoration-dotted underline-offset-3 outline-none focus-visible:ring-2 [&::-webkit-details-marker]:hidden">
            Структура лидов
          </summary>
          <dl className="text-muted-foreground mt-1.5 grid grid-cols-3 gap-x-3 gap-y-1 whitespace-nowrap">
            <div>
              <dt className="sr-only">Квалифицировано</dt>
              <dd>
                Квал.:{' '}
                <span className="text-foreground numeric font-medium">
                  {formatNumber(channel.qual)}
                </span>
              </dd>
            </div>
            <div>
              <dt className="sr-only">Дисквалифицировано</dt>
              <dd>
                Дисквал.:{' '}
                <span className="text-foreground numeric font-medium">
                  {formatNumber(channel.disqual)}
                </span>
              </dd>
            </div>
            <div>
              <dt className="sr-only">Купили другой продукт</dt>
              <dd>
                Другой продукт:{' '}
                <span className="text-foreground numeric font-medium">
                  {formatNumber(channel.other_product)}
                </span>
              </dd>
            </div>
          </dl>
        </details>
      )}
    </div>
  )
}

const cohortColumns: readonly DataTableColumn<CommerceChannel>[] = [
  {
    id: 'channel',
    header: 'Канал',
    sortValue: (row) => row.title,
    cell: (row) => <ChannelName channel={row} showLeadDetails />,
  },
  {
    id: 'leads',
    header: 'Лиды',
    align: 'right',
    sortValue: (row) => row.leads,
    cell: (row) => formatNumber(row.leads),
  },
  {
    id: 'contracts',
    header: 'Договоры',
    align: 'right',
    description: 'Школьные договоры из сделок, созданных в выбранном периоде.',
    sortValue: (row) => row.contracts,
    cell: (row) => formatNumber(row.contracts),
  },
  {
    id: 'conversion',
    header: 'Конверсия',
    align: 'right',
    description: 'Доля лидов когорты, которые дошли до школьного договора.',
    sortValue: (row) => row.conversion_pct,
    cell: (row) => formatPercent(row.conversion_pct),
  },
  {
    id: 'spend',
    header: 'Расход',
    align: 'right',
    sortValue: (row) => row.spend,
    cell: (row) => nullableMoney(row.spend),
  },
  {
    id: 'cac',
    header: 'CAC',
    align: 'right',
    description: 'Средняя стоимость одного школьного договора в когорте.',
    sortValue: (row) => row.cac,
    cell: (row) => nullableMoney(row.cac),
  },
  {
    id: 'roas',
    header: 'ROAS',
    align: 'right',
    description: 'Отдача выручки когорты на рекламный расход канала.',
    sortValue: (row) => row.roas,
    cell: (row) => nullableRoas(row.roas),
  },
  {
    id: 'verdict',
    header: 'Вердикт',
    sortValue: (row) => row.verdict,
    cell: (row) => {
      const verdict = verdicts[row.verdict]
      return (
        <StatusBadge status={verdict.status} className="whitespace-nowrap">
          {verdict.label}
        </StatusBadge>
      )
    },
  },
]

const closedColumns: readonly DataTableColumn<CommerceChannel>[] = [
  {
    id: 'channel',
    header: 'Канал',
    sortValue: (row) => row.title,
    cell: (row) => <ChannelName channel={row} />,
  },
  {
    id: 'deals_won_closed',
    header: 'Закрыто продаж',
    align: 'right',
    description:
      'Школьные сделки канала, выигранные по дате закрытия в выбранном периоде.',
    sortValue: (row) => row.deals_won_closed,
    cell: (row) => formatNumber(row.deals_won_closed),
  },
  {
    id: 'revenue_closed',
    header: 'Выручка закрытых',
    align: 'right',
    description:
      'Выручка школьных сделок, выигранных в периоде; это не выручка когорты трафика.',
    sortValue: (row) => row.revenue_closed,
    cell: (row) => formatMoney(row.revenue_closed),
  },
]

export function ChannelPerformance({
  data,
  isLoading,
  isError,
  onRetry,
  emptyMessage,
}: ChannelPerformanceProps) {
  const [view, setView] = useState<ChannelView>('cohort')
  const isCohort = view === 'cohort'

  const changeView = (nextView: ChannelView) => {
    setView(nextView)
    document
      .getElementById(
        nextView === 'cohort' ? 'channels-cohort-tab' : 'channels-closed-tab',
      )
      ?.focus()
  }

  const handleTabKeyDown = (event: KeyboardEvent<HTMLButtonElement>) => {
    if (event.key === 'ArrowLeft' || event.key === 'ArrowRight') {
      event.preventDefault()
      changeView(isCohort ? 'closed' : 'cohort')
    }

    if (event.key === 'Home') {
      event.preventDefault()
      changeView('cohort')
    }

    if (event.key === 'End') {
      event.preventDefault()
      changeView('closed')
    }
  }

  return (
    <WidgetCard
      title="Каналы привлечения"
      description="Эффективность источников без смешивания разных баз расчёта"
      isLoading={isLoading}
      isError={isError}
      isEmpty={!data?.channels.length}
      onRetry={onRetry}
      emptyMessage={emptyMessage}
    >
      <div
        className="border-border mb-3 inline-flex max-w-full gap-1 overflow-x-auto rounded-lg border bg-slate-50 p-1"
        role="tablist"
        aria-orientation="horizontal"
        aria-label="База расчёта каналов"
      >
        <Button
          type="button"
          size="sm"
          variant={isCohort ? 'default' : 'ghost'}
          role="tab"
          id="channels-cohort-tab"
          aria-selected={isCohort}
          aria-controls="channels-panel"
          tabIndex={isCohort ? 0 : -1}
          onClick={() => setView('cohort')}
          onKeyDown={handleTabKeyDown}
        >
          Когорта периода
        </Button>
        <Button
          type="button"
          size="sm"
          variant={isCohort ? 'ghost' : 'default'}
          role="tab"
          id="channels-closed-tab"
          aria-selected={!isCohort}
          aria-controls="channels-panel"
          tabIndex={isCohort ? -1 : 0}
          onClick={() => setView('closed')}
          onKeyDown={handleTabKeyDown}
        >
          Закрыто в периоде
        </Button>
      </div>

      <p className="text-muted-foreground mb-3 max-w-4xl text-xs leading-4">
        {isCohort
          ? 'Что принёс трафик месяца: сделки созданы в выбранном периоде, поэтому договоры и расход относятся к одной когорте.'
          : 'Сколько продали за месяц: сделки закрыты в выбранном периоде. Эти числа не обязаны совпадать с результатом когорты.'}
      </p>

      <div
        id="channels-panel"
        role="tabpanel"
        aria-labelledby={
          isCohort ? 'channels-cohort-tab' : 'channels-closed-tab'
        }
      >
        <DataTable
          data={data?.channels}
          columns={isCohort ? cohortColumns : closedColumns}
          getRowId={(row) => row.code}
          caption={
            isCohort
              ? 'Каналы привлечения — когорта периода'
              : 'Каналы привлечения — закрыто в периоде'
          }
          emptyMessage={emptyMessage}
          tableClassName={isCohort ? 'min-w-[68rem]' : 'min-w-[42rem]'}
        />
      </div>
    </WidgetCard>
  )
}
