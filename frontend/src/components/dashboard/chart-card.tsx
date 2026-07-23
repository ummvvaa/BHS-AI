import type { ReactElement } from 'react'
import { ResponsiveContainer } from 'recharts'

import {
  WidgetCard,
  type WidgetStateProps,
} from '@/components/dashboard/widget-card'
import { Skeleton } from '@/components/ui/skeleton'

interface ChartCardProps extends WidgetStateProps {
  title: string
  description?: string
  isEmpty?: boolean
  className?: string
  height?: number
  children: ReactElement
}

export function ChartCard({
  title,
  description,
  isEmpty,
  isLoading,
  isError,
  onRetry,
  emptyMessage,
  className,
  height = 250,
  children,
}: ChartCardProps) {
  return (
    <WidgetCard
      title={title}
      description={description}
      isLoading={isLoading}
      isError={isError}
      isEmpty={isEmpty}
      onRetry={onRetry}
      emptyMessage={emptyMessage}
      className={className}
      contentClassName="min-w-0"
      loadingFallback={<Skeleton className="h-62.5 w-full" />}
    >
      <div style={{ height }} className="min-w-0" role="img" aria-label={title}>
        <ResponsiveContainer width="100%" height="100%">
          {children}
        </ResponsiveContainer>
      </div>
    </WidgetCard>
  )
}
