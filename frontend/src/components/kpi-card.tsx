import { Info } from 'lucide-react'

import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import {
  Tooltip,
  TooltipContent,
  TooltipProvider,
  TooltipTrigger,
} from '@/components/ui/tooltip'
import { cn } from '@/lib/utils'

type KpiAccent = 'brand' | 'success' | 'warning' | 'danger' | 'info'

const deltaClasses: Record<KpiAccent, string> = {
  brand: 'text-brand-600',
  success: 'text-success',
  warning: 'text-warning',
  danger: 'text-danger',
  info: 'text-info',
}

interface KpiCardProps {
  title: string
  value: string
  delta?: string
  description?: string
  deltaAccent?: KpiAccent
  className?: string
  tooltip?: string
}

export function KpiCard({
  title,
  value,
  delta,
  description,
  deltaAccent = 'info',
  className,
  tooltip,
}: KpiCardProps) {
  return (
    <Card className={cn('min-w-0', className)} aria-label={title}>
      <CardHeader className="p-4 pb-2 sm:p-[18px] sm:pb-2">
        <div className="flex items-start justify-between gap-2">
          <CardTitle className="text-muted-foreground text-[13px] leading-4 font-semibold">
            {title}
          </CardTitle>
          {tooltip && (
            <TooltipProvider>
              <Tooltip>
                <TooltipTrigger asChild>
                  <button
                    type="button"
                    className="text-muted-foreground hover:text-foreground focus-visible:ring-ring -m-1 shrink-0 rounded-full p-1 transition-colors focus-visible:ring-2 focus-visible:outline-none"
                    aria-label={`Пояснение: ${title}`}
                  >
                    <Info className="size-3.5" aria-hidden="true" />
                  </button>
                </TooltipTrigger>
                <TooltipContent>{tooltip}</TooltipContent>
              </Tooltip>
            </TooltipProvider>
          )}
        </div>
      </CardHeader>
      <CardContent className="px-4 pb-4 sm:px-[18px] sm:pb-[18px]">
        <p className="numeric text-2xl leading-none font-semibold tracking-tight">
          {value}
        </p>
        {(delta || description) && (
          <p className="text-muted-foreground mt-2 text-xs leading-4">
            {delta && (
              <span
                className={cn(
                  'numeric font-semibold',
                  deltaClasses[deltaAccent],
                )}
              >
                {delta}
              </span>
            )}
            {delta && description && <span aria-hidden="true"> · </span>}
            {description}
          </p>
        )}
      </CardContent>
    </Card>
  )
}
