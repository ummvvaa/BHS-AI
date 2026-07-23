import type { ReactNode } from 'react'
import { Inbox } from 'lucide-react'

import { cn } from '@/lib/utils'

interface EmptyStateProps {
  message?: string
  title?: string
  icon?: ReactNode
  className?: string
}

export function EmptyState({
  message = 'Нет данных за выбранный период',
  title,
  icon,
  className,
}: EmptyStateProps) {
  return (
    <div
      className={cn(
        'flex min-h-36 flex-col items-center justify-center gap-2.5 p-4 text-center',
        className,
      )}
      role="status"
    >
      <span className="bg-muted text-muted-foreground rounded-full p-2.5">
        {icon ?? <Inbox className="size-4" aria-hidden="true" />}
      </span>
      <div className="space-y-1">
        {title && (
          <p className="text-foreground text-[13px] font-semibold">{title}</p>
        )}
        <p className="text-muted-foreground max-w-md text-xs leading-4">
          {message}
        </p>
      </div>
    </div>
  )
}
