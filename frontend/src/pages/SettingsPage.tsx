import { useQuery } from '@tanstack/react-query'

import { ApiError, apiRequest, isMockMode } from '@/api'
import { AccessDenied } from '@/components/access-denied'
import { DataTable, type DataTableColumn } from '@/components/data-table'
import { WidgetCard } from '@/components/dashboard/widget-card'
import { StatusBadge } from '@/components/status-badge'
import { formatDateTime, formatNumber } from '@/lib/format'
import type {
  Integration,
  IntegrationSource,
  IntegrationStatus,
  Module,
  RoleSettings,
  SettingsIntegrationsResponse,
  SettingsRolesResponse,
  SyncRun,
  SyncRunStatus,
  SyncStatusResponse,
  UserRole,
} from '@/types/api'

const emptyMessage = 'Нет данных для отображения'

const organization = {
  name: 'BHS',
  campus: 'Алматы',
  academicYear: '2026/2027',
} as const

const roleLabels: Record<UserRole, string> = {
  owner: 'Собственник / Управляющий',
  commercial: 'Руководитель коммерции',
  finance: 'Финансист',
  legal: 'Юрист / СБ',
}

const moduleLabels: Record<Module, string> = {
  dashboard: 'Дашборд',
  commerce: 'Коммерция',
  finance: 'Финансы',
  legal: 'Юр и безопасность',
  settings: 'Настройки',
}

const integrationLabels: Record<IntegrationSource, string> = {
  amocrm: 'AmoCRM',
  wazzup: 'Wazzup',
  meta: 'Meta',
  finance: 'Финансы (Excel/1С)',
  soniox: 'Soniox',
}

const integrationStatuses: Record<
  IntegrationStatus,
  { label: string; status: 'ok' | 'info' }
> = {
  connected: { label: 'Подключено', status: 'ok' },
  not_configured: { label: 'Не настроено', status: 'info' },
}

const syncRunStatuses: Record<
  SyncRunStatus,
  { label: string; status: 'ok' | 'danger' | 'info' }
> = {
  success: { label: 'Успешно', status: 'ok' },
  error: { label: 'Ошибка', status: 'danger' },
  running: { label: 'Выполняется', status: 'info' },
}

const roleColumns: readonly DataTableColumn<RoleSettings>[] = [
  {
    id: 'role',
    header: 'Роль',
    sortValue: (row) => roleLabels[row.role],
    cell: (row) => (
      <span className="font-semibold">{roleLabels[row.role]}</span>
    ),
  },
  {
    id: 'modules',
    header: 'Доступные разделы',
    sortValue: (row) => row.modules.length,
    cell: (row) => (
      <div className="flex min-w-[28rem] flex-wrap gap-1.5">
        {row.modules.map((module) => (
          <span
            key={module}
            className="bg-muted text-foreground rounded-md px-2 py-1 text-xs font-medium"
          >
            {moduleLabels[module]}
          </span>
        ))}
      </div>
    ),
  },
]

const integrationColumns: readonly DataTableColumn<Integration>[] = [
  {
    id: 'source',
    header: 'Источник',
    sortValue: (row) => integrationLabels[row.source],
    cell: (row) => (
      <span className="font-semibold">{integrationLabels[row.source]}</span>
    ),
  },
  {
    id: 'status',
    header: 'Статус',
    sortValue: (row) => row.status,
    cell: (row) => {
      const status = integrationStatuses[row.status]
      return <StatusBadge status={status.status}>{status.label}</StatusBadge>
    },
  },
  {
    id: 'last-sync',
    header: 'Последняя синхронизация',
    sortValue: (row) => row.last_sync,
    cell: (row) =>
      row.last_sync ? (
        <span className="numeric whitespace-nowrap">
          {formatDateTime(row.last_sync)}
        </span>
      ) : (
        <span className="text-muted-foreground" aria-label="Нет запусков">
          —
        </span>
      ),
  },
]

const syncRunColumns: readonly DataTableColumn<SyncRun>[] = [
  {
    id: 'source',
    header: 'Источник',
    sortValue: (row) => integrationLabels[row.source],
    cell: (row) => (
      <span className="font-semibold">{integrationLabels[row.source]}</span>
    ),
  },
  {
    id: 'status',
    header: 'Статус',
    sortValue: (row) => row.status,
    cell: (row) => {
      const status = syncRunStatuses[row.status]
      return <StatusBadge status={status.status}>{status.label}</StatusBadge>
    },
  },
  {
    id: 'finished-at',
    header: 'Завершено',
    sortValue: (row) => row.finished_at,
    cell: (row) => (
      <time className="numeric whitespace-nowrap" dateTime={row.finished_at}>
        {formatDateTime(row.finished_at)}
      </time>
    ),
  },
  {
    id: 'rows-read',
    header: 'Строк прочитано',
    align: 'right',
    sortValue: (row) => row.rows_read,
    cell: (row) => formatNumber(row.rows_read),
  },
]

function isForbidden(error: unknown): boolean {
  return error instanceof ApiError && error.status === 403
}

function StaticSwitch({ label, checked }: { label: string; checked: boolean }) {
  return (
    <div className="flex min-h-9 items-center justify-between gap-4">
      <span className="text-[13px] leading-4">{label}</span>
      <button
        type="button"
        role="switch"
        aria-checked={checked}
        aria-label={label}
        disabled
        className={`relative h-5 w-9 shrink-0 rounded-full ${
          checked ? 'bg-success' : 'bg-muted-foreground/35'
        }`}
      >
        <span
          className={`bg-surface absolute top-0.5 size-4 rounded-full shadow-sm ${
            checked ? 'right-0.5' : 'left-0.5'
          }`}
        />
      </button>
    </div>
  )
}

export function SettingsPage() {
  const roles = useQuery({
    queryKey: ['settings', 'roles'],
    queryFn: () => apiRequest<SettingsRolesResponse>('/settings/roles'),
  })
  const integrations = useQuery({
    queryKey: ['settings', 'integrations'],
    queryFn: () =>
      apiRequest<SettingsIntegrationsResponse>('/settings/integrations'),
  })
  const syncStatus = useQuery({
    queryKey: ['sync', 'status'],
    queryFn: () => apiRequest<SyncStatusResponse>('/sync/status'),
  })

  if (
    [roles, integrations, syncStatus].some(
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

      <div className="grid gap-4 xl:grid-cols-2">
        <WidgetCard
          title="Организация"
          description="Данные отображаются локально до появления API организации"
          contentClassName="space-y-3"
          headerAside={
            <StatusBadge status="info" className="shrink-0 px-2 py-0.5">
              Ожидает API
            </StatusBadge>
          }
        >
          <dl className="grid grid-cols-2 gap-x-4 gap-y-3 text-[13px] leading-4 sm:grid-cols-3">
            <div>
              <dt className="text-muted-foreground text-xs">Название</dt>
              <dd className="mt-1 font-semibold">{organization.name}</dd>
            </div>
            <div>
              <dt className="text-muted-foreground text-xs">Кампус</dt>
              <dd className="mt-1 font-semibold">{organization.campus}</dd>
            </div>
            <div>
              <dt className="text-muted-foreground text-xs">Учебный год</dt>
              <dd className="numeric mt-1 font-semibold">
                {organization.academicYear}
              </dd>
            </div>
          </dl>
        </WidgetCard>

        <WidgetCard
          title="Уведомления"
          description="Отображение MVP — отправка и настройка появятся после API"
          contentClassName="space-y-2"
          headerAside={
            <StatusBadge status="info" className="shrink-0 px-2 py-0.5">
              Ожидает API
            </StatusBadge>
          }
        >
          <div className="border-border mb-2 flex items-center justify-between gap-4 border-b pb-3 text-[13px]">
            <span className="text-muted-foreground">WhatsApp · WABA-номер</span>
            <span className="text-muted-foreground" aria-label="Не указан">
              —
            </span>
          </div>
          <StaticSwitch label="Новые лиды" checked={false} />
          <StaticSwitch label="Просрочка оплаты" checked={false} />
          <StaticSwitch label="Истечение лицензии" checked={false} />
        </WidgetCard>
      </div>

      <WidgetCard
        title="Матрица ролей"
        description="Доступ к разделам; редактирование не входит в MVP"
      >
        <DataTable
          data={roles.data?.roles}
          columns={roleColumns}
          getRowId={(row) => row.role}
          caption="Матрица ролей и доступных разделов"
          emptyMessage={emptyMessage}
          isLoading={roles.isPending}
          isError={roles.isError}
          onRetry={() => void roles.refetch()}
          initialSort={{ columnId: 'role', direction: 'asc' }}
          tableClassName="min-w-[44rem]"
        />
      </WidgetCard>

      <WidgetCard
        title="Интеграции"
        description="Подключённые источники и время последней синхронизации"
      >
        <DataTable
          data={integrations.data?.integrations}
          columns={integrationColumns}
          getRowId={(row) => row.source}
          caption="Интеграции"
          emptyMessage={emptyMessage}
          isLoading={integrations.isPending}
          isError={integrations.isError}
          onRetry={() => void integrations.refetch()}
          initialSort={{ columnId: 'source', direction: 'asc' }}
          tableClassName="min-w-[44rem]"
        />
      </WidgetCard>

      <WidgetCard
        title="Синхронизация"
        description="Лента последних запусков подключённых источников"
      >
        <DataTable
          data={syncStatus.data?.runs}
          columns={syncRunColumns}
          getRowId={(run) => `${run.source}-${run.finished_at}`}
          caption="Лента запусков синхронизации"
          emptyMessage="Запусков синхронизации пока нет"
          isLoading={syncStatus.isPending}
          isError={syncStatus.isError}
          onRetry={() => void syncStatus.refetch()}
          initialSort={{ columnId: 'finished-at', direction: 'desc' }}
          tableClassName="min-w-[42rem]"
        />
      </WidgetCard>
    </div>
  )
}
