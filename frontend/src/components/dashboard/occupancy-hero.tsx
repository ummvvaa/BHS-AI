import { Info } from 'lucide-react'

import { ProgressBar } from '@/components/progress-bar'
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
import { formatNumber } from '@/lib/format'
import type { Occupancy, Stream } from '@/types/api'

const streamLabels: Record<Stream, string> = {
  kaz: 'Казахский поток',
  rus: 'Русский поток',
}

interface OccupancyHeroProps extends WidgetStateProps {
  data?: Occupancy | null
  className?: string
}

function OccupancySkeleton() {
  return (
    <div className="space-y-4" aria-hidden="true">
      <div className="space-y-2">
        <Skeleton className="h-11 w-52" />
        <Skeleton className="h-4 w-40" />
      </div>
      <Skeleton className="h-10 w-full" />
      <Skeleton className="h-5 w-3/4" />
    </div>
  )
}

export function OccupancyHero({
  data,
  isLoading,
  isError,
  onRetry,
  emptyMessage,
  className,
}: OccupancyHeroProps) {
  const streamTotals = (['kaz', 'rus'] as const).map((stream) => ({
    stream,
    enrolled:
      data?.matrix
        .filter((item) => item.stream === stream)
        .reduce((total, item) => total + item.enrolled, 0) ?? 0,
  }))
  const placesToTarget = data ? Math.max(0, data.target - data.enrolled) : 0

  return (
    <WidgetCard
      title="Заполненность"
      description="Сколько учеников зачислено относительно общей вместимости школы"
      isLoading={isLoading}
      isError={isError}
      isEmpty={!data}
      onRetry={onRetry}
      emptyMessage={emptyMessage}
      className={className}
      loadingFallback={<OccupancySkeleton />}
      headerAside={
        <TooltipProvider>
          <Tooltip>
            <TooltipTrigger asChild>
              <button
                type="button"
                className="text-muted-foreground hover:text-foreground focus-visible:ring-ring shrink-0 rounded-full p-1 transition-colors focus-visible:ring-2 focus-visible:outline-none"
                aria-label="Как считается заполненность"
              >
                <Info className="size-4" aria-hidden="true" />
              </button>
            </TooltipTrigger>
            <TooltipContent>
              Зачисленные ученики делятся на общую вместимость школы.
            </TooltipContent>
          </Tooltip>
        </TooltipProvider>
      }
    >
      {data && (
        <div className="space-y-4">
          <div>
            <p className="numeric flex flex-wrap items-baseline gap-x-2 gap-y-1">
              <span className="text-brand-600 text-[44px] leading-none font-semibold tracking-tight">
                {formatNumber(data.enrolled)}
              </span>
              <span className="text-muted-foreground text-lg font-medium">
                / {formatNumber(data.capacity)}
              </span>
            </p>
            <p className="text-muted-foreground mt-1.5 text-[13px] leading-4">
              до цели набора{' '}
              <span className="numeric text-foreground font-semibold">
                {formatNumber(placesToTarget)} мест
              </span>
            </p>
          </div>

          <ProgressBar
            value={data.enrolled}
            max={data.capacity}
            label="Заполнено"
          />

          <dl className="border-border flex flex-wrap items-center gap-x-5 gap-y-2 border-t pt-3">
            {streamTotals.map(({ stream, enrolled }) => (
              <div key={stream} className="flex items-baseline gap-2">
                <dt className="text-muted-foreground text-xs">
                  {streamLabels[stream]}
                </dt>
                <dd className="numeric text-[13px] font-semibold">
                  {formatNumber(enrolled)}
                </dd>
              </div>
            ))}
          </dl>
        </div>
      )}
    </WidgetCard>
  )
}
