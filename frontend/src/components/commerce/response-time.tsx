import { Clock3, Unplug } from 'lucide-react'

import {
  WidgetCard,
  type WidgetStateProps,
} from '@/components/dashboard/widget-card'
import { EmptyState } from '@/components/empty-state'
import { Skeleton } from '@/components/ui/skeleton'
import { formatNullable, formatNumber } from '@/lib/format'
import { phoneForRole } from '@/lib/status'
import type { CommerceResponseTimeResponse, UserRole } from '@/types/api'

interface ResponseTimeProps extends WidgetStateProps {
  data?: CommerceResponseTimeResponse | null
  role: UserRole
}

function formatMinutes(value: number): string {
  return `${formatNumber(value)} мин`
}

function ResponseTimeSkeleton() {
  return (
    <div className="grid gap-5 lg:grid-cols-[0.8fr_1.2fr]" aria-hidden="true">
      <div className="space-y-3">
        <Skeleton className="h-12 w-36" />
        <Skeleton className="h-4 w-44" />
      </div>
      <div className="space-y-3">
        <Skeleton className="h-14 w-full" />
        <Skeleton className="h-14 w-full" />
      </div>
    </div>
  )
}

export function ResponseTime({
  data,
  isLoading,
  isError,
  onRetry,
  emptyMessage,
  role,
}: ResponseTimeProps) {
  const averageResponse = formatNullable(data?.avg_first_response_min)
  const maxManagerTime = Math.max(
    ...(data?.by_manager.map((item) => item.avg_min) ?? [0]),
    1,
  )

  return (
    <WidgetCard
      title="Скорость первого ответа"
      description="Первый ответ на новый лид — чем быстрее, тем выше шанс сделки"
      isLoading={isLoading}
      isError={isError}
      onRetry={onRetry}
      loadingFallback={<ResponseTimeSkeleton />}
    >
      {!data ? (
        <EmptyState
          message={emptyMessage}
          icon={<Unplug className="size-4" aria-hidden="true" />}
        />
      ) : !data.source_connected ? (
        <EmptyState
          title="Источник не подключён"
          message={data.source_note}
          icon={<Unplug className="size-4" aria-hidden="true" />}
        />
      ) : (
        <div className="grid gap-5 lg:grid-cols-[minmax(10rem,0.7fr)_minmax(0,1.3fr)]">
          <div className="border-border lg:border-r lg:pr-5">
            <div className="text-muted-foreground flex items-center gap-2 text-xs font-medium">
              <Clock3 className="size-4" aria-hidden="true" />В среднем
            </div>
            <p className="numeric mt-2 text-[44px] leading-none font-semibold tracking-tight">
              {averageResponse}
              {data.avg_first_response_min !== null && (
                <span className="text-muted-foreground ml-2 text-base font-medium tracking-normal">
                  мин
                </span>
              )}
            </p>
            <p className="text-muted-foreground mt-3 text-xs leading-4">
              до первого ответа менеджера
            </p>
          </div>

          <div className="grid gap-5 sm:grid-cols-2">
            <section aria-labelledby="worst-response-title">
              <h4
                id="worst-response-title"
                className="text-[13px] leading-4 font-semibold"
              >
                Худшие случаи
              </h4>
              {data.worst.length ? (
                <ul className="mt-2 space-y-2">
                  {data.worst.map((item, index) => (
                    <li
                      key={`${item.contact}-${index}`}
                      className="bg-danger-tint/70 flex items-center justify-between gap-3 rounded-lg px-3 py-2.5 text-[13px]"
                    >
                      <span
                        className="truncate font-medium"
                        title={phoneForRole(
                          item.contact,
                          role,
                          'commerce-response-time',
                        )}
                      >
                        {phoneForRole(
                          item.contact,
                          role,
                          'commerce-response-time',
                        )}
                      </span>
                      <span className="text-danger numeric shrink-0 font-semibold">
                        {formatMinutes(item.minutes)}
                      </span>
                    </li>
                  ))}
                </ul>
              ) : (
                <p className="text-muted-foreground mt-2 text-xs">
                  Нет случаев с долгим ответом
                </p>
              )}
            </section>

            <section aria-labelledby="manager-response-title">
              <h4
                id="manager-response-title"
                className="text-[13px] leading-4 font-semibold"
              >
                По менеджерам
              </h4>
              {data.by_manager.length ? (
                <ul className="mt-2 space-y-3">
                  {data.by_manager.map((item) => (
                    <li key={item.name}>
                      <div className="mb-1 flex items-center justify-between gap-3 text-xs">
                        <span className="truncate">{item.name}</span>
                        <span className="numeric shrink-0 font-semibold">
                          {formatMinutes(item.avg_min)}
                        </span>
                      </div>
                      <div className="bg-muted h-1.5 overflow-hidden rounded-full">
                        <div
                          className="h-full rounded-full bg-slate-500"
                          style={{
                            width: `${(item.avg_min / maxManagerTime) * 100}%`,
                          }}
                        />
                      </div>
                    </li>
                  ))}
                </ul>
              ) : (
                <p className="text-muted-foreground mt-2 text-xs">
                  Нет разбивки по менеджерам
                </p>
              )}
            </section>
          </div>
        </div>
      )}
    </WidgetCard>
  )
}
