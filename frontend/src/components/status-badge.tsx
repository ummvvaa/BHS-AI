import type { ReactNode } from 'react'

import type { UiStatus } from '@/lib/status'
import { cn } from '@/lib/utils'

export type SemanticStatus = UiStatus

const labels: Record<SemanticStatus, string> = {
  ok: 'Норма',
  warning: 'Внимание',
  danger: 'Критично',
  info: 'Информация',
}

const statusClasses: Record<SemanticStatus, string> = {
  ok: 'bg-success-tint text-success',
  warning: 'bg-warning-tint text-warning',
  danger: 'bg-danger-tint text-danger',
  info: 'bg-slate-100 text-info',
}

interface StatusBadgeProps {
  status: SemanticStatus
  children?: ReactNode
  className?: string
}

export function StatusBadge({ status, children, className }: StatusBadgeProps) {
  return (
    <span
      className={cn(
        'inline-flex items-center rounded-full px-2.5 py-1 text-xs font-semibold',
        statusClasses[status],
        className,
      )}
    >
      {children ?? labels[status]}
    </span>
  )
}
