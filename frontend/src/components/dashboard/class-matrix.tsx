import {
  Tooltip,
  TooltipContent,
  TooltipProvider,
  TooltipTrigger,
} from '@/components/ui/tooltip'
import {
  WidgetCard,
  type WidgetStateProps,
} from '@/components/dashboard/widget-card'
import { Skeleton } from '@/components/ui/skeleton'
import { formatNumber, formatPercent } from '@/lib/format'
import { toUiStatus, type UiStatus } from '@/lib/status'
import { cn } from '@/lib/utils'
import type { AlertSeverity, OccupancyMatrixItem, Stream } from '@/types/api'

const grades = [8, 9, 10, 11] as const
const streams = ['kaz', 'rus'] as const

const streamLabels: Record<Stream, string> = {
  kaz: 'Казахский',
  rus: 'Русский',
}

const cellClasses: Record<UiStatus, string> = {
  danger: 'border-danger/15 bg-danger-tint/60 text-danger',
  warning: 'border-warning/20 bg-warning-tint/60 text-warning',
  ok: 'border-success/15 bg-success-tint/60 text-success',
  info: 'border-border bg-muted text-info',
}

export interface ClassMatrixItem extends OccupancyMatrixItem {
  severity?: AlertSeverity
}

interface ClassMatrixProps extends WidgetStateProps {
  items?: readonly ClassMatrixItem[] | null
  className?: string
}

function MatrixSkeleton() {
  return (
    <div className="min-w-110 space-y-1.5" aria-hidden="true">
      {Array.from({ length: 3 }, (_, row) => (
        <div key={row} className="grid grid-cols-[6rem_repeat(4,1fr)] gap-1.5">
          {Array.from({ length: 5 }, (_, column) => (
            <Skeleton key={column} className="h-11" />
          ))}
        </div>
      ))}
    </div>
  )
}

export function ClassMatrix({
  items,
  isLoading,
  isError,
  onRetry,
  emptyMessage,
  className,
}: ClassMatrixProps) {
  const itemByCell = new Map(
    items?.map((item) => [`${item.grade}-${item.stream}`, item]),
  )

  return (
    <WidgetCard
      title="Матрица классов"
      description="Зачислено учеников из доступных мест по классу и потоку"
      isLoading={isLoading}
      isError={isError}
      isEmpty={!items?.length}
      onRetry={onRetry}
      emptyMessage={emptyMessage}
      className={className}
      contentClassName="overflow-hidden"
      loadingFallback={
        <div className="overflow-hidden">
          <MatrixSkeleton />
        </div>
      }
    >
      <TooltipProvider>
        <div
          className="focus-visible:ring-ring overflow-x-auto rounded-md pb-2 focus-visible:ring-2 focus-visible:outline-none"
          role="region"
          aria-label="Матрица заполненности классов"
          tabIndex={0}
        >
          <div className="grid min-w-110 grid-cols-[6rem_repeat(4,minmax(4.75rem,1fr))] gap-1.5">
            <div aria-hidden="true" />
            {grades.map((grade) => (
              <div
                key={grade}
                className="text-muted-foreground flex h-7 items-center justify-center text-xs font-semibold"
              >
                {grade} класс
              </div>
            ))}

            {streams.map((stream) => (
              <div key={stream} className="contents">
                <div className="text-muted-foreground flex min-h-11 items-center text-xs font-medium">
                  {streamLabels[stream]}
                </div>
                {grades.map((grade) => {
                  const item = itemByCell.get(`${grade}-${stream}`)

                  if (!item) {
                    return (
                      <div
                        key={grade}
                        className="bg-muted text-muted-foreground flex min-h-11 items-center justify-center rounded-md border text-[13px]"
                        aria-label={`${grade} класс, ${streamLabels[stream]} поток: нет данных`}
                      >
                        —
                      </div>
                    )
                  }

                  const status = item.severity
                    ? toUiStatus(item.severity)
                    : 'info'
                  const percent =
                    item.capacity > 0
                      ? (item.enrolled / item.capacity) * 100
                      : 0
                  const exactLabel = `${grade} класс, ${streamLabels[stream]} поток: ${formatNumber(item.enrolled)} из ${formatNumber(item.capacity)}, заполнено ${formatPercent(percent)}`

                  return (
                    <Tooltip key={grade}>
                      <TooltipTrigger asChild>
                        <button
                          type="button"
                          className={cn(
                            'numeric focus-visible:ring-ring flex min-h-11 items-center justify-center rounded-md border px-2 py-1.5 transition-colors focus-visible:ring-2 focus-visible:outline-none',
                            cellClasses[status],
                          )}
                          aria-label={exactLabel}
                        >
                          <span className="text-[13px] font-semibold">
                            {formatNumber(item.enrolled)}
                            <span className="opacity-60">/</span>
                            {formatNumber(item.capacity)}
                          </span>
                        </button>
                      </TooltipTrigger>
                      <TooltipContent>
                        <p className="font-semibold">
                          {grade} класс · {streamLabels[stream]} поток
                        </p>
                        <p>
                          Зачислено: {formatNumber(item.enrolled)} из{' '}
                          {formatNumber(item.capacity)} · Свободно:{' '}
                          {formatNumber(
                            Math.max(0, item.capacity - item.enrolled),
                          )}{' '}
                          · Заполнено: {formatPercent(percent)}
                        </p>
                      </TooltipContent>
                    </Tooltip>
                  )
                })}
              </div>
            ))}
          </div>
        </div>
      </TooltipProvider>
    </WidgetCard>
  )
}
