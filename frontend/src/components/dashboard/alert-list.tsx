import {
  BadgeCheck,
  FileSignature,
  MessageCircleWarning,
  ReceiptText,
  ShieldAlert,
} from 'lucide-react'
import type { LucideIcon } from 'lucide-react'

import {
  WidgetCard,
  type WidgetStateProps,
} from '@/components/dashboard/widget-card'
import { Skeleton } from '@/components/ui/skeleton'
import { formatNumber } from '@/lib/format'
import { toUiStatus, type UiStatus } from '@/lib/status'
import { cn } from '@/lib/utils'
import type { AlertItem } from '@/types/api'

interface AlertTypeMeta {
  label: string
  icon: LucideIcon
}

const alertTypes: Record<string, AlertTypeMeta> = {
  overdue_payment: { label: 'Просрочка оплаты', icon: ReceiptText },
  cold_lead: { label: 'Лид без ответа', icon: MessageCircleWarning },
  contract_signing: { label: 'Подписание договора', icon: FileSignature },
  license: { label: 'Лицензия', icon: BadgeCheck },
}

const statusClasses: Record<UiStatus, string> = {
  danger: 'bg-danger-tint text-danger',
  warning: 'bg-warning-tint text-warning',
  ok: 'bg-success-tint text-success',
  info: 'bg-slate-100 text-info',
}

interface AlertListProps extends WidgetStateProps {
  alerts?: readonly AlertItem[] | null
  className?: string
  onAlertClick?: (alert: AlertItem) => void
}

function AlertsSkeleton() {
  return (
    <div className="space-y-2" aria-hidden="true">
      {Array.from({ length: 3 }, (_, index) => (
        <div
          key={index}
          className="flex items-center gap-2.5 rounded-lg border p-2.5"
        >
          <Skeleton className="size-9 shrink-0 rounded-lg" />
          <div className="flex-1 space-y-2">
            <Skeleton className="h-3 w-28" />
            <Skeleton className="h-4 w-4/5" />
          </div>
          <Skeleton className="size-8 rounded-full" />
        </div>
      ))}
    </div>
  )
}

export function AlertList({
  alerts,
  isLoading,
  isError,
  onRetry,
  className,
  onAlertClick,
}: AlertListProps) {
  return (
    <WidgetCard
      title="Активные уведомления"
      description="Ситуации, которые требуют внимания"
      isLoading={isLoading}
      isError={isError}
      isEmpty={!alerts?.length}
      onRetry={onRetry}
      emptyMessage="Нет активных уведомлений"
      className={className}
      loadingFallback={<AlertsSkeleton />}
    >
      <ul className="space-y-2">
        {alerts?.map((alert, index) => {
          const status = toUiStatus(alert.severity)
          const isClickable = Boolean(onAlertClick && alert.link)
          const meta = alertTypes[alert.type] ?? {
            label: 'Уведомление',
            icon: ShieldAlert,
          }
          const Icon = meta.icon
          const content = (
            <>
              <span
                className={cn(
                  'flex size-9 shrink-0 items-center justify-center rounded-lg',
                  statusClasses[status],
                )}
              >
                <Icon className="size-4" aria-hidden="true" />
              </span>
              <span className="min-w-0 flex-1 text-left">
                <span className="text-muted-foreground block text-[11px] leading-4 font-medium">
                  {meta.label}
                </span>
                <span className="block text-[13px] leading-[1.35] font-medium">
                  {alert.title}
                </span>
              </span>
              <span
                className={cn(
                  'numeric min-w-7 shrink-0 rounded-full px-2 py-0.5 text-center text-xs font-semibold',
                  statusClasses[status],
                )}
                aria-label={`Количество: ${formatNumber(alert.count)}`}
              >
                {formatNumber(alert.count)}
              </span>
            </>
          )

          return (
            <li key={`${alert.type}-${index}`}>
              {isClickable ? (
                <button
                  type="button"
                  className="hover:border-brand-200 focus-visible:ring-ring flex w-full items-center gap-2.5 rounded-lg border p-2.5 transition-colors focus-visible:ring-2 focus-visible:outline-none"
                  onClick={() => onAlertClick?.(alert)}
                >
                  {content}
                </button>
              ) : (
                <div className="flex items-center gap-2.5 rounded-lg border p-2.5">
                  {content}
                </div>
              )}
            </li>
          )
        })}
      </ul>
    </WidgetCard>
  )
}
