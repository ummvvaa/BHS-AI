import { WidgetCard } from '@/components/dashboard/widget-card'
import { Skeleton } from '@/components/ui/skeleton'

interface CashflowChartFallbackProps {
  isLoading?: boolean
}

export function CashflowChartFallback({
  isLoading = true,
}: CashflowChartFallbackProps) {
  return (
    <WidgetCard
      title="Кэшфлоу"
      description="Приход, расход и баланс во времени"
      isLoading={isLoading}
      loadingFallback={<Skeleton className="h-70 w-full" />}
    >
      <div />
    </WidgetCard>
  )
}
