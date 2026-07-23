import { useQuery } from '@tanstack/react-query'
import { Clock3 } from 'lucide-react'

import { ApiError, apiRequest, isMockMode } from '@/api'
import { AccessDenied } from '@/components/access-denied'
import { DataTable, type DataTableColumn } from '@/components/data-table'
import { WidgetCard } from '@/components/dashboard/widget-card'
import { ProgressBar } from '@/components/progress-bar'
import { StatusBadge } from '@/components/status-badge'
import { formatDate, formatDateTime, formatNumber } from '@/lib/format'
import { usePeriodParams } from '@/period/period-store'
import type {
  ContractStatus,
  LegalAuditLogResponse,
  LegalAuditRecord,
  LegalConsentSummary,
  LegalConsentsResponse,
  LegalContract,
  LegalContractsResponse,
  LegalIncident,
  LegalIncidentsResponse,
  LegalLicense,
  LegalLicensesResponse,
  LicenseStatus,
  ProvisionalIncidentStatus,
} from '@/types/api'

const emptyMessage = 'Нет данных за выбранный период'

const contractStatuses: Record<
  ContractStatus,
  { label: string; status: 'info' | 'warning' | 'ok' | 'danger' }
> = {
  draft: { label: 'Черновик', status: 'info' },
  signing: { label: 'На подписи', status: 'warning' },
  signed: { label: 'Подписан', status: 'ok' },
  terminated: { label: 'Расторгнут', status: 'danger' },
}

const licenseStatuses: Record<
  LicenseStatus,
  { label: string; status: 'warning' | 'ok' }
> = {
  expiring: { label: 'Истекает', status: 'warning' },
  ok: { label: 'Действует', status: 'ok' },
}

const contractColumns: readonly DataTableColumn<LegalContract>[] = [
  {
    id: 'student',
    header: 'Ученик',
    sortValue: (row) => row.student,
    cell: (row) => <span className="font-semibold">{row.student}</span>,
  },
  {
    id: 'status',
    header: 'Статус',
    sortValue: (row) => row.status,
    cell: (row) => {
      const status = contractStatuses[row.status]
      return <StatusBadge status={status.status}>{status.label}</StatusBadge>
    },
  },
  {
    id: 'valid-until',
    header: 'Срок',
    sortValue: (row) => row.valid_until,
    cell: (row) => (
      <span className="numeric">{formatDate(row.valid_until)}</span>
    ),
  },
  {
    id: 'auto-renew',
    header: 'Автопродление',
    sortValue: (row) => Number(row.auto_renew),
    cell: (row) => (row.auto_renew ? 'Да' : 'Нет'),
  },
]

const licenseColumns: readonly DataTableColumn<LegalLicense>[] = [
  {
    id: 'title',
    header: 'Лицензия',
    sortValue: (row) => row.title,
    cell: (row) => <span className="font-semibold">{row.title}</span>,
  },
  {
    id: 'valid-until',
    header: 'Срок',
    sortValue: (row) => row.valid_until,
    cell: (row) => (
      <span className="numeric">{formatDate(row.valid_until)}</span>
    ),
  },
  {
    id: 'days-left',
    header: 'Дней осталось',
    align: 'right',
    sortValue: (row) => row.days_left,
    cell: (row) => <span>{formatNumber(row.days_left)}</span>,
  },
  {
    id: 'status',
    header: 'Статус',
    sortValue: (row) => row.status,
    cell: (row) => {
      const status = licenseStatuses[row.status]
      return <StatusBadge status={status.status}>{status.label}</StatusBadge>
    },
  },
]

const incidentStatuses: Record<
  ProvisionalIncidentStatus,
  { label: string; status: 'danger' | 'warning' | 'ok' }
> = {
  open: { label: 'Открыт', status: 'danger' },
  in_progress: { label: 'В работе', status: 'warning' },
  resolved: { label: 'Закрыт', status: 'ok' },
}

const auditLogColumns: readonly DataTableColumn<LegalAuditRecord>[] = [
  {
    id: 'occurred-at',
    header: 'Когда',
    sortValue: (row) => row.occurred_at,
    cell: (row) => (
      <time className="numeric whitespace-nowrap" dateTime={row.occurred_at}>
        {formatDateTime(row.occurred_at)}
      </time>
    ),
  },
  {
    id: 'actor',
    header: 'Кто',
    sortValue: (row) => row.actor,
    cell: (row) => <span className="font-semibold">{row.actor}</span>,
  },
  {
    id: 'action',
    header: 'Действие',
    sortValue: (row) => row.action,
    cell: (row) => row.action,
  },
  {
    id: 'object',
    header: 'Объект',
    sortValue: (row) => row.object,
    cell: (row) => <span className="whitespace-nowrap">{row.object}</span>,
  },
]

const incidentColumns: readonly DataTableColumn<LegalIncident>[] = [
  {
    id: 'occurred-at',
    header: 'Дата',
    sortValue: (row) => row.occurred_at,
    cell: (row) => (
      <time className="numeric whitespace-nowrap" dateTime={row.occurred_at}>
        {formatDateTime(row.occurred_at)}
      </time>
    ),
  },
  {
    id: 'type',
    header: 'Тип',
    sortValue: (row) => row.type,
    cell: (row) => <span className="font-semibold">{row.type}</span>,
  },
  {
    id: 'description',
    header: 'Описание',
    sortValue: (row) => row.description,
    cell: (row) => <span className="block min-w-64">{row.description}</span>,
  },
  {
    id: 'responsible',
    header: 'Ответственный',
    sortValue: (row) => row.responsible,
    cell: (row) => row.responsible,
  },
  {
    id: 'status',
    header: 'Статус',
    sortValue: (row) => row.status,
    cell: (row) => {
      const status = incidentStatuses[row.status]
      return <StatusBadge status={status.status}>{status.label}</StatusBadge>
    },
  },
]

function isForbidden(error: unknown): boolean {
  return error instanceof ApiError && error.status === 403
}

function ProvisionalNotice() {
  return (
    <div
      className="border-border text-info flex items-center gap-2 rounded-lg border bg-slate-100 px-3 py-2.5 text-xs leading-4"
      role="status"
    >
      <Clock3 className="size-4 shrink-0" aria-hidden="true" />
      <span>Ожидает бэкенд · форма данных предварительная</span>
    </div>
  )
}

function ConsentsBlock({
  data,
  isLoading,
  isError,
  onRetry,
}: {
  data?: LegalConsentSummary
  isLoading: boolean
  isError: boolean
  onRetry: () => void
}) {
  return (
    <WidgetCard
      title="Согласия"
      description="Доля действующих согласий по обязательным категориям"
      isLoading={isLoading}
      isError={isError}
      isEmpty={!data}
      onRetry={onRetry}
      emptyMessage={emptyMessage}
      contentClassName="space-y-5"
    >
      <ProgressBar
        value={data?.pdn_pct ?? 0}
        max={100}
        label="Обработка персональных данных"
        valueLabel="Получено"
        remainderLabel="Не получено"
        tone={(data?.pdn_pct ?? 0) >= 90 ? 'success' : 'warning'}
      />
      <ProgressBar
        value={data?.photo_video_pct ?? 0}
        max={100}
        label="Фото и видео"
        valueLabel="Получено"
        remainderLabel="Не получено"
        tone={(data?.photo_video_pct ?? 0) >= 90 ? 'success' : 'warning'}
      />
    </WidgetCard>
  )
}

export function LegalPage() {
  const period = usePeriodParams()
  const contracts = useQuery({
    queryKey: ['legal', 'contracts'],
    queryFn: () => apiRequest<LegalContractsResponse>('/legal/contracts'),
  })
  const licenses = useQuery({
    queryKey: ['legal', 'licenses'],
    queryFn: () => apiRequest<LegalLicensesResponse>('/legal/licenses'),
  })
  const consents = useQuery({
    queryKey: ['legal', 'consents'],
    queryFn: () => apiRequest<LegalConsentsResponse>('/legal/consents'),
  })
  const auditLog = useQuery({
    queryKey: ['legal', 'audit-log', period.from, period.to],
    queryFn: () =>
      apiRequest<LegalAuditLogResponse>('/legal/audit-log', { params: period }),
  })
  const incidents = useQuery({
    queryKey: ['legal', 'incidents'],
    queryFn: () => apiRequest<LegalIncidentsResponse>('/legal/incidents'),
  })

  if (
    [contracts, licenses, consents, auditLog, incidents].some(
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

      <WidgetCard
        title="Реестр договоров"
        description="Статус оформления, срок действия и автопродление"
      >
        <DataTable
          data={contracts.data?.contracts}
          columns={contractColumns}
          getRowId={(row, index) =>
            `${row.student}-${row.valid_until}-${index}`
          }
          caption="Реестр договоров"
          emptyMessage={emptyMessage}
          isLoading={contracts.isPending}
          isError={contracts.isError}
          onRetry={() => void contracts.refetch()}
          initialSort={{ columnId: 'valid-until', direction: 'asc' }}
          tableClassName="min-w-[42rem]"
        />
      </WidgetCard>

      <WidgetCard
        title="Лицензии"
        description="Срок действия и статусы обязательных лицензий"
      >
        <DataTable
          data={licenses.data?.licenses}
          columns={licenseColumns}
          getRowId={(row) => `${row.title}-${row.valid_until}`}
          caption="Лицензии"
          emptyMessage={emptyMessage}
          isLoading={licenses.isPending}
          isError={licenses.isError}
          onRetry={() => void licenses.refetch()}
          initialSort={{ columnId: 'days-left', direction: 'asc' }}
          tableClassName="min-w-[42rem]"
        />
      </WidgetCard>

      <ConsentsBlock
        data={consents.data?.summary}
        isLoading={consents.isPending}
        isError={consents.isError}
        onRetry={() => void consents.refetch()}
      />

      <WidgetCard
        title="Аудит-лог"
        description="Действия за выбранный период"
        contentClassName="space-y-3"
      >
        <ProvisionalNotice />
        <DataTable
          data={auditLog.data?.events}
          columns={auditLogColumns}
          getRowId={(row, index) => `${row.occurred_at}-${row.action}-${index}`}
          caption="Аудит-лог действий"
          emptyMessage="За выбранный период событий нет"
          isLoading={auditLog.isPending}
          isError={auditLog.isError}
          onRetry={() => void auditLog.refetch()}
          initialSort={{ columnId: 'occurred-at', direction: 'desc' }}
          tableClassName="min-w-[48rem]"
        />
      </WidgetCard>

      <WidgetCard
        title="Инциденты"
        description="Зафиксированные ситуации и их текущий статус"
        contentClassName="space-y-3"
      >
        <ProvisionalNotice />
        <DataTable
          data={incidents.data?.incidents}
          columns={incidentColumns}
          getRowId={(row, index) => `${row.occurred_at}-${row.type}-${index}`}
          caption="Список инцидентов"
          emptyMessage="Инцидентов для отображения нет"
          isLoading={incidents.isPending}
          isError={incidents.isError}
          onRetry={() => void incidents.refetch()}
          initialSort={{ columnId: 'occurred-at', direction: 'desc' }}
          tableClassName="min-w-[60rem]"
        />
      </WidgetCard>
    </div>
  )
}
