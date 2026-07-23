import type { ReactNode } from 'react'

import { EmptyState } from '@/components/empty-state'
import { ErrorState } from '@/components/error-state'
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from '@/components/ui/card'
import { Skeleton } from '@/components/ui/skeleton'
import { cn } from '@/lib/utils'

export interface WidgetStateProps {
  isLoading?: boolean
  isError?: boolean
  onRetry?: () => void
  emptyMessage?: string
}

interface WidgetCardProps extends WidgetStateProps {
  title: string
  description?: string
  isEmpty?: boolean
  className?: string
  contentClassName?: string
  headerAside?: ReactNode
  loadingFallback?: ReactNode
  children: ReactNode
}

function DefaultWidgetSkeleton() {
  return (
    <div className="space-y-3" aria-hidden="true">
      <Skeleton className="h-6 w-2/5" />
      <Skeleton className="h-20 w-full" />
      <Skeleton className="h-4 w-3/5" />
    </div>
  )
}

export function WidgetCard({
  title,
  description,
  isLoading = false,
  isError = false,
  isEmpty = false,
  onRetry,
  emptyMessage,
  className,
  contentClassName,
  headerAside,
  loadingFallback,
  children,
}: WidgetCardProps) {
  return (
    <Card className={cn('h-full min-w-0', className)} aria-busy={isLoading}>
      <CardHeader className="gap-1 p-4 pb-3 sm:p-[18px] sm:pb-3">
        <div className="flex items-start justify-between gap-4">
          <div className="min-w-0">
            <CardTitle className="text-[15px] leading-5 font-semibold">
              {title}
            </CardTitle>
            {description && (
              <CardDescription className="mt-0.5 text-xs leading-4">
                {description}
              </CardDescription>
            )}
          </div>
          {headerAside}
        </div>
      </CardHeader>
      <CardContent
        className={cn(
          'min-w-0 flex-1 px-4 pb-4 sm:px-[18px] sm:pb-[18px]',
          contentClassName,
        )}
      >
        {isLoading ? (
          <div role="status" aria-label={`Загрузка: ${title}`}>
            {loadingFallback ?? <DefaultWidgetSkeleton />}
          </div>
        ) : isError ? (
          <ErrorState onRetry={onRetry ?? (() => window.location.reload())} />
        ) : isEmpty ? (
          <EmptyState message={emptyMessage} />
        ) : (
          children
        )}
      </CardContent>
    </Card>
  )
}
