import { ArrowRight, CircleCheck, CircleX, Gauge } from 'lucide-react'

import {
  WidgetCard,
  type WidgetStateProps,
} from '@/components/dashboard/widget-card'
import { Skeleton } from '@/components/ui/skeleton'
import { formatNumber, formatPercent } from '@/lib/format'
import { cn } from '@/lib/utils'
import type { FunnelStage } from '@/types/api'

interface FunnelBlockProps extends WidgetStateProps {
  stages?: readonly FunnelStage[] | null
  className?: string
  title?: string
  description?: string
  highlightBottleneck?: boolean
  showCurrentCount?: boolean
  showTerminalStatus?: boolean
  conversionLabel?: string
}

function FunnelSkeleton() {
  return (
    <div
      className="grid gap-2 sm:grid-cols-2 xl:grid-cols-5"
      aria-hidden="true"
    >
      {Array.from({ length: 5 }, (_, index) => (
        <Skeleton key={index} className="h-22" />
      ))}
    </div>
  )
}

export function FunnelBlock({
  stages,
  isLoading,
  isError,
  onRetry,
  emptyMessage,
  className,
  title = 'Воронка поступления',
  description = 'Количество обращений и конверсия на каждом этапе',
  highlightBottleneck = true,
  showCurrentCount = false,
  showTerminalStatus = false,
  conversionLabel,
}: FunnelBlockProps) {
  const bottleneckIndex =
    highlightBottleneck && stages && stages.length > 1
      ? stages.reduce(
          (lowestIndex, stage, index) =>
            index > 0 && stage.conv_pct < stages[lowestIndex].conv_pct
              ? index
              : lowestIndex,
          1,
        )
      : -1
  const maxCount = Math.max(...(stages?.map((stage) => stage.count) ?? [0]), 1)

  return (
    <WidgetCard
      title={title}
      description={description}
      isLoading={isLoading}
      isError={isError}
      isEmpty={!stages?.length}
      onRetry={onRetry}
      emptyMessage={emptyMessage}
      className={className}
      loadingFallback={<FunnelSkeleton />}
    >
      <ol
        className="grid gap-2"
        style={{
          gridTemplateColumns:
            'repeat(auto-fit, minmax(min(100%, 10rem), 1fr))',
        }}
      >
        {stages?.map((stage, index) => {
          const isBottleneck = index === bottleneckIndex
          const isWon = showTerminalStatus && stage.is_won === true
          const isLost = showTerminalStatus && stage.is_lost === true
          const width = Math.max(8, (stage.count / maxCount) * 100)

          return (
            <li
              key={`${stage.stage}-${index}`}
              className={cn(
                'relative min-w-0 rounded-lg border p-3',
                isWon
                  ? 'border-success/25 bg-success-tint/50'
                  : isLost
                    ? 'border-danger/25 bg-danger-tint/50'
                    : isBottleneck
                      ? 'border-warning/25 bg-warning-tint/50'
                      : 'bg-muted/40',
              )}
            >
              <div className="flex flex-wrap items-start justify-between gap-2">
                <p
                  className="min-w-0 text-[13px] leading-4 font-semibold"
                  title={stage.stage}
                >
                  {stage.stage}
                </p>
                {isWon ? (
                  <span className="bg-success-tint text-success inline-flex shrink-0 items-center gap-1 rounded-full px-1.5 py-0.5 text-[10px] leading-4 font-medium">
                    <CircleCheck className="size-3" aria-hidden="true" />
                    Успешно
                  </span>
                ) : isLost ? (
                  <span className="bg-danger-tint text-danger inline-flex shrink-0 items-center gap-1 rounded-full px-1.5 py-0.5 text-[10px] leading-4 font-medium">
                    <CircleX className="size-3" aria-hidden="true" />
                    Закрыто
                  </span>
                ) : isBottleneck ? (
                  <span
                    className="bg-warning-tint/80 text-warning inline-flex shrink-0 items-center gap-1 rounded-full px-1.5 py-0.5 text-[10px] leading-4 font-medium"
                    title="Самая низкая конверсия между этапами"
                  >
                    <Gauge className="size-3" aria-hidden="true" />
                    Узкое место
                  </span>
                ) : null}
              </div>
              <p className="numeric mt-2 text-[22px] leading-none font-semibold">
                {formatNumber(stage.count)}
              </p>
              <div className="bg-border mt-2 h-1 overflow-hidden rounded-full">
                <div
                  className={cn(
                    'h-full rounded-full',
                    isWon
                      ? 'bg-success'
                      : isLost
                        ? 'bg-danger'
                        : isBottleneck
                          ? 'bg-warning'
                          : 'bg-slate-400',
                  )}
                  style={{ width: `${width}%` }}
                />
              </div>
              <p className="text-muted-foreground numeric mt-1.5 text-xs leading-4">
                {conversionLabel ??
                  (index === 0 ? 'Входящий поток' : 'Конверсия этапа')}{' '}
                ·{' '}
                <span className="text-foreground font-semibold">
                  {formatPercent(stage.conv_pct)}
                </span>
              </p>
              {showCurrentCount && stage.current_count !== undefined && (
                <p className="text-muted-foreground numeric mt-1 text-xs leading-4">
                  Сейчас в этапе ·{' '}
                  <span className="text-foreground font-semibold">
                    {formatNumber(stage.current_count)}
                  </span>
                </p>
              )}
              {index < stages.length - 1 && (
                <ArrowRight
                  className="text-muted-foreground absolute top-1/2 -right-2.5 z-10 hidden size-4 -translate-y-1/2 rounded-full bg-white xl:block"
                  aria-hidden="true"
                />
              )}
            </li>
          )
        })}
      </ol>
    </WidgetCard>
  )
}
